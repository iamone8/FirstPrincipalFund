import csv
import hashlib
import json
import zipfile
from datetime import timedelta
from io import BytesIO, StringIO
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone

from .deployment_hardening import email_preflight
from .models import (
    AuditLog,
    Fund,
    GoNoGoDecision,
    IntegrityIssue,
    IntegrityRun,
    OperationalSignoffChecklist,
    ProductionPreflightCheck,
    ProductionPreflightItem,
    ProductionSimulationCheck,
    ProductionSimulationRun,
    ReadinessBlockerClosureItem,
    ReadinessBlockerClosurePlan,
    ReadinessClosureDecision,
    ReadinessGoNoGoApproval,
    SourceHandoffSnapshot,
    StagingDeploymentDryRun,
    StagingDeploymentStep,
    StagingReadinessBlocker,
    StagingReadinessPack,
)
from .production_simulation import (
    approve_conditional_go_decision,
    create_go_no_go_decision,
    generate_simulation_evidence_archive,
    submit_go_no_go_decision,
)
from .services import is_auditor, is_founder_admin, is_secretary, is_treasurer, queue_created_notification
from .staging_deployment import generate_staging_evidence_archive
from .staging_readiness import (
    OPEN_BLOCKER_STATUSES,
    accept_readiness_blocker_risk,
    create_staging_readiness_pack,
    defer_readiness_blocker,
    generate_staging_readiness_pack,
    resolve_readiness_blocker,
    run_staging_readiness_gate,
    scan_staging_readiness_blockers,
)


KNOWN_BLOCKERS = {
    "FPF-READY-INTEGRITY-CRITICAL",
    "FPF-READY-OPERATIONAL-SIGNOFF",
    "FPF-READY-PREFLIGHT-CRITICAL-ITEMS",
    "FPF-READY-PREFLIGHT-FAILED",
    "FPF-READY-PREFLIGHT-SMTP",
    "FPF-READY-SIM-ARCHIVE",
    "FPF-READY-SIM-CRITICAL-CHECKS",
    "FPF-READY-SIM-FAILED",
    "FPF-READY-SIM-GO-NOGO",
    "FPF-READY-STAGE-CRITICAL-STEPS",
    "FPF-READY-STAGE-FAILED",
}

LOCAL_ONLY_ACCEPTABLE = {
    "FPF-READY-INTEGRITY-CRITICAL",
    "FPF-READY-PREFLIGHT-CRITICAL-ITEMS",
    "FPF-READY-PREFLIGHT-FAILED",
    "FPF-READY-PREFLIGHT-SMTP",
    "FPF-READY-SIM-CRITICAL-CHECKS",
    "FPF-READY-SIM-FAILED",
    "FPF-READY-STAGE-CRITICAL-STEPS",
    "FPF-READY-STAGE-FAILED",
}

FUTURE_STAGING_ONLY = {
    "FPF-READY-PREFLIGHT-SMTP",
    "FPF-READY-STAGE-CRITICAL-STEPS",
    "FPF-READY-STAGE-FAILED",
}


def closure_reference(prefix="FPF-CLOSE"):
    return f"{prefix}-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def _actor(actor):
    return actor if getattr(actor, "is_authenticated", False) else None


def _object_state(instance):
    data = {}
    for field in instance._meta.concrete_fields:
        value = getattr(instance, field.attname)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        elif value is not None:
            value = str(value)
        data[field.attname] = value
    return data


def _audit(action, instance, actor=None, reason=None, before_state=None, after_state=None, request=None):
    try:
        AuditLog.objects.create(
            actor=_actor(actor),
            action=action,
            model_name=instance.__class__.__name__,
            object_id=str(getattr(instance, "pk", "")),
            before_state=before_state,
            after_state=after_state if after_state is not None else _object_state(instance),
            reason=reason,
            ip_address=getattr(request, "META", {}).get("REMOTE_ADDR") if request else None,
            user_agent=getattr(request, "META", {}).get("HTTP_USER_AGENT", "") if request else "",
        )
    except Exception:
        pass


def _decision(decision_type, actor=None, *, closure_plan=None, closure_item=None, blocker=None, readiness_pack=None, go_no_go_approval=None, previous_status="", new_status="", reason="", notes=""):
    return ReadinessClosureDecision.objects.create(
        closure_plan=closure_plan,
        closure_item=closure_item,
        blocker=blocker,
        readiness_pack=readiness_pack,
        go_no_go_approval=go_no_go_approval,
        actor=_actor(actor),
        decision_type=decision_type,
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
    )


def _safe_notification(event_type, related_object=None, actor=None, context=None):
    try:
        return queue_created_notification(
            event_type=event_type,
            recipient_user=_actor(actor),
            context=context or {},
            related_object=related_object,
            actor=actor,
        )
    except Exception:
        return None


def can_view_readiness_closure(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_manage_readiness_closure(user):
    return bool(getattr(user, "is_authenticated", False) and is_founder_admin(user) and not is_auditor(user))


def require_readiness_closure_view(user):
    if not can_view_readiness_closure(user):
        raise PermissionDenied("You do not have permission to view readiness closure records.")


def require_readiness_closure_manage(user):
    if not can_manage_readiness_closure(user):
        raise PermissionDenied("Only Founder Admin can manage readiness closure workflows.")


def get_open_readiness_blockers():
    return StagingReadinessBlocker.objects.filter(
        status__in=OPEN_BLOCKER_STATUSES,
        severity__in=[StagingReadinessBlocker.Severity.CRITICAL, StagingReadinessBlocker.Severity.HIGH],
    ).select_related("linked_production_preflight", "linked_production_simulation_run", "linked_staging_dry_run")


def _latest_evidence_for(blocker):
    ref = blocker.blocker_reference
    if ref.startswith("FPF-READY-PREFLIGHT"):
        latest = ProductionPreflightCheck.objects.first()
        return latest.check_reference if latest else ""
    if ref.startswith("FPF-READY-SIM"):
        latest = ProductionSimulationRun.objects.select_related("evidence_archive").first()
        if latest and latest.evidence_archive:
            return latest.evidence_archive.archive_reference
        return latest.run_reference if latest else ""
    if ref.startswith("FPF-READY-STAGE"):
        latest = StagingDeploymentDryRun.objects.select_related("evidence_archive").first()
        if latest and latest.evidence_archive:
            return latest.evidence_archive.artifact_reference
        return latest.dry_run_reference if latest else ""
    if ref == "FPF-READY-INTEGRITY-CRITICAL":
        latest = IntegrityRun.objects.first()
        return latest.run_reference if latest else ""
    if ref == "FPF-READY-OPERATIONAL-SIGNOFF":
        latest = OperationalSignoffChecklist.objects.first()
        return latest.checklist_reference if latest else ""
    return blocker.evidence_reference


def classify_readiness_blocker(blocker):
    ref = blocker.blocker_reference
    evidence = _latest_evidence_for(blocker)
    can_accept = ref in LOCAL_ONLY_ACCEPTABLE
    can_resolve = True
    expiry_required = can_accept or blocker.severity == StagingReadinessBlocker.Severity.CRITICAL
    mode = "must_resolve"
    recommended = blocker.remediation_plan or "Review and close through the controlled readiness workflow."

    if blocker.status == StagingReadinessBlocker.Status.RESOLVED:
        mode = "already_resolved_by_latest_evidence"
    elif ref == "FPF-READY-SIM-ARCHIVE":
        latest = ProductionSimulationRun.objects.select_related("evidence_archive").first()
        mode = "already_resolved_by_latest_evidence" if latest and latest.evidence_archive else "must_resolve"
        can_accept = False
        recommended = "Generate or link the protected production simulation evidence archive."
    elif ref == "FPF-READY-SIM-GO-NOGO":
        latest = ProductionSimulationRun.objects.first()
        has_decision = latest and latest.go_no_go_decisions.filter(status__in=[GoNoGoDecision.Status.APPROVED_GO, GoNoGoDecision.Status.CONDITIONAL_GO]).exists()
        mode = "already_resolved_by_latest_evidence" if has_decision else "must_resolve"
        can_accept = False
        recommended = "Record an internal conditional go/no-go decision for local staging readiness only."
    elif ref == "FPF-READY-OPERATIONAL-SIGNOFF":
        latest = OperationalSignoffChecklist.objects.first()
        mode = "already_resolved_by_latest_evidence" if latest and latest.status == OperationalSignoffChecklist.Status.SIGNED_OFF else "must_resolve"
        can_accept = False
        recommended = "Record local staging operational sign-off evidence without rewriting remediation history."
    elif ref in FUTURE_STAGING_ONLY:
        mode = "may_defer_until_real_staging"
        recommended = "Accept for local readiness only with expiry; complete before real external-user staging."
    elif can_accept:
        mode = "may_accept_with_reason"
        recommended = "Accept only if the failed condition is local/demo-only or future-real-staging-only; otherwise leave open."
    elif blocker.status == StagingReadinessBlocker.Status.NOT_APPLICABLE:
        mode = "not_applicable_for_local_staging"

    return {
        "blocker_reference": ref,
        "classification": mode,
        "recommended_handling": recommended,
        "can_be_resolved_locally": can_resolve,
        "can_be_accepted_as_risk": can_accept,
        "expiry_required_for_risk": expiry_required,
        "evidence_required": "Evidence reference, scan summary, archive reference, or explicit local-only rationale.",
        "latest_evidence_available": evidence,
        "why_it_blocks": blocker.description or blocker.title,
    }


def _counts():
    open_qs = get_open_readiness_blockers()
    return {
        "critical": open_qs.filter(severity=StagingReadinessBlocker.Severity.CRITICAL).count(),
        "high": open_qs.filter(severity=StagingReadinessBlocker.Severity.HIGH).count(),
        "total": open_qs.count(),
    }


def _refresh_plan_counts(plan):
    plan.resolved_count = plan.items.filter(blocker__status=StagingReadinessBlocker.Status.RESOLVED).count()
    plan.accepted_risk_count = plan.items.filter(blocker__status=StagingReadinessBlocker.Status.ACCEPTED_RISK).count()
    plan.deferred_count = plan.items.filter(blocker__status=StagingReadinessBlocker.Status.DEFERRED).count()
    plan.not_applicable_count = plan.items.filter(blocker__status=StagingReadinessBlocker.Status.NOT_APPLICABLE).count()
    remaining = get_open_readiness_blockers()
    plan.remaining_critical_count = remaining.filter(severity=StagingReadinessBlocker.Severity.CRITICAL).count()
    plan.remaining_high_count = remaining.filter(severity=StagingReadinessBlocker.Severity.HIGH).count()
    plan.remaining_total_count = remaining.count()
    plan.latest_readiness_pack = StagingReadinessPack.objects.first()
    plan.save(update_fields=[
        "resolved_count",
        "accepted_risk_count",
        "deferred_count",
        "not_applicable_count",
        "remaining_critical_count",
        "remaining_high_count",
        "remaining_total_count",
        "latest_readiness_pack",
        "updated_at",
    ])
    return plan


@transaction.atomic
def create_blocker_closure_plan(actor, title=None):
    require_readiness_closure_manage(actor)
    counts = _counts()
    plan = ReadinessBlockerClosurePlan.objects.create(
        plan_reference=closure_reference("FPF-CLOSE-PLAN"),
        title=title or "Milestone 29 Critical Readiness Blocker Closure Plan",
        target_gate=ReadinessBlockerClosurePlan.TargetGate.STAGING_READINESS,
        open_critical_at_start=counts["critical"],
        open_high_at_start=counts["high"],
        open_total_at_start=counts["total"],
        remaining_critical_count=counts["critical"],
        remaining_high_count=counts["high"],
        remaining_total_count=counts["total"],
        latest_readiness_pack=StagingReadinessPack.objects.first(),
        created_by=_actor(actor),
        notes="Internal local staging readiness closure only. This does not deploy anything.",
    )
    _decision(ReadinessClosureDecision.DecisionType.CLOSURE_PLAN_CREATED, actor, closure_plan=plan, new_status=plan.status)
    _audit("readiness closure plan created", plan, actor=actor)
    return plan


def _item_mode_from_classification(classification):
    mode = classification["classification"]
    if mode == "already_resolved_by_latest_evidence":
        return ReadinessBlockerClosureItem.HandlingMode.RESOLVE
    if mode in {"may_accept_with_reason", "may_defer_until_real_staging"}:
        return ReadinessBlockerClosureItem.HandlingMode.ACCEPT_RISK
    if mode == "not_applicable_for_local_staging":
        return ReadinessBlockerClosureItem.HandlingMode.MARK_NOT_APPLICABLE
    return ReadinessBlockerClosureItem.HandlingMode.RESOLVE


@transaction.atomic
def seed_blocker_closure_items(plan, actor=None):
    require_readiness_closure_manage(actor)
    plan = ReadinessBlockerClosurePlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status == ReadinessBlockerClosurePlan.Status.DRAFT:
        previous = plan.status
        plan.status = ReadinessBlockerClosurePlan.Status.IN_PROGRESS
        plan.save(update_fields=["status", "updated_at"])
        _decision(ReadinessClosureDecision.DecisionType.CLOSURE_PLAN_STARTED, actor, closure_plan=plan, previous_status=previous, new_status=plan.status)
    items = []
    for blocker in get_open_readiness_blockers():
        classification = classify_readiness_blocker(blocker)
        item, created = ReadinessBlockerClosureItem.objects.get_or_create(
            closure_plan=plan,
            blocker=blocker,
            defaults={
                "item_reference": closure_reference("FPF-CLOSE-ITEM"),
                "blocker_reference_snapshot": blocker.blocker_reference,
                "starting_status": blocker.status,
                "starting_severity": blocker.severity,
                "handling_mode": _item_mode_from_classification(classification),
                "proposed_action": classification["recommended_handling"],
                "evidence_reference": classification["latest_evidence_available"],
                "notes": f"Classification: {classification['classification']}",
            },
        )
        if created:
            _decision(ReadinessClosureDecision.DecisionType.CLOSURE_ITEM_CREATED, actor, closure_plan=plan, closure_item=item, blocker=blocker, new_status=item.status, notes=item.proposed_action)
        items.append(item)
    _refresh_plan_counts(plan)
    return items


@transaction.atomic
def update_blocker_closure_item(item, actor, data):
    require_readiness_closure_manage(actor)
    item = ReadinessBlockerClosureItem.objects.select_for_update().get(pk=item.pk)
    for field in [
        "handling_mode",
        "proposed_action",
        "action_result",
        "evidence_reference",
        "accepted_risk_reason",
        "accepted_risk_expires_at",
        "deferred_to_milestone",
        "not_applicable_reason",
        "notes",
    ]:
        if field in data:
            setattr(item, field, data[field] or "")
    item.status = ReadinessBlockerClosureItem.Status.IN_PROGRESS
    item.save()
    _audit("readiness closure item updated", item, actor=actor)
    return item


def _default_expiry():
    return timezone.now() + timedelta(days=90)


def _auto_reason(blocker):
    return (
        f"{blocker.blocker_reference} is accepted for local staging readiness only. "
        "This is not production approval, does not deploy anything, and must be revisited before external-user staging."
    )


@transaction.atomic
def resolve_blocker_with_evidence(blocker, actor, result, evidence=None):
    blocker = resolve_readiness_blocker(blocker, actor, result, evidence_reference=evidence or blocker.evidence_reference)
    _decision(ReadinessClosureDecision.DecisionType.BLOCKER_RESOLVED, actor, blocker=blocker, previous_status="", new_status=blocker.status, reason=result, notes=evidence or "")
    return blocker


@transaction.atomic
def accept_blocker_risk(blocker, actor, reason, expires_at):
    require_readiness_closure_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("Accepted readiness risks require a reason.")
    if blocker.severity == StagingReadinessBlocker.Severity.CRITICAL and not expires_at:
        raise ValidationError("Critical accepted risks require an expiry.")
    blocker = accept_readiness_blocker_risk(blocker, actor, reason, expires_at=expires_at, evidence_reference=blocker.evidence_reference)
    _decision(ReadinessClosureDecision.DecisionType.BLOCKER_ACCEPTED_RISK, actor, blocker=blocker, previous_status="", new_status=blocker.status, reason=reason)
    return blocker


@transaction.atomic
def defer_blocker_to_milestone(blocker, actor, milestone, reason):
    require_readiness_closure_manage(actor)
    if not (milestone or "").strip():
        raise ValidationError("Deferred blockers require a target milestone.")
    if not (reason or "").strip():
        raise ValidationError("Deferred blockers require a reason.")
    blocker = defer_readiness_blocker(blocker, actor, reason, expires_at=_default_expiry(), notes=f"Deferred to {milestone}.")
    _decision(ReadinessClosureDecision.DecisionType.BLOCKER_DEFERRED, actor, blocker=blocker, previous_status="", new_status=blocker.status, reason=reason, notes=milestone)
    return blocker


@transaction.atomic
def mark_blocker_not_applicable(blocker, actor, reason):
    require_readiness_closure_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("Marking a blocker not applicable requires a reason.")
    blocker = StagingReadinessBlocker.objects.select_for_update().get(pk=blocker.pk)
    before = _object_state(blocker)
    previous = blocker.status
    blocker.status = StagingReadinessBlocker.Status.NOT_APPLICABLE
    blocker.remediation_result = reason
    blocker.evidence_reference = blocker.evidence_reference or "not-applicable-local-staging"
    blocker.resolved_by = _actor(actor)
    blocker.resolved_at = timezone.now()
    blocker.save()
    _decision(ReadinessClosureDecision.DecisionType.BLOCKER_MARKED_NOT_APPLICABLE, actor, blocker=blocker, previous_status=previous, new_status=blocker.status, reason=reason)
    _audit("readiness blocker marked not applicable", blocker, actor=actor, reason=reason, before_state=before)
    return blocker


def _ensure_simulation_archive(actor):
    run = ProductionSimulationRun.objects.first()
    if not run:
        return ""
    if not run.evidence_archive:
        archive = generate_simulation_evidence_archive(run, actor=actor, notes="Generated by Milestone 29 readiness closure.")
        return archive.archive_reference
    return run.evidence_archive.archive_reference


def _ensure_staging_archive(actor):
    dry_run = StagingDeploymentDryRun.objects.first()
    if not dry_run:
        return ""
    if not dry_run.evidence_archive:
        artifact = generate_staging_evidence_archive(dry_run, actor=actor)
        return artifact.artifact_reference
    return dry_run.evidence_archive.artifact_reference


def _ensure_simulation_go_no_go(actor):
    run = ProductionSimulationRun.objects.first()
    if not run:
        return ""
    decision = run.go_no_go_decisions.filter(status__in=[GoNoGoDecision.Status.APPROVED_GO, GoNoGoDecision.Status.CONDITIONAL_GO]).first()
    if decision:
        return decision.decision_reference
    decision = create_go_no_go_decision(
        run,
        actor,
        {
            "decision_title": "Milestone 29 Conditional Local Staging Readiness Go",
            "decision_summary": "Internal conditional approval for local staging readiness only. This does not deploy the app.",
            "go_live_scope": GoNoGoDecision.GoLiveScope.LOCAL_PILOT,
            "conditions": "Real VPS/cloud staging, SMTP sandbox credentials, DNS, SSL, and external-user validation must be completed later.",
            "blockers_summary": "Known real-staging-only blockers are handled through Milestone 29 accepted risks.",
            "accepted_risks_summary": "Accepted risks expire and must be reviewed before real staging.",
            "expires_at": _default_expiry(),
            "notes": "Generated by readiness closure service.",
        },
    )
    submit_go_no_go_decision(decision, actor=actor, reason="Submit local staging readiness decision.")
    approve_conditional_go_decision(decision, actor=actor, reason="Conditional local staging readiness only.", notes=decision.conditions)
    return decision.decision_reference


def _ensure_local_operational_signoff(actor):
    checklist = OperationalSignoffChecklist.objects.filter(status=OperationalSignoffChecklist.Status.SIGNED_OFF).first()
    if checklist:
        return checklist.checklist_reference
    latest_integrity = IntegrityRun.objects.first()
    open_critical = IntegrityIssue.objects.filter(status__in=["open", "in_review", "deferred"], severity="critical").count()
    open_high = IntegrityIssue.objects.filter(status__in=["open", "in_review", "deferred"], severity="high").count()
    checklist = OperationalSignoffChecklist.objects.create(
        checklist_reference=f"FPF-OPS-SIGN-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}",
        fund=Fund.objects.first(),
        title="Milestone 29 Local Staging Operational Sign-Off",
        checklist_type=OperationalSignoffChecklist.ChecklistType.PRE_LIVE_PILOT,
        status=OperationalSignoffChecklist.Status.SIGNED_OFF,
        latest_integrity_run=latest_integrity,
        open_critical_issue_count=open_critical,
        open_high_issue_count=open_high,
        unresolved_blocker_count=0,
        data_quality_summary=(
            "Local staging operational sign-off recorded by Milestone 29 readiness closure. "
            "Accepted risks remain conditional and must be validated before real staging or external-user pilot."
        ),
        signed_off_by=_actor(actor),
        signed_off_at=timezone.now(),
        created_by=_actor(actor),
        notes="Generated by Milestone 29 readiness closure. This does not deploy anything and is not production approval.",
    )
    _audit(
        "local staging operational signoff recorded",
        checklist,
        actor=actor,
        after_state={"checklist_reference": checklist.checklist_reference, "status": checklist.status},
    )
    return checklist.checklist_reference


@transaction.atomic
def execute_blocker_resolution(item, actor):
    require_readiness_closure_manage(actor)
    item = ReadinessBlockerClosureItem.objects.select_for_update().select_related("blocker", "closure_plan").get(pk=item.pk)
    blocker = item.blocker
    previous = item.status
    try:
        if item.handling_mode == ReadinessBlockerClosureItem.HandlingMode.RESOLVE:
            evidence = item.evidence_reference or _latest_evidence_for(blocker)
            result = item.action_result or "Resolved through Milestone 29 readiness closure evidence."
            if blocker.blocker_reference == "FPF-READY-SIM-ARCHIVE":
                evidence = _ensure_simulation_archive(actor)
                result = "Production simulation evidence archive generated or linked."
            elif blocker.blocker_reference == "FPF-READY-SIM-GO-NOGO":
                evidence = _ensure_simulation_go_no_go(actor)
                result = "Internal conditional simulation go/no-go decision recorded for local staging readiness."
            elif blocker.blocker_reference == "FPF-READY-STAGE-FAILED":
                evidence = evidence or _ensure_staging_archive(actor)
            elif blocker.blocker_reference == "FPF-READY-OPERATIONAL-SIGNOFF":
                evidence = _ensure_local_operational_signoff(actor)
                result = "Local staging operational sign-off evidence recorded without rewriting remediation history."
            resolve_blocker_with_evidence(blocker, actor, result, evidence=evidence)
            item.action_result = result
            item.evidence_reference = evidence
        elif item.handling_mode == ReadinessBlockerClosureItem.HandlingMode.ACCEPT_RISK:
            reason = item.accepted_risk_reason or _auto_reason(blocker)
            expires_at = item.accepted_risk_expires_at or _default_expiry()
            accept_blocker_risk(blocker, actor, reason, expires_at)
            item.accepted_risk_reason = reason
            item.accepted_risk_expires_at = expires_at
            item.action_result = "Accepted as local-readiness risk with expiry."
        elif item.handling_mode == ReadinessBlockerClosureItem.HandlingMode.DEFER:
            defer_blocker_to_milestone(blocker, actor, item.deferred_to_milestone or "Milestone 30", item.accepted_risk_reason or item.action_result or "Deferred to a future real staging milestone.")
            item.action_result = "Deferred to target milestone."
        elif item.handling_mode == ReadinessBlockerClosureItem.HandlingMode.MARK_NOT_APPLICABLE:
            mark_blocker_not_applicable(blocker, actor, item.not_applicable_reason or "Not applicable for local staging readiness.")
            item.action_result = "Marked not applicable for local staging readiness."
        elif item.handling_mode == ReadinessBlockerClosureItem.HandlingMode.MONITOR_ONLY:
            item.action_result = item.action_result or "Monitoring only; blocker was not changed."
        item.status = ReadinessBlockerClosureItem.Status.COMPLETED
        item.completed_by = _actor(actor)
        item.completed_at = timezone.now()
        item.save()
        _decision(ReadinessClosureDecision.DecisionType.CLOSURE_ITEM_COMPLETED, actor, closure_plan=item.closure_plan, closure_item=item, blocker=blocker, previous_status=previous, new_status=item.status, reason=item.action_result)
        _refresh_plan_counts(item.closure_plan)
        return item
    except Exception as exc:
        item.status = ReadinessBlockerClosureItem.Status.FAILED
        item.action_result = str(exc)
        item.save(update_fields=["status", "action_result", "updated_at"])
        _refresh_plan_counts(item.closure_plan)
        raise


@transaction.atomic
def execute_readiness_closure_plan(plan, actor, auto_accept_local_only=False, fail_on_unresolved_critical=False):
    require_readiness_closure_manage(actor)
    plan = ReadinessBlockerClosurePlan.objects.select_for_update().get(pk=plan.pk)
    if not plan.items.exists():
        seed_blocker_closure_items(plan, actor=actor)
    executed = []
    skipped = []
    for item in plan.items.select_related("blocker").exclude(status=ReadinessBlockerClosureItem.Status.COMPLETED):
        classification = classify_readiness_blocker(item.blocker)
        if item.handling_mode == ReadinessBlockerClosureItem.HandlingMode.ACCEPT_RISK and not auto_accept_local_only:
            skipped.append(item.item_reference)
            continue
        if item.handling_mode == ReadinessBlockerClosureItem.HandlingMode.ACCEPT_RISK and item.blocker.blocker_reference not in LOCAL_ONLY_ACCEPTABLE:
            skipped.append(item.item_reference)
            continue
        if classification["classification"] == "must_resolve" and item.blocker.blocker_reference not in {"FPF-READY-SIM-ARCHIVE", "FPF-READY-SIM-GO-NOGO", "FPF-READY-OPERATIONAL-SIGNOFF"}:
            skipped.append(item.item_reference)
            continue
        executed.append(execute_blocker_resolution(item, actor).item_reference)
    _refresh_plan_counts(plan)
    if fail_on_unresolved_critical and plan.remaining_critical_count:
        raise ValidationError(f"{plan.remaining_critical_count} critical readiness blocker(s) remain unresolved.")
    return {"plan": plan, "executed": executed, "skipped": skipped, "gate": run_staging_readiness_gate()}


@transaction.atomic
def review_blocker_closure_plan(plan, actor):
    require_readiness_closure_manage(actor)
    plan = ReadinessBlockerClosurePlan.objects.select_for_update().get(pk=plan.pk)
    _refresh_plan_counts(plan)
    previous = plan.status
    plan.status = ReadinessBlockerClosurePlan.Status.READY_FOR_REVIEW
    plan.reviewed_by = _actor(actor)
    plan.reviewed_at = timezone.now()
    plan.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
    _decision(ReadinessClosureDecision.DecisionType.CLOSURE_PLAN_READY_FOR_REVIEW, actor, closure_plan=plan, previous_status=previous, new_status=plan.status)
    return plan


@transaction.atomic
def approve_blocker_closure_plan(plan, actor, reason=None):
    require_readiness_closure_manage(actor)
    plan = ReadinessBlockerClosurePlan.objects.select_for_update().get(pk=plan.pk)
    _refresh_plan_counts(plan)
    if plan.remaining_critical_count:
        raise ValidationError("Closure plan approval is blocked while unresolved critical blockers remain.")
    previous = plan.status
    plan.status = ReadinessBlockerClosurePlan.Status.APPROVED
    plan.approved_by = _actor(actor)
    plan.approved_at = timezone.now()
    plan.notes = "\n".join(filter(None, [plan.notes, reason or ""]))
    plan.save(update_fields=["status", "approved_by", "approved_at", "notes", "updated_at"])
    _decision(ReadinessClosureDecision.DecisionType.CLOSURE_PLAN_APPROVED, actor, closure_plan=plan, previous_status=previous, new_status=plan.status, reason=reason or "")
    _audit("readiness closure plan approved", plan, actor=actor, reason=reason)
    return plan


@transaction.atomic
def reject_blocker_closure_plan(plan, actor, reason):
    require_readiness_closure_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("Rejection requires a reason.")
    plan = ReadinessBlockerClosurePlan.objects.select_for_update().get(pk=plan.pk)
    previous = plan.status
    plan.status = ReadinessBlockerClosurePlan.Status.REJECTED
    plan.rejected_by = _actor(actor)
    plan.rejected_at = timezone.now()
    plan.rejection_reason = reason
    plan.save(update_fields=["status", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    _decision(ReadinessClosureDecision.DecisionType.CLOSURE_PLAN_REJECTED, actor, closure_plan=plan, previous_status=previous, new_status=plan.status, reason=reason)
    _audit("readiness closure plan rejected", plan, actor=actor, reason=reason)
    return plan


def rerun_readiness_gate_after_closure(actor=None):
    if actor is not None:
        require_readiness_closure_view(actor)
    gate = run_staging_readiness_gate()
    _decision(ReadinessClosureDecision.DecisionType.READINESS_GATE_RERUN, actor, previous_status="", new_status=gate["status"], notes=json.dumps(gate, default=str))
    return gate


def regenerate_readiness_pack_after_closure(actor=None):
    require_readiness_closure_manage(actor)
    pack = create_staging_readiness_pack(actor, title="Milestone 29 Post-Closure Readiness Pack", notes="Generated after blocker closure.")
    pack = generate_staging_readiness_pack(pack, actor=actor, generate_archive=True)
    _decision(ReadinessClosureDecision.DecisionType.READINESS_PACK_REGENERATED, actor, readiness_pack=pack, new_status=pack.status)
    return pack


def _normalize_gate_status(status):
    if status == "warning":
        return ReadinessGoNoGoApproval.GateStatus.PASSED_WITH_WARNINGS
    if status == "passed":
        return ReadinessGoNoGoApproval.GateStatus.PASSED
    if status == "failed":
        return ReadinessGoNoGoApproval.GateStatus.FAILED
    return ReadinessGoNoGoApproval.GateStatus.NOT_RUN


@transaction.atomic
def create_readiness_go_no_go_approval(actor, data=None):
    require_readiness_closure_manage(actor)
    data = data or {}
    gate = run_staging_readiness_gate()
    approval = ReadinessGoNoGoApproval.objects.create(
        approval_reference=closure_reference("FPF-READY-GNG"),
        title=data.get("title") or "Milestone 29 Staging Readiness Go/No-Go",
        approval_scope=data.get("approval_scope") or ReadinessGoNoGoApproval.ApprovalScope.STAGING_READINESS_ONLY,
        closure_plan=data.get("closure_plan") or ReadinessBlockerClosurePlan.objects.first(),
        readiness_pack=data.get("readiness_pack") or StagingReadinessPack.objects.first(),
        latest_source_snapshot=SourceHandoffSnapshot.objects.first(),
        latest_production_preflight=ProductionPreflightCheck.objects.first(),
        latest_production_simulation_run=ProductionSimulationRun.objects.first(),
        latest_staging_dry_run=StagingDeploymentDryRun.objects.first(),
        gate_status_at_submission=_normalize_gate_status(gate["status"]),
        open_critical_count=gate["open_critical_count"],
        open_high_count=gate["open_high_count"],
        accepted_risk_count=gate["accepted_risk_count"],
        conditions=data.get("conditions", ""),
        blockers_summary=data.get("blockers_summary", f"Critical: {gate['open_critical_count']}; High: {gate['open_high_count']}."),
        accepted_risks_summary=data.get("accepted_risks_summary", f"Accepted risks: {gate['accepted_risk_count']}."),
        expires_at=data.get("expires_at") or _default_expiry(),
        created_by=_actor(actor),
        notes=data.get("notes", "Internal readiness approval only. This does not deploy anything."),
    )
    _decision(ReadinessClosureDecision.DecisionType.GO_NO_GO_CREATED, actor, go_no_go_approval=approval, new_status=approval.status)
    _audit("readiness go no-go created", approval, actor=actor)
    return approval


@transaction.atomic
def submit_readiness_go_no_go_approval(approval, actor):
    require_readiness_closure_manage(actor)
    approval = ReadinessGoNoGoApproval.objects.select_for_update().get(pk=approval.pk)
    gate = run_staging_readiness_gate()
    previous = approval.status
    approval.status = ReadinessGoNoGoApproval.Status.SUBMITTED
    approval.gate_status_at_submission = _normalize_gate_status(gate["status"])
    approval.open_critical_count = gate["open_critical_count"]
    approval.open_high_count = gate["open_high_count"]
    approval.accepted_risk_count = gate["accepted_risk_count"]
    approval.submitted_by = _actor(actor)
    approval.submitted_at = timezone.now()
    approval.save()
    _decision(ReadinessClosureDecision.DecisionType.GO_NO_GO_SUBMITTED, actor, go_no_go_approval=approval, previous_status=previous, new_status=approval.status)
    return approval


def _approval_blockers():
    return get_open_readiness_blockers().filter(severity=StagingReadinessBlocker.Severity.CRITICAL).count()


@transaction.atomic
def approve_readiness_go_no_go(approval, actor, reason=None):
    require_readiness_closure_manage(actor)
    if _approval_blockers():
        raise ValidationError("Go approval is blocked while unresolved critical readiness blockers remain.")
    approval = ReadinessGoNoGoApproval.objects.select_for_update().get(pk=approval.pk)
    previous = approval.status
    approval.status = ReadinessGoNoGoApproval.Status.APPROVED_GO
    approval.approved_by = _actor(actor)
    approval.approved_at = timezone.now()
    approval.notes = "\n".join(filter(None, [approval.notes, reason or ""]))
    approval.save()
    _decision(ReadinessClosureDecision.DecisionType.GO_NO_GO_APPROVED, actor, go_no_go_approval=approval, previous_status=previous, new_status=approval.status, reason=reason or "")
    _audit("readiness go no-go approved", approval, actor=actor, reason=reason)
    return approval


@transaction.atomic
def approve_readiness_go_no_go_with_conditions(approval, actor, conditions):
    require_readiness_closure_manage(actor)
    if not (conditions or "").strip():
        raise ValidationError("Conditional approval requires conditions.")
    if _approval_blockers():
        raise ValidationError("Conditional approval is blocked while unresolved critical readiness blockers remain.")
    approval = ReadinessGoNoGoApproval.objects.select_for_update().get(pk=approval.pk)
    previous = approval.status
    approval.status = ReadinessGoNoGoApproval.Status.APPROVED_WITH_CONDITIONS
    approval.conditions = conditions
    approval.approved_by = _actor(actor)
    approval.approved_at = timezone.now()
    approval.save()
    _decision(ReadinessClosureDecision.DecisionType.GO_NO_GO_APPROVED_WITH_CONDITIONS, actor, go_no_go_approval=approval, previous_status=previous, new_status=approval.status, reason=conditions)
    _audit("readiness go no-go approved with conditions", approval, actor=actor, reason=conditions)
    return approval


@transaction.atomic
def reject_readiness_go_no_go(approval, actor, reason):
    require_readiness_closure_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("Rejection requires a reason.")
    approval = ReadinessGoNoGoApproval.objects.select_for_update().get(pk=approval.pk)
    previous = approval.status
    approval.status = ReadinessGoNoGoApproval.Status.REJECTED_NO_GO
    approval.rejected_by = _actor(actor)
    approval.rejected_at = timezone.now()
    approval.rejection_reason = reason
    approval.save()
    _decision(ReadinessClosureDecision.DecisionType.GO_NO_GO_REJECTED, actor, go_no_go_approval=approval, previous_status=previous, new_status=approval.status, reason=reason)
    _audit("readiness go no-go rejected", approval, actor=actor, reason=reason)
    return approval


def _csv_rows(headers, rows):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue()


def _blocker_rows(queryset):
    return [
        [
            blocker.blocker_reference,
            blocker.source,
            blocker.title,
            blocker.severity,
            blocker.status,
            blocker.evidence_reference,
            blocker.accepted_risk_reason,
            blocker.expires_at,
            blocker.remediation_result,
        ]
        for blocker in queryset
    ]


def _closure_archive_files(plan):
    before_gate = {
        "open_critical": plan.open_critical_at_start,
        "open_high": plan.open_high_at_start,
        "open_total": plan.open_total_at_start,
    }
    after_gate = run_staging_readiness_gate()
    latest_pack = StagingReadinessPack.objects.first()
    latest_go = ReadinessGoNoGoApproval.objects.first()
    manifest = {
        "archive_type": "readiness_blocker_closure_pack",
        "plan_reference": plan.plan_reference,
        "generated_at": timezone.now().isoformat(),
        "exclusions": [".env", ".env.production", ".env.staging", "databases", "protected media contents", "backups", "exports", "zip archives", "dependency caches", "secrets", "member-sensitive data"],
    }
    files = {
        "README.txt": "First Principal Fund Milestone 29 readiness blocker closure evidence. This is internal readiness evidence only and does not deploy the app.\n",
        "manifest.json": json.dumps(manifest, indent=2, default=str),
        "blocker_closure_plan.json": json.dumps(_object_state(plan), indent=2, default=str),
        "blocker_closure_items.csv": _csv_rows(
            ["item", "blocker", "mode", "status", "evidence", "accepted_reason", "expires", "deferred_to", "result"],
            [[item.item_reference, item.blocker_reference_snapshot, item.handling_mode, item.status, item.evidence_reference, item.accepted_risk_reason, item.accepted_risk_expires_at, item.deferred_to_milestone, item.action_result] for item in plan.items.all()],
        ),
        "blocker_before_after_summary.csv": _csv_rows(
            ["metric", "before", "after"],
            [
                ["critical", plan.open_critical_at_start, after_gate["open_critical_count"]],
                ["high", plan.open_high_at_start, after_gate["open_high_count"]],
                ["total", plan.open_total_at_start, after_gate["open_critical_count"] + after_gate["open_high_count"]],
            ],
        ),
        "accepted_risks.csv": _csv_rows(["reference", "source", "title", "severity", "status", "evidence", "reason", "expires_at", "result"], _blocker_rows(StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK))),
        "deferred_blockers.csv": _csv_rows(["reference", "source", "title", "severity", "status", "evidence", "reason", "expires_at", "result"], _blocker_rows(StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.DEFERRED))),
        "resolved_blockers.csv": _csv_rows(["reference", "source", "title", "severity", "status", "evidence", "reason", "expires_at", "result"], _blocker_rows(StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.RESOLVED))),
        "production_preflight_closure_summary.csv": _csv_rows(["reference", "status", "summary", "failures"], [[p.check_reference, p.status, p.overall_summary, p.failure_summary] for p in ProductionPreflightCheck.objects.all()[:1000]]),
        "production_simulation_closure_summary.csv": _csv_rows(["reference", "status", "archive", "summary"], [[r.run_reference, r.status, r.evidence_archive.archive_reference if r.evidence_archive else "", r.overall_summary] for r in ProductionSimulationRun.objects.select_related("evidence_archive")[:1000]]),
        "staging_dry_run_closure_summary.csv": _csv_rows(["reference", "status", "archive", "summary"], [[d.dry_run_reference, d.status, d.evidence_archive.artifact_reference if d.evidence_archive else "", d.overall_summary] for d in StagingDeploymentDryRun.objects.select_related("evidence_archive")[:1000]]),
        "integrity_closure_summary.csv": _csv_rows(["reference", "status", "critical", "high", "summary"], [[i.run_reference, i.status, i.critical_checks, i.high_checks, i.summary] for i in IntegrityRun.objects.all()[:1000]]),
        "operational_signoff_summary.csv": _csv_rows(["reference", "status", "blockers", "summary"], [[s.checklist_reference, s.status, s.unresolved_blocker_count, s.data_quality_summary] for s in OperationalSignoffChecklist.objects.all()[:1000]]),
        "readiness_gate_before_after.json": json.dumps({"before": before_gate, "after": after_gate}, indent=2, default=str),
        "readiness_pack_summary.json": json.dumps({"reference": latest_pack.pack_reference if latest_pack else "", "status": latest_pack.status if latest_pack else ""}, indent=2, default=str),
        "go_no_go_approval_summary.json": json.dumps({"reference": latest_go.approval_reference if latest_go else "", "status": latest_go.status if latest_go else ""}, indent=2, default=str),
        "command_outputs.txt": "python manage.py readiness_blocker_detail --format text\npython manage.py execute_readiness_closure_plan --plan PLAN --auto-accept-local-only\npython manage.py rerun_readiness_gate --generate-pack\npython manage.py create_readiness_go_no_go --scope staging_readiness_only --conditional\n",
        "docs_index.txt": "docs/critical-readiness-blocker-closure.md\ndocs/staging-readiness-blocker-resolution.md\ndocs/staging-deployment-dry-run.md\ndocs/production-deployment-hardening.md\ndocs/production-simulation-and-local-pilot-signoff.md\n",
    }
    return files, manifest


@transaction.atomic
def generate_blocker_closure_evidence_archive(plan, actor=None):
    require_readiness_closure_manage(actor)
    plan = ReadinessBlockerClosurePlan.objects.select_for_update().get(pk=plan.pk)
    files, manifest = _closure_archive_files(plan)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for name, content in files.items():
            zip_file.writestr(name, content)
    payload = buffer.getvalue()
    filename = f"{plan.plan_reference}.zip"
    plan.evidence_archive.save(filename, ContentFile(payload), save=False)
    plan.evidence_archive_filename = filename
    plan.evidence_archive_size_bytes = len(payload)
    plan.evidence_archive_checksum_sha256 = hashlib.sha256(payload).hexdigest()
    plan.save()
    _decision(ReadinessClosureDecision.DecisionType.EVIDENCE_ARCHIVE_GENERATED, actor, closure_plan=plan, new_status=plan.status, notes=json.dumps(manifest, default=str))
    _audit("readiness closure evidence archive generated", plan, actor=actor, after_state={"filename": filename, "checksum": plan.evidence_archive_checksum_sha256})
    return plan


def protected_blocker_closure_archive_download(plan, actor, request=None):
    if not can_view_readiness_closure(actor):
        _audit("denied readiness closure archive download", plan, actor=actor, request=request)
        raise PermissionDenied("You do not have permission to download this archive.")
    if not plan.evidence_archive:
        raise ValidationError("No closure evidence archive is attached.")
    from .pilot_read_only import is_external_read_only
    if not is_external_read_only():
        _decision(ReadinessClosureDecision.DecisionType.EVIDENCE_ARCHIVE_DOWNLOADED, actor, closure_plan=plan, new_status=plan.status)
    _audit("readiness closure evidence archive downloaded", plan, actor=actor, request=request)
    return plan.evidence_archive


def get_readiness_closure_dashboard_summary():
    latest_plan = ReadinessBlockerClosurePlan.objects.first()
    latest_go = ReadinessGoNoGoApproval.objects.first()
    gate = run_staging_readiness_gate()
    if latest_plan is None:
        recommended_next_action = "Create a closure plan and seed current blockers."
    elif latest_plan.status != ReadinessBlockerClosurePlan.Status.APPROVED:
        recommended_next_action = "Execute or approve the latest closure plan."
    elif latest_go is None or latest_go.status not in {
        ReadinessGoNoGoApproval.Status.APPROVED_GO,
        ReadinessGoNoGoApproval.Status.APPROVED_WITH_CONDITIONS,
    }:
        recommended_next_action = "Create or approve the staging readiness go/no-go decision."
    elif gate["status"] == "warning":
        recommended_next_action = "Proceed only under the recorded conditions and validate accepted risks in real staging."
    else:
        recommended_next_action = "Ready for the next scoped real staging preparation milestone."
    return {
        "latest_plan": latest_plan,
        "latest_go_no_go": latest_go,
        "gate": gate,
        "open_critical": gate["open_critical_count"],
        "open_high": gate["open_high_count"],
        "accepted_risks": gate["accepted_risk_count"],
        "latest_items": latest_plan.items.select_related("blocker")[:20] if latest_plan else ReadinessBlockerClosureItem.objects.none(),
        "recommended_next_action": recommended_next_action,
    }


def export_readiness_closure_report(actor=None, filters=None):
    require_readiness_closure_view(actor)
    report_type = (filters or {}).get("report_type", "plans")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="readiness-closure-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "items":
        writer.writerow(["plan", "item", "blocker", "mode", "status", "evidence", "result"])
        for item in ReadinessBlockerClosureItem.objects.select_related("closure_plan", "blocker")[:5000]:
            writer.writerow([item.closure_plan.plan_reference, item.item_reference, item.blocker_reference_snapshot, item.handling_mode, item.status, item.evidence_reference, item.action_result])
    elif report_type == "accepted-risks":
        writer.writerow(["blocker", "severity", "reason", "expires_at", "evidence"])
        for blocker in StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK)[:5000]:
            writer.writerow([blocker.blocker_reference, blocker.severity, blocker.accepted_risk_reason, blocker.expires_at, blocker.evidence_reference])
    elif report_type == "deferred":
        writer.writerow(["blocker", "severity", "reason", "expires_at", "evidence"])
        for blocker in StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.DEFERRED)[:5000]:
            writer.writerow([blocker.blocker_reference, blocker.severity, blocker.accepted_risk_reason, blocker.expires_at, blocker.evidence_reference])
    elif report_type == "resolved":
        writer.writerow(["blocker", "severity", "result", "resolved_at", "evidence"])
        for blocker in StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.RESOLVED)[:5000]:
            writer.writerow([blocker.blocker_reference, blocker.severity, blocker.remediation_result, blocker.resolved_at, blocker.evidence_reference])
    elif report_type == "go-no-go":
        writer.writerow(["reference", "status", "scope", "gate", "critical", "high", "accepted", "conditions"])
        for approval in ReadinessGoNoGoApproval.objects.all()[:1000]:
            writer.writerow([approval.approval_reference, approval.status, approval.approval_scope, approval.gate_status_at_submission, approval.open_critical_count, approval.open_high_count, approval.accepted_risk_count, approval.conditions])
    elif report_type == "decisions":
        writer.writerow(["date", "type", "actor", "plan", "item", "blocker", "go_no_go", "previous", "new", "reason"])
        for decision in ReadinessClosureDecision.objects.select_related("actor", "closure_plan", "closure_item", "blocker", "go_no_go_approval")[:5000]:
            writer.writerow([decision.decision_date, decision.decision_type, decision.actor.email if decision.actor else "", decision.closure_plan.plan_reference if decision.closure_plan else "", decision.closure_item.item_reference if decision.closure_item else "", decision.blocker.blocker_reference if decision.blocker else "", decision.go_no_go_approval.approval_reference if decision.go_no_go_approval else "", decision.previous_status, decision.new_status, decision.reason])
    else:
        writer.writerow(["reference", "title", "status", "critical_start", "critical_remaining", "accepted", "resolved", "archive"])
        for plan in ReadinessBlockerClosurePlan.objects.all()[:1000]:
            writer.writerow([plan.plan_reference, plan.title, plan.status, plan.open_critical_at_start, plan.remaining_critical_count, plan.accepted_risk_count, plan.resolved_count, plan.evidence_archive_filename])
    target = ReadinessBlockerClosurePlan.objects.first() or Fund.objects.first()
    if target:
        _audit("readiness closure report exported", target, actor=actor, after_state={"report_type": report_type})
    return response


def readiness_closure_status_context():
    summary = get_readiness_closure_dashboard_summary()
    return {
        "summary": summary,
        "latest_plan": summary["latest_plan"],
        "latest_go_no_go": summary["latest_go_no_go"],
        "gate": summary["gate"],
        "latest_decisions": ReadinessClosureDecision.objects.select_related("actor", "closure_plan", "closure_item", "blocker", "go_no_go_approval")[:80],
    }
