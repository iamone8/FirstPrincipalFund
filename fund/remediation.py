import csv
import hashlib
from datetime import date, datetime, timedelta
from io import StringIO
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone

from accounts.models import MemberProfile, Role, SecurityPolicySetting, UserTwoFactor
from .integrity import (
    FINANCE_INTEGRITY_CATEGORIES,
    SECRETARY_INTEGRITY_CATEGORIES,
    accept_integrity_issue_risk,
    defer_integrity_issue,
    is_integrity_auditor,
    is_integrity_founder_admin,
    is_integrity_investment_officer,
    is_integrity_loans_officer,
    is_integrity_secretary,
    is_integrity_treasurer,
    resolve_integrity_issue,
    user_role_name,
)
from .models import (
    AuditLog,
    BackupRecord,
    DocumentAcknowledgement,
    ExportPack,
    Fund,
    GovernanceDecision,
    IntegrityCategory,
    IntegrityIssue,
    IntegritySeverity,
    IntegrityRun,
    MonthlyValuation,
    NotificationEventLog,
    NotificationMessage,
    OperationalSignoffChecklist,
    OperationalSignoffItem,
    Phase1ReadinessCheck,
    RemediationDecision,
    RemediationEvidence,
    RemediationException,
    RemediationPlan,
    RemediationPlanIssue,
    RemediationPolicySetting,
    RemediationReview,
    RemediationSlaStatus,
    RemediationTask,
)


ACTIVE_ISSUE_STATUSES = {
    IntegrityIssue.Status.OPEN,
    IntegrityIssue.Status.IN_REVIEW,
    IntegrityIssue.Status.DEFERRED,
}

TERMINAL_PLAN_STATUSES = {
    RemediationPlan.Status.SIGNED_OFF,
    RemediationPlan.Status.CANCELLED,
    RemediationPlan.Status.ARCHIVED,
}

ACTIVE_TASK_STATUSES = {
    RemediationTask.Status.NOT_STARTED,
    RemediationTask.Status.IN_PROGRESS,
    RemediationTask.Status.BLOCKED,
    RemediationTask.Status.READY_FOR_REVIEW,
}


def remediation_reference(prefix):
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


def _decision(
    decision_type,
    actor=None,
    *,
    plan=None,
    task=None,
    evidence=None,
    review=None,
    exception=None,
    checklist=None,
    item=None,
    issue=None,
    previous_status=None,
    new_status=None,
    reason="",
    notes="",
    governance_decision=None,
):
    return RemediationDecision.objects.create(
        remediation_plan=plan,
        remediation_task=task,
        remediation_evidence=evidence,
        remediation_review=review,
        remediation_exception=exception,
        signoff_checklist=checklist,
        signoff_item=item,
        integrity_issue=issue,
        decision_type=decision_type,
        actor=_actor(actor),
        previous_status=previous_status,
        new_status=new_status,
        reason=reason or "",
        notes=notes or "",
        linked_governance_decision=governance_decision,
    )


def _first_user_for_role(role_name):
    if not role_name or role_name == "None":
        return None
    return (
        get_user_model()
        .objects.filter(is_active=True, profile__role__name=role_name)
        .select_related("profile__role")
        .order_by("id")
        .first()
    )


def _safe_notification(event_type, recipient_user=None, actor=None, context=None, related_object=None, priority=None):
    try:
        from .services import queue_created_notification

        if recipient_user is None:
            role_name = getattr(related_object, "owner_role", None) or getattr(related_object, "assigned_role", None)
            recipient_user = _first_user_for_role(role_name)
        if recipient_user is None:
            recipient_user = _first_user_for_role("Founder Admin")
        if recipient_user is None:
            return None
        return queue_created_notification(
            event_type=event_type,
            recipient_user=recipient_user,
            context=context or {},
            related_object=related_object,
            actor=actor,
            priority=priority or NotificationMessage.Priority.HIGH,
        )
    except Exception as exc:
        try:
            NotificationEventLog.objects.create(
                event_reference=remediation_reference("FPF-NOTIF-EVT"),
                event_type=event_type,
                status=NotificationEventLog.Status.FAILED,
                actor=_actor(actor),
                recipient_user=recipient_user,
                details=str(exc),
                related_object_type=related_object.__class__.__name__ if related_object else "",
                related_object_id=str(getattr(related_object, "pk", "")) if related_object else "",
            )
        except Exception:
            pass
        return None


def can_view_remediation(user):
    return (
        is_integrity_founder_admin(user)
        or is_integrity_treasurer(user)
        or is_integrity_secretary(user)
        or is_integrity_auditor(user)
        or is_integrity_loans_officer(user)
        or is_integrity_investment_officer(user)
    )


def can_edit_remediation_policy(user):
    return is_integrity_founder_admin(user)


def _category_for_plan(plan=None, issue=None):
    if issue is not None:
        return issue.category
    if plan is None:
        return None
    linked = plan.plan_issues.exclude(status=RemediationPlanIssue.Status.REMOVED).select_related("integrity_issue").first()
    return linked.integrity_issue.category if linked else None


def can_manage_remediation_plan(user, plan=None, issue=None):
    if not getattr(user, "is_authenticated", False) or is_integrity_auditor(user):
        return False
    if is_integrity_founder_admin(user):
        return True
    category = _category_for_plan(plan, issue)
    if is_integrity_treasurer(user):
        return category in FINANCE_INTEGRITY_CATEGORIES or category is None or getattr(plan, "plan_type", None) == RemediationPlan.PlanType.FINANCE_REMEDIATION
    if is_integrity_secretary(user):
        return category in SECRETARY_INTEGRITY_CATEGORIES or category is None or getattr(plan, "plan_type", None) in {
            RemediationPlan.PlanType.GOVERNANCE_REMEDIATION,
            RemediationPlan.PlanType.OPERATIONS_REMEDIATION,
        }
    if is_integrity_loans_officer(user):
        return category in {IntegrityCategory.LOANS, IntegrityCategory.LOAN_CONTROLS} or category is None
    if is_integrity_investment_officer(user):
        return category in {IntegrityCategory.INVESTMENTS, IntegrityCategory.INVESTMENT_RISK, IntegrityCategory.PERFORMANCE} or category is None
    return False


def can_signoff_remediation_plan(user, plan):
    if is_integrity_founder_admin(user):
        return True
    policy = get_remediation_policy(plan.fund)
    category = _category_for_plan(plan)
    if plan.severity == IntegritySeverity.WARNING and is_integrity_treasurer(user) and policy.allow_treasurer_to_close_finance_warning:
        return category in FINANCE_INTEGRITY_CATEGORIES
    if plan.severity == IntegritySeverity.WARNING and is_integrity_secretary(user) and policy.allow_secretary_to_close_governance_warning:
        return category in SECRETARY_INTEGRITY_CATEGORIES
    return False


def can_verify_remediation_evidence(user, plan=None):
    return can_manage_remediation_plan(user, plan=plan)


def can_download_remediation_evidence(user, evidence=None):
    return can_view_remediation(user)


def _require_view(user):
    if not can_view_remediation(user):
        raise PermissionDenied("You do not have permission to view the Remediation Center.")


def _require_manage(actor, plan=None, issue=None):
    if not can_manage_remediation_plan(actor, plan=plan, issue=issue):
        raise PermissionDenied("You do not have permission to manage this remediation workflow.")


def _require_signoff(actor, plan):
    if not can_signoff_remediation_plan(actor, plan):
        raise PermissionDenied("You do not have permission to sign off this remediation plan.")


def get_remediation_policy(fund=None):
    from .pilot_read_only import read_default_or_create
    policy, _ = read_default_or_create(RemediationPolicySetting, fund=fund)
    return policy


@transaction.atomic
def update_remediation_policy(policy, actor, **data):
    if not can_edit_remediation_policy(actor):
        raise PermissionDenied("Only Founder Admin can edit remediation policy.")
    before = _object_state(policy)
    for field, value in data.items():
        if hasattr(policy, field):
            setattr(policy, field, value)
    policy.updated_by = _actor(actor)
    policy.save()
    _audit("remediation policy updated", policy, actor=actor, before_state=before)
    return policy


@transaction.atomic
def create_remediation_plan(actor, data, issues=None):
    issues = list(issues or [])
    sample_issue = issues[0] if issues else None
    if not can_manage_remediation_plan(actor, issue=sample_issue):
        raise PermissionDenied("You do not have permission to create remediation plans.")
    if not (data.get("title") or "").strip():
        raise ValidationError("A remediation plan title is required.")
    if issues and "severity" not in data:
        severity_rank = {
            IntegritySeverity.INFO: 0,
            IntegritySeverity.WARNING: 1,
            IntegritySeverity.HIGH: 2,
            IntegritySeverity.CRITICAL: 3,
        }
        data["severity"] = max((issue.severity for issue in issues), key=lambda value: severity_rank.get(value, 0))
    plan = RemediationPlan.objects.create(
        plan_reference=remediation_reference("FPF-REM-PLAN"),
        fund=data.get("fund") or getattr(sample_issue, "fund", None),
        title=data["title"],
        description=data.get("description", ""),
        severity=data.get("severity") or IntegritySeverity.WARNING,
        plan_type=data.get("plan_type") or (RemediationPlan.PlanType.SINGLE_ISSUE if len(issues) <= 1 else RemediationPlan.PlanType.GROUPED_ISSUES),
        owner_user=data.get("owner_user"),
        owner_role=data.get("owner_role") or getattr(sample_issue, "assigned_role", None),
        reviewer_user=data.get("reviewer_user"),
        reviewer_role=data.get("reviewer_role"),
        target_completion_date=data.get("target_completion_date"),
        linked_governance_decision=data.get("linked_governance_decision"),
        created_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    _decision(RemediationDecision.DecisionType.PLAN_CREATED, actor, plan=plan, new_status=plan.status, notes=plan.notes, governance_decision=plan.linked_governance_decision)
    _audit("remediation plan created", plan, actor=actor)
    for issue in issues:
        link_issue_to_remediation_plan(plan, issue, actor)
    if plan.owner_user:
        _safe_notification("remediation_plan_assigned", recipient_user=plan.owner_user, actor=actor, related_object=plan, context={"plan_reference": plan.plan_reference, "title": plan.title})
    return plan


@transaction.atomic
def submit_remediation_plan(plan, actor):
    _require_manage(actor, plan=plan)
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status not in {RemediationPlan.Status.DRAFT, RemediationPlan.Status.REJECTED}:
        raise ValidationError("Only draft or rejected remediation plans can be submitted.")
    previous = plan.status
    plan.status = RemediationPlan.Status.SUBMITTED
    plan.save(update_fields=["status", "updated_at"])
    _decision(RemediationDecision.DecisionType.PLAN_SUBMITTED, actor, plan=plan, previous_status=previous, new_status=plan.status)
    _audit("remediation plan submitted", plan, actor=actor, before_state={"status": previous})
    return plan


@transaction.atomic
def approve_remediation_plan(plan, actor, reason=None, governance_decision=None):
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.severity == IntegritySeverity.CRITICAL and not is_integrity_founder_admin(actor):
        raise PermissionDenied("Founder Admin approval is required for critical remediation plans.")
    _require_manage(actor, plan=plan)
    if plan.status not in {RemediationPlan.Status.SUBMITTED, RemediationPlan.Status.DRAFT, RemediationPlan.Status.REJECTED}:
        raise ValidationError("Only draft, submitted, or rejected plans can be approved.")
    previous = plan.status
    plan.status = RemediationPlan.Status.APPROVED
    plan.approved_by = _actor(actor)
    plan.approved_at = timezone.now()
    if governance_decision:
        plan.linked_governance_decision = governance_decision
    plan.save(update_fields=["status", "approved_by", "approved_at", "linked_governance_decision", "updated_at"])
    _decision(RemediationDecision.DecisionType.PLAN_APPROVED, actor, plan=plan, previous_status=previous, new_status=plan.status, reason=reason or "", governance_decision=governance_decision)
    _audit("remediation plan approved", plan, actor=actor, reason=reason, before_state={"status": previous})
    return plan


@transaction.atomic
def start_remediation_plan(plan, actor):
    _require_manage(actor, plan=plan)
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status not in {RemediationPlan.Status.APPROVED, RemediationPlan.Status.SUBMITTED}:
        raise ValidationError("Only submitted or approved plans can be started.")
    previous = plan.status
    plan.status = RemediationPlan.Status.IN_PROGRESS
    plan.save(update_fields=["status", "updated_at"])
    plan.plan_issues.filter(status=RemediationPlanIssue.Status.LINKED).update(status=RemediationPlanIssue.Status.IN_PROGRESS, updated_at=timezone.now())
    _decision(RemediationDecision.DecisionType.PLAN_STARTED, actor, plan=plan, previous_status=previous, new_status=plan.status)
    _audit("remediation plan started", plan, actor=actor, before_state={"status": previous})
    return plan


@transaction.atomic
def mark_remediation_plan_ready_for_review(plan, actor, notes=None):
    _require_manage(actor, plan=plan)
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status not in {RemediationPlan.Status.APPROVED, RemediationPlan.Status.IN_PROGRESS}:
        raise ValidationError("Only approved or in-progress plans can be marked ready for review.")
    previous = plan.status
    plan.status = RemediationPlan.Status.READY_FOR_REVIEW
    if notes:
        plan.notes = f"{plan.notes}\n{notes}".strip()
    plan.save(update_fields=["status", "notes", "updated_at"])
    plan.plan_issues.filter(status__in=[RemediationPlanIssue.Status.LINKED, RemediationPlanIssue.Status.IN_PROGRESS]).update(status=RemediationPlanIssue.Status.READY_FOR_REVIEW, updated_at=timezone.now())
    _decision(RemediationDecision.DecisionType.PLAN_READY_FOR_REVIEW, actor, plan=plan, previous_status=previous, new_status=plan.status, notes=notes or "")
    _audit("remediation plan ready for review", plan, actor=actor, before_state={"status": previous})
    if plan.severity == IntegritySeverity.CRITICAL:
        _safe_notification("critical_remediation_ready_for_review", actor=actor, related_object=plan, context={"plan_reference": plan.plan_reference, "title": plan.title})
    return plan


def _plan_has_verified_evidence(plan):
    return plan.evidence.filter(verification_status=RemediationEvidence.VerificationStatus.VERIFIED).exists()


def _plan_has_required_review(plan):
    policy = get_remediation_policy(plan.fund)
    if plan.severity == IntegritySeverity.HIGH and policy.require_reviewer_signoff_for_high_issue:
        return plan.reviews.filter(status=RemediationReview.Status.APPROVED).exists()
    if plan.severity == IntegritySeverity.CRITICAL and policy.require_auditor_review_for_critical_issue:
        return plan.reviews.filter(review_type=RemediationReview.ReviewType.AUDITOR_REVIEW, status=RemediationReview.Status.APPROVED).exists()
    return True


@transaction.atomic
def signoff_remediation_plan(plan, actor, reason=None, governance_decision=None, resolve_linked_issues=False):
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    _require_signoff(actor, plan)
    policy = get_remediation_policy(plan.fund)
    if plan.status != RemediationPlan.Status.READY_FOR_REVIEW:
        raise ValidationError("Only plans ready for review can be signed off.")
    if policy.require_evidence_for_resolution and not _plan_has_verified_evidence(plan):
        raise ValidationError("Verified evidence is required before plan sign-off.")
    if not _plan_has_required_review(plan):
        raise ValidationError("Required remediation review has not been approved.")
    if plan.severity == IntegritySeverity.CRITICAL:
        if policy.require_founder_admin_signoff_for_critical_issue and not is_integrity_founder_admin(actor):
            raise PermissionDenied("Founder Admin sign-off is required for critical remediation plans.")
        if policy.require_governance_decision_for_critical_signoff and governance_decision is None and plan.linked_governance_decision is None:
            raise ValidationError("Critical remediation sign-off requires a linked governance decision.")
    previous = plan.status
    plan.status = RemediationPlan.Status.SIGNED_OFF
    plan.signed_off_by = _actor(actor)
    plan.signed_off_at = timezone.now()
    plan.completed_at = plan.signed_off_at
    if governance_decision:
        plan.linked_governance_decision = governance_decision
    plan.save(update_fields=["status", "signed_off_by", "signed_off_at", "completed_at", "linked_governance_decision", "updated_at"])
    _decision(RemediationDecision.DecisionType.PLAN_SIGNED_OFF, actor, plan=plan, previous_status=previous, new_status=plan.status, reason=reason or "", governance_decision=governance_decision)
    _audit("remediation plan signed off", plan, actor=actor, reason=reason, before_state={"status": previous})
    if resolve_linked_issues:
        for link in plan.plan_issues.exclude(status=RemediationPlanIssue.Status.REMOVED).select_related("integrity_issue"):
            issue = link.integrity_issue
            if issue.status in ACTIVE_ISSUE_STATUSES:
                resolve_integrity_issue(issue, actor, reason or f"Resolved through remediation plan {plan.plan_reference}.")
            link.status = RemediationPlanIssue.Status.RESOLVED
            link.save(update_fields=["status", "updated_at"])
    _safe_notification("remediation_plan_signed_off", recipient_user=plan.owner_user, actor=actor, related_object=plan, context={"plan_reference": plan.plan_reference, "title": plan.title})
    return plan


@transaction.atomic
def reject_remediation_plan(plan, actor, reason):
    _require_manage(actor, plan=plan)
    if not (reason or "").strip():
        raise ValidationError("Rejecting a remediation plan requires a reason.")
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status in TERMINAL_PLAN_STATUSES:
        raise ValidationError("Signed-off, cancelled, or archived plans cannot be rejected.")
    previous = plan.status
    plan.status = RemediationPlan.Status.REJECTED
    plan.rejected_by = _actor(actor)
    plan.rejected_at = timezone.now()
    plan.rejection_reason = reason
    plan.save(update_fields=["status", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    _decision(RemediationDecision.DecisionType.PLAN_REJECTED, actor, plan=plan, previous_status=previous, new_status=plan.status, reason=reason)
    _audit("remediation plan rejected", plan, actor=actor, reason=reason, before_state={"status": previous})
    return plan


@transaction.atomic
def cancel_remediation_plan(plan, actor, reason):
    _require_manage(actor, plan=plan)
    if not (reason or "").strip():
        raise ValidationError("Cancelling a remediation plan requires a reason.")
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status in {RemediationPlan.Status.SIGNED_OFF, RemediationPlan.Status.CANCELLED, RemediationPlan.Status.ARCHIVED}:
        raise ValidationError("This remediation plan cannot be cancelled.")
    previous = plan.status
    plan.status = RemediationPlan.Status.CANCELLED
    plan.cancelled_by = _actor(actor)
    plan.cancelled_at = timezone.now()
    plan.cancellation_reason = reason
    plan.save(update_fields=["status", "cancelled_by", "cancelled_at", "cancellation_reason", "updated_at"])
    _decision(RemediationDecision.DecisionType.PLAN_CANCELLED, actor, plan=plan, previous_status=previous, new_status=plan.status, reason=reason)
    _audit("remediation plan cancelled", plan, actor=actor, reason=reason, before_state={"status": previous})
    return plan


@transaction.atomic
def link_issue_to_remediation_plan(plan, issue, actor, notes=None):
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    issue = IntegrityIssue.objects.select_for_update().get(pk=issue.pk)
    _require_manage(actor, plan=plan, issue=issue)
    existing = RemediationPlanIssue.objects.filter(remediation_plan=plan, integrity_issue=issue).first()
    if existing and existing.status != RemediationPlanIssue.Status.REMOVED:
        raise ValidationError("This issue is already linked to the remediation plan.")
    if existing:
        link = existing
        previous = link.status
        link.status = RemediationPlanIssue.Status.LINKED
        link.removed_at = None
        link.removed_by = None
        link.removal_reason = None
        link.notes = notes or link.notes
        link.linked_at = timezone.now()
        link.linked_by = _actor(actor)
        link.save()
    else:
        previous = None
        link = RemediationPlanIssue.objects.create(
            remediation_plan=plan,
            integrity_issue=issue,
            status=RemediationPlanIssue.Status.LINKED,
            linked_by=_actor(actor),
            notes=notes or "",
        )
    issue.remediation_plan_required = issue.severity in {IntegritySeverity.HIGH, IntegritySeverity.CRITICAL}
    if issue.remediation_plan_id is None:
        issue.remediation_plan = plan
    if issue.remediation_owner_id is None:
        issue.remediation_owner = plan.owner_user or issue.assigned_to
    issue.save(update_fields=["remediation_plan_required", "remediation_plan", "remediation_owner", "updated_at"])
    _decision(RemediationDecision.DecisionType.ISSUE_LINKED, actor, plan=plan, issue=issue, previous_status=previous, new_status=link.status, notes=notes or "")
    _audit("integrity issue linked to remediation plan", link, actor=actor, reason=notes)
    return link


@transaction.atomic
def remove_issue_from_remediation_plan(plan_issue, actor, reason):
    if not (reason or "").strip():
        raise ValidationError("Removing an issue from a remediation plan requires a reason.")
    link = RemediationPlanIssue.objects.select_for_update().select_related("remediation_plan", "integrity_issue").get(pk=plan_issue.pk)
    _require_manage(actor, plan=link.remediation_plan, issue=link.integrity_issue)
    previous = link.status
    link.status = RemediationPlanIssue.Status.REMOVED
    link.removed_at = timezone.now()
    link.removed_by = _actor(actor)
    link.removal_reason = reason
    link.save(update_fields=["status", "removed_at", "removed_by", "removal_reason", "updated_at"])
    if link.integrity_issue.remediation_plan_id == link.remediation_plan_id:
        link.integrity_issue.remediation_plan = None
        link.integrity_issue.save(update_fields=["remediation_plan", "updated_at"])
    _decision(RemediationDecision.DecisionType.ISSUE_REMOVED, actor, plan=link.remediation_plan, issue=link.integrity_issue, previous_status=previous, new_status=link.status, reason=reason)
    _audit("integrity issue removed from remediation plan", link, actor=actor, reason=reason)
    return link


@transaction.atomic
def create_remediation_task(plan, actor, data):
    _require_manage(actor, plan=plan)
    plan = RemediationPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status in TERMINAL_PLAN_STATUSES:
        raise ValidationError("Tasks cannot be created for terminal remediation plans.")
    if not (data.get("title") or "").strip():
        raise ValidationError("A task title is required.")
    issue = data.get("integrity_issue")
    task = RemediationTask.objects.create(
        task_reference=remediation_reference("FPF-REM-TASK"),
        remediation_plan=plan,
        integrity_issue=issue,
        title=data["title"],
        description=data.get("description", ""),
        task_type=data.get("task_type") or RemediationTask.TaskType.INVESTIGATION,
        status=data.get("status") or RemediationTask.Status.NOT_STARTED,
        priority=data.get("priority") or RemediationTask.Priority.NORMAL,
        assigned_to=data.get("assigned_to"),
        assigned_role=data.get("assigned_role"),
        due_date=data.get("due_date"),
        source_workflow_reference=data.get("source_workflow_reference"),
        source_workflow_url=data.get("source_workflow_url"),
        created_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    _decision(RemediationDecision.DecisionType.TASK_CREATED, actor, plan=plan, task=task, issue=issue, new_status=task.status, notes=task.notes)
    _audit("remediation task created", task, actor=actor)
    if task.assigned_to:
        _safe_notification("remediation_task_assigned", recipient_user=task.assigned_to, actor=actor, related_object=task, context={"task_reference": task.task_reference, "title": task.title})
    return task


@transaction.atomic
def assign_remediation_task(task, actor, assigned_to=None, assigned_role=None, reason=None):
    task = RemediationTask.objects.select_for_update().select_related("remediation_plan").get(pk=task.pk)
    _require_manage(actor, plan=task.remediation_plan, issue=task.integrity_issue)
    before = {"assigned_to": task.assigned_to_id, "assigned_role": task.assigned_role, "status": task.status}
    previous = task.status
    task.assigned_to = assigned_to
    task.assigned_role = assigned_role or task.assigned_role
    if task.status == RemediationTask.Status.NOT_STARTED:
        task.status = RemediationTask.Status.IN_PROGRESS
    task.save(update_fields=["assigned_to", "assigned_role", "status", "updated_at"])
    _decision(RemediationDecision.DecisionType.TASK_ASSIGNED, actor, plan=task.remediation_plan, task=task, issue=task.integrity_issue, previous_status=previous, new_status=task.status, reason=reason or "")
    _audit("remediation task assigned", task, actor=actor, before_state=before, reason=reason)
    if task.assigned_to:
        _safe_notification("remediation_task_assigned", recipient_user=task.assigned_to, actor=actor, related_object=task, context={"task_reference": task.task_reference, "title": task.title})
    return task


@transaction.atomic
def update_remediation_task_status(task, actor, status, reason=None):
    task = RemediationTask.objects.select_for_update().select_related("remediation_plan").get(pk=task.pk)
    _require_manage(actor, plan=task.remediation_plan, issue=task.integrity_issue)
    if status not in dict(RemediationTask.Status.choices):
        raise ValidationError("Unknown remediation task status.")
    if status == RemediationTask.Status.REJECTED and not (reason or "").strip():
        raise ValidationError("Rejecting a remediation task requires a reason.")
    previous = task.status
    task.status = status
    if status == RemediationTask.Status.COMPLETED:
        task.completed_by = _actor(actor)
        task.completed_at = timezone.now()
    if status == RemediationTask.Status.REJECTED:
        task.rejected_by = _actor(actor)
        task.rejected_at = timezone.now()
        task.rejection_reason = reason
    task.save(update_fields=["status", "completed_by", "completed_at", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    decision_type = {
        RemediationTask.Status.IN_PROGRESS: RemediationDecision.DecisionType.TASK_STARTED,
        RemediationTask.Status.BLOCKED: RemediationDecision.DecisionType.TASK_BLOCKED,
        RemediationTask.Status.COMPLETED: RemediationDecision.DecisionType.TASK_COMPLETED,
        RemediationTask.Status.REJECTED: RemediationDecision.DecisionType.TASK_REJECTED,
    }.get(status, RemediationDecision.DecisionType.NOTE_ADDED)
    _decision(decision_type, actor, plan=task.remediation_plan, task=task, issue=task.integrity_issue, previous_status=previous, new_status=task.status, reason=reason or "")
    _audit("remediation task status updated", task, actor=actor, before_state={"status": previous}, reason=reason)
    return task


@transaction.atomic
def complete_remediation_task(task, actor, notes=None):
    task = RemediationTask.objects.select_for_update().select_related("remediation_plan").get(pk=task.pk)
    _require_manage(actor, plan=task.remediation_plan, issue=task.integrity_issue)
    policy = get_remediation_policy(task.remediation_plan.fund)
    if policy.require_evidence_for_resolution and not task.evidence.exists() and not task.remediation_plan.evidence.exists():
        raise ValidationError("Evidence is required before completing this remediation task.")
    if not (notes or "").strip() and not task.evidence.exists():
        raise ValidationError("Completing a remediation task requires notes or evidence.")
    previous = task.status
    task.status = RemediationTask.Status.COMPLETED
    task.completed_by = _actor(actor)
    task.completed_at = timezone.now()
    if notes:
        task.notes = f"{task.notes}\n{notes}".strip()
    task.save(update_fields=["status", "completed_by", "completed_at", "notes", "updated_at"])
    _decision(RemediationDecision.DecisionType.TASK_COMPLETED, actor, plan=task.remediation_plan, task=task, issue=task.integrity_issue, previous_status=previous, new_status=task.status, notes=notes or "")
    _audit("remediation task completed", task, actor=actor, before_state={"status": previous})
    return task


@transaction.atomic
def reject_remediation_task(task, actor, reason):
    if not (reason or "").strip():
        raise ValidationError("Rejecting a remediation task requires a reason.")
    return update_remediation_task_status(task, actor, RemediationTask.Status.REJECTED, reason=reason)


def _hash_file(file_obj):
    if file_obj is None:
        return None
    digest = hashlib.sha256()
    for chunk in file_obj.chunks() if hasattr(file_obj, "chunks") else [file_obj.read()]:
        digest.update(chunk)
    try:
        file_obj.seek(0)
    except Exception:
        pass
    return digest.hexdigest()


@transaction.atomic
def upload_remediation_evidence(plan, actor, file=None, data=None, task=None, issue=None):
    data = data or {}
    _require_manage(actor, plan=plan, issue=issue)
    if task and task.remediation_plan_id != plan.pk:
        raise ValidationError("Evidence task must belong to the selected remediation plan.")
    if issue is None and task is not None:
        issue = task.integrity_issue
    if not (data.get("title") or "").strip():
        raise ValidationError("Evidence title is required.")
    evidence = RemediationEvidence.objects.create(
        evidence_reference=remediation_reference("FPF-REM-EVID"),
        remediation_plan=plan,
        remediation_task=task,
        integrity_issue=issue,
        evidence_type=data.get("evidence_type") or RemediationEvidence.EvidenceType.OTHER,
        file=file,
        file_hash=_hash_file(file),
        source_reference=data.get("source_reference"),
        source_url=data.get("source_url"),
        title=data["title"],
        description=data.get("description", ""),
        uploaded_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    _decision(RemediationDecision.DecisionType.EVIDENCE_UPLOADED, actor, plan=plan, task=task, evidence=evidence, issue=issue, new_status=evidence.verification_status, notes=evidence.notes)
    _audit("remediation evidence uploaded", evidence, actor=actor)
    return evidence


@transaction.atomic
def verify_remediation_evidence(evidence, actor, reason=None):
    evidence = RemediationEvidence.objects.select_for_update().select_related("remediation_plan").get(pk=evidence.pk)
    if not can_verify_remediation_evidence(actor, plan=evidence.remediation_plan):
        raise PermissionDenied("You do not have permission to verify remediation evidence.")
    previous = evidence.verification_status
    evidence.verification_status = RemediationEvidence.VerificationStatus.VERIFIED
    evidence.verified_by = _actor(actor)
    evidence.verified_at = timezone.now()
    evidence.save(update_fields=["verification_status", "verified_by", "verified_at", "updated_at"])
    _decision(RemediationDecision.DecisionType.EVIDENCE_VERIFIED, actor, plan=evidence.remediation_plan, task=evidence.remediation_task, evidence=evidence, issue=evidence.integrity_issue, previous_status=previous, new_status=evidence.verification_status, reason=reason or "")
    _audit("remediation evidence verified", evidence, actor=actor, reason=reason, before_state={"verification_status": previous})
    return evidence


@transaction.atomic
def reject_remediation_evidence(evidence, actor, reason):
    if not (reason or "").strip():
        raise ValidationError("Rejecting remediation evidence requires a reason.")
    evidence = RemediationEvidence.objects.select_for_update().select_related("remediation_plan", "uploaded_by").get(pk=evidence.pk)
    if not can_verify_remediation_evidence(actor, plan=evidence.remediation_plan):
        raise PermissionDenied("You do not have permission to reject remediation evidence.")
    previous = evidence.verification_status
    evidence.verification_status = RemediationEvidence.VerificationStatus.REJECTED
    evidence.rejected_by = _actor(actor)
    evidence.rejected_at = timezone.now()
    evidence.rejection_reason = reason
    evidence.save(update_fields=["verification_status", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    _decision(RemediationDecision.DecisionType.EVIDENCE_REJECTED, actor, plan=evidence.remediation_plan, task=evidence.remediation_task, evidence=evidence, issue=evidence.integrity_issue, previous_status=previous, new_status=evidence.verification_status, reason=reason)
    _audit("remediation evidence rejected", evidence, actor=actor, reason=reason, before_state={"verification_status": previous})
    _safe_notification("remediation_evidence_rejected", recipient_user=evidence.uploaded_by, actor=actor, related_object=evidence, context={"evidence_reference": evidence.evidence_reference, "reason": reason})
    return evidence


@transaction.atomic
def create_remediation_review(plan, actor, reviewer, review_type):
    _require_manage(actor, plan=plan)
    if not reviewer:
        raise ValidationError("A reviewer is required.")
    review = RemediationReview.objects.create(
        review_reference=remediation_reference("FPF-REM-REV"),
        remediation_plan=plan,
        reviewer=reviewer,
        review_type=review_type,
    )
    _decision(RemediationDecision.DecisionType.REVIEW_REQUESTED, actor, plan=plan, review=review, new_status=review.status)
    _audit("remediation review requested", review, actor=actor)
    return review


@transaction.atomic
def approve_remediation_review(review, actor, notes=None, governance_decision=None):
    review = RemediationReview.objects.select_for_update().select_related("remediation_plan").get(pk=review.pk)
    if is_integrity_auditor(actor):
        raise PermissionDenied("Auditors have read-only remediation access.")
    if review.reviewer_id != getattr(actor, "id", None) and not can_manage_remediation_plan(actor, plan=review.remediation_plan):
        raise PermissionDenied("You do not have permission to approve this remediation review.")
    previous = review.status
    review.status = RemediationReview.Status.APPROVED
    review.review_notes = notes or review.review_notes
    review.reviewed_at = timezone.now()
    if governance_decision:
        review.linked_governance_decision = governance_decision
    review.save(update_fields=["status", "review_notes", "reviewed_at", "linked_governance_decision", "updated_at"])
    _decision(RemediationDecision.DecisionType.REVIEW_APPROVED, actor, plan=review.remediation_plan, review=review, issue=review.integrity_issue, previous_status=previous, new_status=review.status, notes=notes or "", governance_decision=governance_decision)
    _audit("remediation review approved", review, actor=actor)
    return review


@transaction.atomic
def reject_remediation_review(review, actor, reason):
    if not (reason or "").strip():
        raise ValidationError("Rejecting a remediation review requires notes.")
    review = RemediationReview.objects.select_for_update().select_related("remediation_plan").get(pk=review.pk)
    if is_integrity_auditor(actor):
        raise PermissionDenied("Auditors have read-only remediation access.")
    if review.reviewer_id != getattr(actor, "id", None) and not can_manage_remediation_plan(actor, plan=review.remediation_plan):
        raise PermissionDenied("You do not have permission to reject this remediation review.")
    previous = review.status
    review.status = RemediationReview.Status.REJECTED
    review.review_notes = reason
    review.reviewed_at = timezone.now()
    review.save(update_fields=["status", "review_notes", "reviewed_at", "updated_at"])
    _decision(RemediationDecision.DecisionType.REVIEW_REJECTED, actor, plan=review.remediation_plan, review=review, issue=review.integrity_issue, previous_status=previous, new_status=review.status, reason=reason)
    _audit("remediation review rejected", review, actor=actor, reason=reason)
    return review


@transaction.atomic
def create_remediation_exception(issue, actor, exception_type, reason, expires_at=None, governance_decision=None):
    if not (reason or "").strip():
        raise ValidationError("Creating a remediation exception requires a reason.")
    issue = IntegrityIssue.objects.select_for_update().get(pk=issue.pk)
    policy = get_remediation_policy(issue.fund)
    if issue.severity == IntegritySeverity.CRITICAL:
        if not is_integrity_founder_admin(actor):
            raise PermissionDenied("Founder Admin is required for critical remediation exceptions.")
        if policy.require_governance_decision_for_critical_signoff and governance_decision is None:
            raise ValidationError("Critical remediation exceptions require a linked governance decision.")
    else:
        _require_manage(actor, issue=issue)
    if expires_at is None and exception_type in {RemediationException.ExceptionType.ACCEPTED_RISK, RemediationException.ExceptionType.DEFERRED_RESOLUTION, RemediationException.ExceptionType.TEMPORARY_WAIVER}:
        days = policy.accepted_risk_expiry_days if exception_type != RemediationException.ExceptionType.DEFERRED_RESOLUTION else policy.deferred_issue_max_days
        expires_at = timezone.now() + timedelta(days=days)
    exception = RemediationException.objects.create(
        exception_reference=remediation_reference("FPF-REM-EXC"),
        integrity_issue=issue,
        remediation_plan=issue.remediation_plan,
        exception_type=exception_type,
        reason=reason,
        expires_at=expires_at,
        accepted_by=_actor(actor),
        linked_governance_decision=governance_decision,
    )
    if exception_type == RemediationException.ExceptionType.ACCEPTED_RISK:
        accept_integrity_issue_risk(issue, actor, reason, governance_decision=governance_decision)
    elif exception_type == RemediationException.ExceptionType.DEFERRED_RESOLUTION:
        deferred_until = expires_at.date() if hasattr(expires_at, "date") else expires_at
        defer_integrity_issue(issue, actor, deferred_until, reason)
    _decision(RemediationDecision.DecisionType.EXCEPTION_CREATED, actor, exception=exception, issue=issue, new_status=exception.status, reason=reason, governance_decision=governance_decision)
    _audit("remediation exception created", exception, actor=actor, reason=reason)
    return exception


@transaction.atomic
def expire_remediation_exceptions(as_of_date=None, actor=None):
    as_of = as_of_date or timezone.now()
    if isinstance(as_of, date) and not isinstance(as_of, datetime):
        as_of = timezone.make_aware(datetime.combine(as_of, datetime.max.time()))
    expired = []
    for exception in RemediationException.objects.select_for_update().filter(status=RemediationException.Status.ACTIVE, expires_at__isnull=False, expires_at__lte=as_of):
        previous = exception.status
        exception.status = RemediationException.Status.EXPIRED
        exception.save(update_fields=["status", "updated_at"])
        _decision(RemediationDecision.DecisionType.EXCEPTION_EXPIRED, actor, exception=exception, issue=exception.integrity_issue, previous_status=previous, new_status=exception.status, reason="Exception expired by policy.")
        _audit("remediation exception expired", exception, actor=actor, reason="Exception expired by policy.")
        policy = get_remediation_policy(exception.integrity_issue.fund)
        if policy.notify_on_expired_exception:
            _safe_notification("remediation_exception_expired", actor=actor, related_object=exception, context={"exception_reference": exception.exception_reference})
        expired.append(exception)
    return expired


@transaction.atomic
def revoke_remediation_exception(exception, actor, reason):
    if not is_integrity_founder_admin(actor):
        raise PermissionDenied("Only Founder Admin can revoke remediation exceptions.")
    if not (reason or "").strip():
        raise ValidationError("Revoking a remediation exception requires a reason.")
    exception = RemediationException.objects.select_for_update().select_related("integrity_issue").get(pk=exception.pk)
    previous = exception.status
    exception.status = RemediationException.Status.REVOKED
    exception.revoked_by = _actor(actor)
    exception.revoked_at = timezone.now()
    exception.revocation_reason = reason
    exception.save(update_fields=["status", "revoked_by", "revoked_at", "revocation_reason", "updated_at"])
    _decision(RemediationDecision.DecisionType.EXCEPTION_REVOKED, actor, exception=exception, issue=exception.integrity_issue, previous_status=previous, new_status=exception.status, reason=reason)
    _audit("remediation exception revoked", exception, actor=actor, reason=reason)
    return exception


def _sla_days(policy, severity):
    if severity == IntegritySeverity.CRITICAL:
        return policy.critical_issue_sla_days
    if severity == IntegritySeverity.HIGH:
        return policy.high_issue_sla_days
    if severity == IntegritySeverity.WARNING:
        return policy.warning_issue_sla_days
    return policy.warning_issue_sla_days


@transaction.atomic
def refresh_remediation_sla_status(fund=None, actor=None):
    now = timezone.now()
    summary = {"updated": 0, "overdue": 0, "due_soon": 0, "expired_exceptions": 0, "deferred_overdue": 0, "overdue_tasks": 0}
    issue_filter = Q(status__in=ACTIVE_ISSUE_STATUSES, severity__in=[IntegritySeverity.WARNING, IntegritySeverity.HIGH, IntegritySeverity.CRITICAL])
    if fund is not None:
        issue_filter &= Q(fund=fund) | Q(fund__isnull=True)
    for issue in IntegrityIssue.objects.select_for_update().filter(issue_filter):
        policy = get_remediation_policy(issue.fund or fund)
        due_at = issue.detected_at + timedelta(days=_sla_days(policy, issue.severity))
        status = RemediationSlaStatus.WITHIN_SLA
        if issue.status == IntegrityIssue.Status.DEFERRED and issue.deferred_until and issue.deferred_until < now.date():
            status = RemediationSlaStatus.DEFERRED_OVERDUE
        elif RemediationException.objects.filter(integrity_issue=issue, status=RemediationException.Status.EXPIRED).exists():
            status = RemediationSlaStatus.EXPIRED_EXCEPTION
        elif due_at < now:
            status = RemediationSlaStatus.OVERDUE
        elif due_at - now <= timedelta(days=1):
            status = RemediationSlaStatus.DUE_SOON
        required = issue.severity in {IntegritySeverity.HIGH, IntegritySeverity.CRITICAL}
        changed = (
            issue.remediation_sla_due_at != due_at
            or issue.remediation_sla_status != status
            or issue.remediation_plan_required != required
        )
        if changed:
            before = {
                "remediation_sla_due_at": issue.remediation_sla_due_at,
                "remediation_sla_status": issue.remediation_sla_status,
                "remediation_plan_required": issue.remediation_plan_required,
            }
            issue.remediation_sla_due_at = due_at
            issue.remediation_sla_status = status
            issue.remediation_plan_required = required
            issue.save(update_fields=["remediation_sla_due_at", "remediation_sla_status", "remediation_plan_required", "updated_at"])
            _audit("remediation SLA refreshed", issue, actor=actor, before_state=before)
            summary["updated"] += 1
        if status == RemediationSlaStatus.OVERDUE:
            summary["overdue"] += 1
            if policy.notify_on_overdue_remediation:
                _safe_notification("remediation_task_overdue", recipient_user=issue.remediation_owner or issue.assigned_to, actor=actor, related_object=issue, context={"issue_reference": issue.issue_reference, "title": issue.title})
        elif status == RemediationSlaStatus.DUE_SOON:
            summary["due_soon"] += 1
        elif status == RemediationSlaStatus.EXPIRED_EXCEPTION:
            summary["expired_exceptions"] += 1
        elif status == RemediationSlaStatus.DEFERRED_OVERDUE:
            summary["deferred_overdue"] += 1
    task_filter = Q(status__in=ACTIVE_TASK_STATUSES, due_date__lt=timezone.localdate())
    if fund is not None:
        task_filter &= Q(remediation_plan__fund=fund) | Q(remediation_plan__fund__isnull=True)
    summary["overdue_tasks"] = RemediationTask.objects.filter(task_filter).count()
    return summary


@transaction.atomic
def create_operational_signoff_checklist(actor, data):
    if not is_integrity_founder_admin(actor):
        raise PermissionDenied("Only Founder Admin can create operational sign-off checklists.")
    checklist = OperationalSignoffChecklist.objects.create(
        checklist_reference=remediation_reference("FPF-OPS-SIGN"),
        fund=data.get("fund"),
        title=data.get("title") or "Pre-Live Readiness Sign-Off",
        checklist_type=data.get("checklist_type") or OperationalSignoffChecklist.ChecklistType.PRE_LIVE_PILOT,
        created_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    _decision(RemediationDecision.DecisionType.CHECKLIST_CREATED, actor, checklist=checklist, new_status=checklist.status, notes=checklist.notes)
    _audit("operational signoff checklist created", checklist, actor=actor)
    return refresh_operational_signoff_checklist(checklist, actor=actor)


def _latest_verified_backup(backup_type):
    return BackupRecord.objects.filter(backup_type=backup_type, status__in=[BackupRecord.Status.VERIFIED, BackupRecord.Status.RESTORED_TESTED]).order_by("-verified_at", "-completed_at", "-created_at").first()


def _signoff_item_payloads(checklist, policy):
    fund_filter = Q(fund=checklist.fund) | Q(fund__isnull=True) if checklist.fund else Q()
    latest_run = IntegrityRun.objects.filter(fund_filter, run_type=IntegrityRun.RunType.FULL).order_by("-completed_at", "-started_at").first()
    latest_run_recent = bool(
        latest_run
        and latest_run.completed_at
        and latest_run.completed_at >= timezone.now() - timedelta(hours=policy.require_latest_full_integrity_run_hours)
    )
    open_critical = IntegrityIssue.objects.filter(fund_filter, status__in=ACTIVE_ISSUE_STATUSES, severity=IntegritySeverity.CRITICAL).count()
    open_high = IntegrityIssue.objects.filter(fund_filter, status__in=ACTIVE_ISSUE_STATUSES, severity=IntegritySeverity.HIGH).count()
    expired_exceptions = RemediationException.objects.filter(status=RemediationException.Status.EXPIRED).filter(
        Q(integrity_issue__fund=checklist.fund) | Q(integrity_issue__fund__isnull=True)
    ).count()
    deferred_overdue = IntegrityIssue.objects.filter(fund_filter, status=IntegrityIssue.Status.DEFERRED, deferred_until__lt=timezone.localdate()).count()
    overdue_tasks = RemediationTask.objects.filter(
        Q(remediation_plan__fund=checklist.fund) | Q(remediation_plan__fund__isnull=True),
        status__in=ACTIVE_TASK_STATUSES,
        due_date__lt=timezone.localdate(),
    ).count()
    db_backup = _latest_verified_backup(BackupRecord.BackupType.DATABASE) or _latest_verified_backup(BackupRecord.BackupType.FULL)
    media_backup = _latest_verified_backup(BackupRecord.BackupType.MEDIA) or _latest_verified_backup(BackupRecord.BackupType.FULL)
    privileged_roles = Role.objects.filter(is_privileged=True).values_list("name", flat=True)
    privileged_users = get_user_model().objects.filter(is_active=True, profile__role__name__in=privileged_roles)
    security_policy = SecurityPolicySetting.objects.first()
    if security_policy and security_policy.require_2fa_for_privileged_roles:
        missing_2fa = privileged_users.exclude(two_factor__is_enabled=True).count()
    else:
        missing_2fa = 0
    pending_ack = DocumentAcknowledgement.objects.filter(status__in=[DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE]).count()
    latest_closed = MonthlyValuation.objects.filter(close_status=MonthlyValuation.CloseStatus.CLOSED).order_by("-year", "-month").first()
    month_close_ok = bool(not latest_closed or getattr(latest_closed, "checklist", None) and latest_closed.checklist.is_clean)
    failed_exports = ExportPack.objects.filter(status=ExportPack.Status.FAILED).count()
    failed_notifications = NotificationMessage.objects.filter(status=NotificationMessage.Status.FAILED, created_at__gte=timezone.now() - timedelta(days=7)).count()
    phase1_blockers = Phase1ReadinessCheck.objects.filter(status__in=[Phase1ReadinessCheck.Status.FAILED, Phase1ReadinessCheck.Status.BLOCKED]).count()
    return [
        ("integrity-run", OperationalSignoffItem.Category.INTEGRITY, "Recent full integrity run", "Latest full integrity run must be recent.", latest_run_recent, IntegritySeverity.CRITICAL, "No recent full integrity run found."),
        ("open-critical", OperationalSignoffItem.Category.INTEGRITY, "Open critical integrity issues", f"{open_critical} open critical issue(s).", open_critical == 0, IntegritySeverity.CRITICAL, "Open critical integrity issues remain."),
        ("open-high", OperationalSignoffItem.Category.INTEGRITY, "Open high integrity issues", f"{open_high} open high issue(s).", open_high == 0 or not policy.block_pre_live_signoff_on_open_high, IntegritySeverity.HIGH, "Open high integrity issues remain."),
        ("expired-exceptions", OperationalSignoffItem.Category.INTEGRITY, "Expired accepted risks/exceptions", f"{expired_exceptions} expired exception(s).", expired_exceptions == 0, IntegritySeverity.CRITICAL, "Expired remediation exceptions remain."),
        ("deferred-overdue", OperationalSignoffItem.Category.OPERATIONS, "Overdue deferred issues", f"{deferred_overdue} overdue deferred issue(s).", deferred_overdue == 0, IntegritySeverity.HIGH, "Overdue deferred integrity issues remain."),
        ("overdue-tasks", OperationalSignoffItem.Category.OPERATIONS, "Overdue remediation tasks", f"{overdue_tasks} overdue task(s).", overdue_tasks == 0, IntegritySeverity.HIGH, "Overdue remediation tasks remain."),
        ("database-backup", OperationalSignoffItem.Category.BACKUPS, "Verified database backup", "Latest database/full backup must be verified.", bool(db_backup) or not policy.require_verified_backup_before_signoff, IntegritySeverity.HIGH, "No verified database/full backup found."),
        ("media-backup", OperationalSignoffItem.Category.BACKUPS, "Verified media backup", "Latest media/full backup should be verified where applicable.", bool(media_backup) or not policy.require_verified_backup_before_signoff, IntegritySeverity.WARNING, "No verified media/full backup found."),
        ("privileged-2fa", OperationalSignoffItem.Category.SECURITY, "Privileged users have 2FA", f"{missing_2fa} privileged user(s) missing enabled 2FA.", missing_2fa == 0, IntegritySeverity.CRITICAL, "Privileged users missing enabled 2FA."),
        ("governance-acks", OperationalSignoffItem.Category.GOVERNANCE, "Governance acknowledgements", f"{pending_ack} pending or overdue acknowledgement(s).", pending_ack == 0, IntegritySeverity.WARNING, "Pending governance acknowledgements remain."),
        ("month-close", OperationalSignoffItem.Category.MONTHLY_CLOSE, "Latest closed month checklist", "Latest closed month should have a complete checklist where applicable.", month_close_ok, IntegritySeverity.WARNING, "Latest closed month checklist is incomplete."),
        ("export-failures", OperationalSignoffItem.Category.REPORTING_EXPORTS, "Reporting export failures", f"{failed_exports} failed export pack(s).", failed_exports == 0, IntegritySeverity.WARNING, "Failed export packs remain."),
        ("notification-failures", OperationalSignoffItem.Category.NOTIFICATIONS, "Notification failures", f"{failed_notifications} failed notification(s) in the last 7 days.", failed_notifications < 5, IntegritySeverity.WARNING, "Notification failures exceed the readiness threshold."),
        ("phase1-readiness", OperationalSignoffItem.Category.OPERATIONS, "Phase 1 readiness blockers", f"{phase1_blockers} failed or blocked Phase 1 check(s).", phase1_blockers == 0, IntegritySeverity.HIGH, "Phase 1 readiness blockers remain."),
    ], latest_run, db_backup or media_backup


@transaction.atomic
def create_or_update_signoff_items(checklist, actor=None):
    policy = get_remediation_policy(checklist.fund)
    payloads, latest_run, latest_backup = _signoff_item_payloads(checklist, policy)
    items = []
    for code, category, title, description, passed, severity, failure_notes in payloads:
        status = OperationalSignoffItem.Status.PASSED if passed else OperationalSignoffItem.Status.FAILED
        item, _ = OperationalSignoffItem.objects.update_or_create(
            checklist=checklist,
            item_reference=f"{checklist.checklist_reference}-{code}",
            defaults={
                "category": category,
                "title": title,
                "description": description,
                "status": status,
                "severity": severity,
                "checked_by": _actor(actor),
                "checked_at": timezone.now(),
                "notes": "" if passed else failure_notes,
            },
        )
        _decision(RemediationDecision.DecisionType.ITEM_CHECKED, actor, checklist=checklist, item=item, previous_status=None, new_status=item.status, notes=item.notes)
        items.append(item)
    return items, latest_run, latest_backup


@transaction.atomic
def refresh_operational_signoff_checklist(checklist, actor=None):
    checklist = OperationalSignoffChecklist.objects.select_for_update().get(pk=checklist.pk)
    if checklist.status == OperationalSignoffChecklist.Status.SIGNED_OFF:
        return checklist
    refresh_remediation_sla_status(checklist.fund, actor=actor)
    items, latest_run, latest_backup = create_or_update_signoff_items(checklist, actor=actor)
    policy = get_remediation_policy(checklist.fund)
    fund_filter = Q(fund=checklist.fund) | Q(fund__isnull=True) if checklist.fund else Q()
    open_critical = IntegrityIssue.objects.filter(fund_filter, status__in=ACTIVE_ISSUE_STATUSES, severity=IntegritySeverity.CRITICAL).count()
    open_high = IntegrityIssue.objects.filter(fund_filter, status__in=ACTIVE_ISSUE_STATUSES, severity=IntegritySeverity.HIGH).count()
    overdue = RemediationTask.objects.filter(Q(remediation_plan__fund=checklist.fund) | Q(remediation_plan__fund__isnull=True), status__in=ACTIVE_TASK_STATUSES, due_date__lt=timezone.localdate()).count()
    expired = RemediationException.objects.filter(status=RemediationException.Status.EXPIRED).filter(Q(integrity_issue__fund=checklist.fund) | Q(integrity_issue__fund__isnull=True)).count()
    blocker_items = [
        item
        for item in items
        if item.status == OperationalSignoffItem.Status.FAILED and item.severity in {IntegritySeverity.HIGH, IntegritySeverity.CRITICAL}
    ]
    previous = checklist.status
    checklist.latest_integrity_run = latest_run
    checklist.latest_backup_record = latest_backup
    checklist.open_critical_issue_count = open_critical
    checklist.open_high_issue_count = open_high
    checklist.overdue_remediation_count = overdue
    checklist.expired_exception_count = expired
    checklist.unresolved_blocker_count = len(blocker_items)
    checklist.data_quality_summary = (
        f"Critical: {open_critical}; High: {open_high}; Overdue remediation: {overdue}; "
        f"Expired exceptions: {expired}; Blocker items: {len(blocker_items)}."
    )
    checklist.status = OperationalSignoffChecklist.Status.BLOCKED if blocker_items else OperationalSignoffChecklist.Status.READY_FOR_REVIEW
    checklist.save()
    _decision(RemediationDecision.DecisionType.CHECKLIST_REFRESHED, actor, checklist=checklist, previous_status=previous, new_status=checklist.status, notes=checklist.data_quality_summary)
    _audit("operational signoff checklist refreshed", checklist, actor=actor, before_state={"status": previous})
    if checklist.status == OperationalSignoffChecklist.Status.BLOCKED:
        _safe_notification("pre_live_readiness_gate_failed", actor=actor, related_object=checklist, context={"checklist_reference": checklist.checklist_reference, "summary": checklist.data_quality_summary})
    return checklist


@transaction.atomic
def signoff_operational_checklist(checklist, actor, reason=None, governance_decision=None):
    if not is_integrity_founder_admin(actor):
        raise PermissionDenied("Only Founder Admin can sign off operational checklists.")
    checklist = refresh_operational_signoff_checklist(checklist, actor=actor)
    policy = get_remediation_policy(checklist.fund)
    blockers = checklist.unresolved_blocker_count
    if blockers and (
        policy.block_pre_live_signoff_on_open_critical
        or policy.block_pre_live_signoff_on_open_high
        or policy.block_pre_live_signoff_on_expired_accepted_risk
        or policy.block_pre_live_signoff_on_overdue_deferred_issue
    ):
        raise ValidationError("Operational sign-off is blocked by unresolved readiness items.")
    previous = checklist.status
    checklist.status = OperationalSignoffChecklist.Status.SIGNED_OFF
    checklist.signed_off_by = _actor(actor)
    checklist.signed_off_at = timezone.now()
    checklist.notes = f"{checklist.notes}\n{reason or ''}".strip()
    checklist.save(update_fields=["status", "signed_off_by", "signed_off_at", "notes", "updated_at"])
    _decision(RemediationDecision.DecisionType.CHECKLIST_SIGNED_OFF, actor, checklist=checklist, previous_status=previous, new_status=checklist.status, reason=reason or "", governance_decision=governance_decision)
    _audit("operational signoff checklist signed off", checklist, actor=actor, reason=reason)
    _safe_notification("operational_signoff_completed", actor=actor, related_object=checklist, context={"checklist_reference": checklist.checklist_reference})
    return checklist


@transaction.atomic
def reject_operational_checklist(checklist, actor, reason):
    if not is_integrity_founder_admin(actor):
        raise PermissionDenied("Only Founder Admin can reject operational checklists.")
    if not (reason or "").strip():
        raise ValidationError("Rejecting an operational checklist requires a reason.")
    checklist = OperationalSignoffChecklist.objects.select_for_update().get(pk=checklist.pk)
    previous = checklist.status
    checklist.status = OperationalSignoffChecklist.Status.REJECTED
    checklist.rejected_by = _actor(actor)
    checklist.rejected_at = timezone.now()
    checklist.rejection_reason = reason
    checklist.save(update_fields=["status", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    _decision(RemediationDecision.DecisionType.CHECKLIST_REJECTED, actor, checklist=checklist, previous_status=previous, new_status=checklist.status, reason=reason)
    _audit("operational signoff checklist rejected", checklist, actor=actor, reason=reason)
    return checklist


def run_pre_live_readiness_gate(fund=None, actor=None):
    checklist = (
        OperationalSignoffChecklist.objects.filter(
            fund=fund,
            checklist_type=OperationalSignoffChecklist.ChecklistType.PRE_LIVE_PILOT,
        )
        .exclude(status__in=[OperationalSignoffChecklist.Status.SIGNED_OFF, OperationalSignoffChecklist.Status.ARCHIVED])
        .order_by("-created_at")
        .first()
    )
    if checklist is None:
        if actor is not None and not is_integrity_founder_admin(actor):
            raise PermissionDenied("Only Founder Admin can create the pre-live readiness gate.")
        checklist = OperationalSignoffChecklist.objects.create(
            checklist_reference=remediation_reference("FPF-OPS-SIGN"),
            fund=fund,
            title="Pre-Live Readiness Gate",
            checklist_type=OperationalSignoffChecklist.ChecklistType.PRE_LIVE_PILOT,
            created_by=_actor(actor),
        )
        _decision(RemediationDecision.DecisionType.CHECKLIST_CREATED, actor, checklist=checklist, new_status=checklist.status)
        _audit("pre-live readiness gate created", checklist, actor=actor)
    return refresh_operational_signoff_checklist(checklist, actor=actor)


def get_remediation_dashboard_summary(fund=None):
    fund_filter = Q(fund=fund) | Q(fund__isnull=True) if fund else Q()
    plans = RemediationPlan.objects.filter(fund_filter)
    tasks = RemediationTask.objects.filter(Q(remediation_plan__fund=fund) | Q(remediation_plan__fund__isnull=True)) if fund else RemediationTask.objects.all()
    exceptions = RemediationException.objects.filter(Q(integrity_issue__fund=fund) | Q(integrity_issue__fund__isnull=True)) if fund else RemediationException.objects.all()
    checklists = OperationalSignoffChecklist.objects.filter(fund_filter)
    latest_gate = checklists.filter(checklist_type=OperationalSignoffChecklist.ChecklistType.PRE_LIVE_PILOT).order_by("-created_at").first()
    return {
        "open_plans": plans.exclude(status__in=TERMINAL_PLAN_STATUSES).count(),
        "critical_awaiting_approval": plans.filter(severity=IntegritySeverity.CRITICAL, status__in=[RemediationPlan.Status.DRAFT, RemediationPlan.Status.SUBMITTED]).count(),
        "ready_for_review": plans.filter(status=RemediationPlan.Status.READY_FOR_REVIEW).count(),
        "overdue_tasks": tasks.filter(status__in=ACTIVE_TASK_STATUSES, due_date__lt=timezone.localdate()).count(),
        "expired_exceptions": exceptions.filter(status=RemediationException.Status.EXPIRED).count(),
        "active_exceptions": exceptions.filter(status=RemediationException.Status.ACTIVE).count(),
        "blocked_signoffs": checklists.filter(status=OperationalSignoffChecklist.Status.BLOCKED).count(),
        "latest_gate": latest_gate,
        "plans_by_status": plans.values("status").annotate(count=Count("id")).order_by("status"),
    }


def export_remediation_report(fund=None, filters=None, actor=None):
    if actor is not None and not can_view_remediation(actor):
        raise PermissionDenied("You do not have permission to export remediation reports.")
    filters = filters or {}
    report_type = filters.get("report_type") or filters.get("report") or "plans"
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="remediation-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "tasks":
        writer.writerow(["Reference", "Plan", "Issue", "Type", "Status", "Priority", "Assigned", "Due", "Completed"])
        rows = RemediationTask.objects.select_related("remediation_plan", "integrity_issue", "assigned_to")
        if fund:
            rows = rows.filter(Q(remediation_plan__fund=fund) | Q(remediation_plan__fund__isnull=True))
        for row in rows[:2000]:
            writer.writerow([row.task_reference, row.remediation_plan.plan_reference, getattr(row.integrity_issue, "issue_reference", ""), row.task_type, row.status, row.priority, row.assigned_to.email if row.assigned_to else row.assigned_role, row.due_date or "", row.completed_at or ""])
    elif report_type == "evidence":
        writer.writerow(["Reference", "Plan", "Task", "Issue", "Type", "Status", "Uploaded", "Verified", "File Hash"])
        rows = RemediationEvidence.objects.select_related("remediation_plan", "remediation_task", "integrity_issue")
        if fund:
            rows = rows.filter(Q(remediation_plan__fund=fund) | Q(remediation_plan__fund__isnull=True))
        for row in rows[:2000]:
            writer.writerow([row.evidence_reference, row.remediation_plan.plan_reference, getattr(row.remediation_task, "task_reference", ""), getattr(row.integrity_issue, "issue_reference", ""), row.evidence_type, row.verification_status, row.uploaded_at, row.verified_at or "", row.file_hash or ""])
    elif report_type == "reviews":
        writer.writerow(["Reference", "Plan", "Reviewer", "Type", "Status", "Reviewed At", "Notes"])
        rows = RemediationReview.objects.select_related("remediation_plan", "reviewer")
        if fund:
            rows = rows.filter(Q(remediation_plan__fund=fund) | Q(remediation_plan__fund__isnull=True))
        for row in rows[:2000]:
            writer.writerow([row.review_reference, row.remediation_plan.plan_reference, row.reviewer.email if row.reviewer else "", row.review_type, row.status, row.reviewed_at or "", row.review_notes])
    elif report_type == "exceptions":
        writer.writerow(["Reference", "Issue", "Type", "Status", "Accepted By", "Accepted At", "Expires At", "Reason"])
        rows = RemediationException.objects.select_related("integrity_issue", "accepted_by")
        if fund:
            rows = rows.filter(Q(integrity_issue__fund=fund) | Q(integrity_issue__fund__isnull=True))
        for row in rows[:2000]:
            writer.writerow([row.exception_reference, row.integrity_issue.issue_reference, row.exception_type, row.status, row.accepted_by.email if row.accepted_by else "", row.accepted_at, row.expires_at or "", row.reason])
    elif report_type == "overdue":
        writer.writerow(["Type", "Reference", "Severity/Priority", "Status", "Due", "Title"])
        issues = IntegrityIssue.objects.filter(remediation_sla_status__in=[RemediationSlaStatus.OVERDUE, RemediationSlaStatus.DEFERRED_OVERDUE, RemediationSlaStatus.EXPIRED_EXCEPTION])
        if fund:
            issues = issues.filter(Q(fund=fund) | Q(fund__isnull=True))
        for issue in issues[:1000]:
            writer.writerow(["issue", issue.issue_reference, issue.severity, issue.status, issue.remediation_sla_due_at or issue.deferred_until or "", issue.title])
        tasks = RemediationTask.objects.filter(status__in=ACTIVE_TASK_STATUSES, due_date__lt=timezone.localdate())
        if fund:
            tasks = tasks.filter(Q(remediation_plan__fund=fund) | Q(remediation_plan__fund__isnull=True))
        for task in tasks[:1000]:
            writer.writerow(["task", task.task_reference, task.priority, task.status, task.due_date, task.title])
    elif report_type == "signoff":
        writer.writerow(["Checklist", "Status", "Critical", "High", "Overdue", "Expired", "Blockers", "Summary"])
        rows = OperationalSignoffChecklist.objects.all()
        if fund:
            rows = rows.filter(Q(fund=fund) | Q(fund__isnull=True))
        for row in rows[:1000]:
            writer.writerow([row.checklist_reference, row.status, row.open_critical_issue_count, row.open_high_issue_count, row.overdue_remediation_count, row.expired_exception_count, row.unresolved_blocker_count, row.data_quality_summary])
    elif report_type == "decisions":
        writer.writerow(["Date", "Decision", "Actor", "Plan", "Task", "Issue", "Reason", "Notes"])
        rows = RemediationDecision.objects.select_related("actor", "remediation_plan", "remediation_task", "integrity_issue")
        if fund:
            rows = rows.filter(Q(remediation_plan__fund=fund) | Q(remediation_plan__fund__isnull=True) | Q(integrity_issue__fund=fund) | Q(integrity_issue__fund__isnull=True))
        for row in rows[:3000]:
            writer.writerow([row.decision_date, row.decision_type, row.actor.email if row.actor else "System", getattr(row.remediation_plan, "plan_reference", ""), getattr(row.remediation_task, "task_reference", ""), getattr(row.integrity_issue, "issue_reference", ""), row.reason, row.notes])
    else:
        writer.writerow(["Reference", "Title", "Type", "Severity", "Status", "Owner", "Target", "Created", "Signed Off"])
        rows = RemediationPlan.objects.select_related("owner_user")
        if fund:
            rows = rows.filter(Q(fund=fund) | Q(fund__isnull=True))
        for row in rows[:2000]:
            writer.writerow([row.plan_reference, row.title, row.plan_type, row.severity, row.status, row.owner_user.email if row.owner_user else row.owner_role, row.target_completion_date or "", row.created_at, row.signed_off_at or ""])
    target = fund or RemediationPolicySetting.objects.first() or Fund.objects.first()
    if target is not None:
        _audit("remediation report exported", target, actor=actor, reason=report_type)
    return response


def protected_remediation_evidence_download(evidence, actor, request=None):
    if not can_download_remediation_evidence(actor, evidence=evidence):
        raise PermissionDenied("You do not have permission to download remediation evidence.")
    if not evidence.file:
        raise ValidationError("This evidence record has no uploaded file.")
    _audit("remediation evidence downloaded", evidence, actor=actor, request=request)
    return evidence.file
