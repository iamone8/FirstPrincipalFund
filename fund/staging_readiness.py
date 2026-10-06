import csv
import hashlib
import json
import zipfile
from io import BytesIO, StringIO
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone

from .models import (
    AuditLog,
    BackupRecord,
    Fund,
    GoNoGoDecision,
    IntegrityIssue,
    IntegrityRun,
    NotificationEventLog,
    NotificationMessage,
    OperationalSignoffChecklist,
    ProductionPreflightCheck,
    ProductionPreflightItem,
    ProductionSimulationCheck,
    ProductionSimulationRun,
    RemediationException,
    RestoreTestRecord,
    SourceHandoffSnapshot,
    StagingDeploymentDryRun,
    StagingDeploymentStep,
    StagingReadinessBlocker,
    StagingReadinessDecision,
    StagingReadinessPack,
)
from .services import (
    is_auditor,
    is_founder_admin,
    is_secretary,
    is_treasurer,
    queue_created_notification,
)
from .staging_deployment import (
    check_prod_settings_with_staging_env,
    check_staging_env_template,
    detect_large_static_files,
    validate_git_source_handoff,
)


OPEN_BLOCKER_STATUSES = {
    StagingReadinessBlocker.Status.OPEN,
    StagingReadinessBlocker.Status.IN_PROGRESS,
    StagingReadinessBlocker.Status.DEFERRED,
}
NON_AUTO_REOPEN_STATUSES = {
    StagingReadinessBlocker.Status.RESOLVED,
    StagingReadinessBlocker.Status.ACCEPTED_RISK,
    StagingReadinessBlocker.Status.NOT_APPLICABLE,
    StagingReadinessBlocker.Status.ARCHIVED,
}
LARGE_VIDEO_PATH = "static/videos/login_background.mp4"
LARGE_STATIC_DECISIONS = {
    "keep_in_git",
    "compress_before_staging",
    "move_to_lfs_later",
    "move_to_deployment_storage_later",
    "external_storage_future_decision",
}


def readiness_reference(prefix="FPF-READY"):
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


def _decision(decision_type, actor=None, *, blocker=None, source_snapshot=None, readiness_pack=None, previous_status="", new_status="", reason="", notes=""):
    return StagingReadinessDecision.objects.create(
        blocker=blocker,
        source_snapshot=source_snapshot,
        readiness_pack=readiness_pack,
        actor=_actor(actor),
        decision_type=decision_type,
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
    )


def _safe_notification(event_type, related_object=None, actor=None, context=None, priority=None):
    try:
        from django.contrib.auth import get_user_model

        recipient = get_user_model().objects.filter(is_active=True, profile__role__name="Founder Admin").order_by("id").first()
        if recipient is None:
            return None
        return queue_created_notification(
            event_type=event_type,
            recipient_user=recipient,
            context=context or {},
            related_object=related_object,
            actor=actor,
            priority=priority or NotificationMessage.Priority.HIGH,
        )
    except Exception as exc:
        try:
            NotificationEventLog.objects.create(
                event_reference=readiness_reference("FPF-NOTIF-EVT"),
                event_type=event_type,
                status=NotificationEventLog.Status.FAILED,
                actor=_actor(actor),
                details=str(exc),
                related_object_type=related_object.__class__.__name__ if related_object else "",
                related_object_id=str(getattr(related_object, "pk", "")) if related_object else "",
            )
        except Exception:
            pass
        return None


def can_view_staging_readiness(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_manage_staging_readiness(user):
    return bool(getattr(user, "is_authenticated", False) and is_founder_admin(user) and not is_auditor(user))


def require_staging_readiness_view(user):
    if not can_view_staging_readiness(user):
        raise PermissionDenied("You do not have permission to view staging readiness records.")


def require_staging_readiness_manage(user):
    if not can_manage_staging_readiness(user):
        raise PermissionDenied("Only Founder Admin can manage staging readiness blockers and packs.")


def _check_file_status(path):
    return SourceHandoffSnapshot.CheckStatus.PASSED if (Path(settings.BASE_DIR) / path).exists() else SourceHandoffSnapshot.CheckStatus.FAILED


def _source_snapshot_status(result):
    if result.get("status") == "failed":
        return SourceHandoffSnapshot.Status.FAILED
    if result.get("status") == "warning" or result.get("working_tree_dirty"):
        return SourceHandoffSnapshot.Status.PASSED_WITH_WARNINGS
    return SourceHandoffSnapshot.Status.PASSED


@transaction.atomic
def create_source_handoff_snapshot(actor=None, notes=""):
    if not can_manage_staging_readiness(actor):
        raise PermissionDenied("Only Founder Admin can create source handoff snapshots.")
    result = validate_git_source_handoff()
    forbidden = result.get("forbidden_files", [])
    large_files = result.get("large_files", [])
    env_status = SourceHandoffSnapshot.CheckStatus.PASSED
    env_missing = [path for path in [".env.example", ".env.production.example", ".env.staging.example"] if not (Path(settings.BASE_DIR) / path).exists()]
    if env_missing:
        env_status = SourceHandoffSnapshot.CheckStatus.FAILED
    snapshot = SourceHandoffSnapshot.objects.create(
        snapshot_reference=readiness_reference("FPF-SOURCE"),
        status=_source_snapshot_status(result),
        branch_name=result.get("branch", ""),
        commit_hash=result.get("commit", ""),
        remote_origin_redacted=result.get("remote_origin", ""),
        github_remote_detected=bool(result.get("remote_is_github")),
        working_tree_clean=not bool(result.get("working_tree_dirty")),
        forbidden_tracked_files_count=len(forbidden),
        forbidden_tracked_files_summary="\n".join(forbidden[:300]),
        large_static_files_count=len(large_files),
        large_static_files_summary="\n".join(f"{row.get('path')} ({row.get('size_bytes')} bytes, {row.get('severity')})" for row in large_files[:300]),
        gitignore_status=_check_file_status(".gitignore"),
        dockerignore_status=_check_file_status(".dockerignore"),
        env_examples_status=env_status,
        source_handoff_summary="\n".join(result.get("failures", []) + result.get("warnings", [])) or "Source handoff checks passed.",
        created_by=_actor(actor),
        notes=notes or "",
    )
    _decision(StagingReadinessDecision.DecisionType.SOURCE_SNAPSHOT_CREATED, actor, source_snapshot=snapshot, new_status=snapshot.status)
    _audit("staging readiness source handoff snapshot created", snapshot, actor=actor, after_state={"status": snapshot.status, "forbidden": len(forbidden), "large": len(large_files)})
    return snapshot


def _active_or_reopenable(blocker):
    if blocker is None:
        return False
    if blocker.status in OPEN_BLOCKER_STATUSES:
        return True
    if blocker.status == StagingReadinessBlocker.Status.RESOLVED:
        return True
    if blocker.status == StagingReadinessBlocker.Status.ACCEPTED_RISK and blocker.expires_at and blocker.expires_at <= timezone.now():
        return True
    return False


@transaction.atomic
def create_or_update_readiness_blocker(
    *,
    blocker_reference,
    source,
    title,
    description="",
    severity=StagingReadinessBlocker.Severity.WARNING,
    remediation_plan="",
    evidence_reference="",
    actor=None,
    linked_staging_dry_run=None,
    linked_production_preflight=None,
    linked_production_simulation_run=None,
    notes="",
):
    existing = StagingReadinessBlocker.objects.filter(blocker_reference=blocker_reference).first()
    if existing and not _active_or_reopenable(existing):
        return existing, False
    if existing:
        before = _object_state(existing)
        previous = existing.status
        existing.source = source
        existing.title = title
        existing.description = description
        existing.severity = severity
        existing.status = StagingReadinessBlocker.Status.OPEN
        existing.remediation_plan = remediation_plan
        existing.evidence_reference = evidence_reference
        existing.linked_staging_dry_run = linked_staging_dry_run
        existing.linked_production_preflight = linked_production_preflight
        existing.linked_production_simulation_run = linked_production_simulation_run
        existing.notes = "\n".join(filter(None, [existing.notes, notes]))
        existing.save()
        _audit("staging readiness blocker updated", existing, actor=actor, before_state=before, reason=title)
        if previous != existing.status:
            _decision(StagingReadinessDecision.DecisionType.BLOCKER_CREATED, actor, blocker=existing, previous_status=previous, new_status=existing.status, reason="Expired or recurring blocker reopened.")
        return existing, False
    blocker = StagingReadinessBlocker.objects.create(
        blocker_reference=blocker_reference,
        source=source,
        title=title,
        description=description,
        severity=severity,
        status=StagingReadinessBlocker.Status.OPEN,
        remediation_plan=remediation_plan,
        evidence_reference=evidence_reference,
        created_by=_actor(actor),
        linked_staging_dry_run=linked_staging_dry_run,
        linked_production_preflight=linked_production_preflight,
        linked_production_simulation_run=linked_production_simulation_run,
        notes=notes,
    )
    _decision(StagingReadinessDecision.DecisionType.BLOCKER_CREATED, actor, blocker=blocker, new_status=blocker.status, reason=title)
    _audit("staging readiness blocker created", blocker, actor=actor, reason=title)
    _safe_notification("staging_readiness_blocker_created", blocker, actor=actor, context={"blocker_reference": blocker.blocker_reference, "severity": blocker.severity})
    return blocker, True


@transaction.atomic
def resolve_readiness_blocker(blocker, actor, remediation_result, evidence_reference="", notes=""):
    require_staging_readiness_manage(actor)
    if not (remediation_result or "").strip():
        raise ValidationError("A remediation result is required.")
    blocker = StagingReadinessBlocker.objects.select_for_update().get(pk=blocker.pk)
    before = _object_state(blocker)
    previous = blocker.status
    blocker.status = StagingReadinessBlocker.Status.RESOLVED
    blocker.remediation_result = remediation_result
    blocker.evidence_reference = evidence_reference or blocker.evidence_reference
    blocker.resolved_by = _actor(actor)
    blocker.resolved_at = timezone.now()
    blocker.notes = "\n".join(filter(None, [blocker.notes, notes]))
    blocker.save()
    _decision(StagingReadinessDecision.DecisionType.BLOCKER_RESOLVED, actor, blocker=blocker, previous_status=previous, new_status=blocker.status, reason=remediation_result, notes=notes)
    _audit("staging readiness blocker resolved", blocker, actor=actor, before_state=before, reason=remediation_result)
    return blocker


@transaction.atomic
def accept_readiness_blocker_risk(blocker, actor, reason, expires_at=None, evidence_reference="", notes=""):
    require_staging_readiness_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("An accepted-risk reason is required.")
    blocker = StagingReadinessBlocker.objects.select_for_update().get(pk=blocker.pk)
    before = _object_state(blocker)
    previous = blocker.status
    blocker.status = StagingReadinessBlocker.Status.ACCEPTED_RISK
    blocker.accepted_risk_reason = reason
    blocker.accepted_by = _actor(actor)
    blocker.accepted_at = timezone.now()
    blocker.expires_at = expires_at
    blocker.evidence_reference = evidence_reference or blocker.evidence_reference
    blocker.notes = "\n".join(filter(None, [blocker.notes, notes]))
    blocker.save()
    _decision(StagingReadinessDecision.DecisionType.BLOCKER_ACCEPTED_RISK, actor, blocker=blocker, previous_status=previous, new_status=blocker.status, reason=reason, notes=notes)
    _audit("staging readiness blocker accepted risk", blocker, actor=actor, before_state=before, reason=reason)
    return blocker


@transaction.atomic
def defer_readiness_blocker(blocker, actor, reason, expires_at=None, notes=""):
    require_staging_readiness_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("A deferral reason is required.")
    blocker = StagingReadinessBlocker.objects.select_for_update().get(pk=blocker.pk)
    before = _object_state(blocker)
    previous = blocker.status
    blocker.status = StagingReadinessBlocker.Status.DEFERRED
    blocker.accepted_risk_reason = reason
    blocker.expires_at = expires_at
    blocker.notes = "\n".join(filter(None, [blocker.notes, notes]))
    blocker.save()
    _decision(StagingReadinessDecision.DecisionType.BLOCKER_DEFERRED, actor, blocker=blocker, previous_status=previous, new_status=blocker.status, reason=reason, notes=notes)
    _audit("staging readiness blocker deferred", blocker, actor=actor, before_state=before, reason=reason)
    return blocker


def _create_blocker(ref, source, title, description, severity, remediation, actor=None, **links):
    blocker, created = create_or_update_readiness_blocker(
        blocker_reference=ref,
        source=source,
        title=title,
        description=description,
        severity=severity,
        remediation_plan=remediation,
        actor=actor,
        **links,
    )
    return blocker, created


def _severity_for_status(status, default=StagingReadinessBlocker.Severity.HIGH):
    return StagingReadinessBlocker.Severity.CRITICAL if status == "failed" else default


def _scan_git_source(actor=None):
    result = validate_git_source_handoff()
    blockers = []
    source = StagingReadinessBlocker.Source.GIT_SOURCE_HANDOFF
    if result.get("working_tree_dirty"):
        blockers.append(_create_blocker("FPF-READY-GIT-WORKTREE", source, "Working tree is not clean", result.get("working_tree_summary", ""), StagingReadinessBlocker.Severity.WARNING, "Commit, stash, or explicitly document accepted local changes before source handoff.", actor=actor)[0])
    if not result.get("commit"):
        blockers.append(_create_blocker("FPF-READY-GIT-COMMIT", source, "Current commit was not detected", "Git could not report a current commit hash.", StagingReadinessBlocker.Severity.HIGH, "Confirm the repository has at least one commit and Git is available in the runtime.", actor=actor)[0])
    if not result.get("remote_origin"):
        blockers.append(_create_blocker("FPF-READY-GIT-REMOTE", source, "Remote origin is not configured", "No redacted origin remote was detected.", StagingReadinessBlocker.Severity.HIGH, "Configure a GitHub remote before source handoff, using placeholders and no secrets.", actor=actor)[0])
    elif not result.get("remote_is_github"):
        blockers.append(_create_blocker("FPF-READY-GIT-GITHUB", source, "Remote origin is not a GitHub URL", result.get("remote_origin", ""), StagingReadinessBlocker.Severity.WARNING, "Confirm the intended GitHub handoff remote or document the alternate source control target.", actor=actor)[0])
    if result.get("forbidden_files"):
        blockers.append(_create_blocker("FPF-READY-GIT-FORBIDDEN", source, "Forbidden tracked files detected", "\n".join(result.get("forbidden_files", [])[:300]), StagingReadinessBlocker.Severity.CRITICAL, "Remove forbidden tracked paths from source control using safe Git history/source hygiene procedures before handoff.", actor=actor)[0])
    if result.get("missing_required_files"):
        blockers.append(_create_blocker("FPF-READY-GIT-SAFETY-FILES", source, "Source-control safety files missing", ", ".join(result.get("missing_required_files", [])), StagingReadinessBlocker.Severity.CRITICAL, "Add .gitignore, .dockerignore, and environment example files with placeholder values only.", actor=actor)[0])
    large_video = [row for row in result.get("large_files", []) if row.get("path") == LARGE_VIDEO_PATH]
    decision_blocker = StagingReadinessBlocker.objects.filter(blocker_reference="FPF-READY-LARGE-LOGIN-VIDEO").first()
    if large_video and not decision_blocker:
        row = large_video[0]
        blockers.append(_create_blocker(
            "FPF-READY-LARGE-LOGIN-VIDEO",
            StagingReadinessBlocker.Source.LARGE_STATIC_ASSET,
            "Large login background video requires handoff decision",
            f"{row.get('path')} is {row.get('size_bytes')} bytes. Decision required: keep in Git, compress later, move to Git LFS later, move to deployment storage later, or external storage future decision.",
            StagingReadinessBlocker.Severity.WARNING if row.get("severity") == "warning" else StagingReadinessBlocker.Severity.CRITICAL,
            "Record the explicit large-static-asset decision. Do not upload/remove/compress automatically in this milestone.",
            actor=actor,
        )[0])
    return blockers, result


def _scan_preflight(actor=None):
    blockers = []
    preflight = ProductionPreflightCheck.objects.first()
    source = StagingReadinessBlocker.Source.PRODUCTION_PREFLIGHT
    if not preflight:
        blockers.append(_create_blocker("FPF-READY-PREFLIGHT-MISSING", source, "Production preflight has not been run", "No ProductionPreflightCheck exists.", StagingReadinessBlocker.Severity.HIGH, "Run the deployment hardening production preflight and review the results.", actor=actor)[0])
        return blockers
    if preflight.status == ProductionPreflightCheck.Status.FAILED:
        blockers.append(_create_blocker("FPF-READY-PREFLIGHT-FAILED", source, "Latest production preflight failed", preflight.failure_summary or preflight.overall_summary, StagingReadinessBlocker.Severity.CRITICAL, "Resolve failed production hardening items or explicitly accept risk according to governance policy.", actor=actor, linked_production_preflight=preflight)[0])
    critical_items = preflight.items.filter(status=ProductionPreflightItem.Status.FAILED, severity=ProductionPreflightItem.Severity.CRITICAL)
    if critical_items.exists():
        blockers.append(_create_blocker("FPF-READY-PREFLIGHT-CRITICAL-ITEMS", source, "Critical production preflight items failed", "\n".join(f"{item.item_reference}: {item.title}" for item in critical_items[:50]), StagingReadinessBlocker.Severity.CRITICAL, "Resolve each critical hardening item before staging handoff.", actor=actor, linked_production_preflight=preflight)[0])
    category_checks = [
        ("FPF-READY-PREFLIGHT-SMTP", StagingReadinessBlocker.Source.SMTP, [ProductionPreflightItem.Category.EMAIL], "SMTP readiness is not passing"),
        ("FPF-READY-PREFLIGHT-PROTECTED-MEDIA", StagingReadinessBlocker.Source.PROTECTED_MEDIA, [ProductionPreflightItem.Category.MEDIA], "Protected media readiness is not passing"),
        ("FPF-READY-PREFLIGHT-BACKUP", StagingReadinessBlocker.Source.BACKUP_RESTORE, [ProductionPreflightItem.Category.BACKUPS, ProductionPreflightItem.Category.RESTORE], "Backup/restore readiness is not passing"),
    ]
    for ref, category_source, categories, title in category_checks:
        failed = preflight.items.filter(category__in=categories, status=ProductionPreflightItem.Status.FAILED)
        if failed.exists():
            blockers.append(_create_blocker(ref, category_source, title, "\n".join(f"{item.item_reference}: {item.title}" for item in failed[:50]), StagingReadinessBlocker.Severity.HIGH, "Complete or document this readiness area before handoff.", actor=actor, linked_production_preflight=preflight)[0])
    return blockers


def _scan_simulation(actor=None):
    blockers = []
    run = ProductionSimulationRun.objects.first()
    source = StagingReadinessBlocker.Source.PRODUCTION_SIMULATION
    if not run:
        blockers.append(_create_blocker("FPF-READY-SIM-MISSING", source, "Production simulation has not been run", "No ProductionSimulationRun exists.", StagingReadinessBlocker.Severity.HIGH, "Run the local production simulation and produce sign-off evidence.", actor=actor)[0])
        return blockers
    if run.status == ProductionSimulationRun.Status.FAILED:
        blockers.append(_create_blocker("FPF-READY-SIM-FAILED", source, "Latest production simulation failed", run.failure_summary or run.overall_summary, StagingReadinessBlocker.Severity.CRITICAL, "Resolve failed simulation checks before staging handoff.", actor=actor, linked_production_simulation_run=run)[0])
    critical = run.checks.filter(status=ProductionSimulationCheck.Status.FAILED, severity=ProductionSimulationCheck.Severity.CRITICAL)
    if critical.exists():
        blockers.append(_create_blocker("FPF-READY-SIM-CRITICAL-CHECKS", source, "Critical production simulation checks failed", "\n".join(f"{item.check_reference}: {item.title}" for item in critical[:50]), StagingReadinessBlocker.Severity.CRITICAL, "Resolve critical simulation checks before staging handoff.", actor=actor, linked_production_simulation_run=run)[0])
    if not run.evidence_archive and not run.archives.exclude(status__in=["failed", "archived"]).exists():
        blockers.append(_create_blocker("FPF-READY-SIM-ARCHIVE", source, "Production simulation evidence archive is missing", "No completed simulation evidence archive is linked to the latest run.", StagingReadinessBlocker.Severity.HIGH, "Generate the protected production simulation evidence archive.", actor=actor, linked_production_simulation_run=run)[0])
    unsigned = run.signoff_packs.exclude(status="signed_off").count()
    if unsigned:
        blockers.append(_create_blocker("FPF-READY-SIM-SIGNOFF", StagingReadinessBlocker.Source.SIGNOFF_PACK, "Production simulation sign-off packs are unsigned", f"{unsigned} sign-off pack(s) are not signed off.", StagingReadinessBlocker.Severity.HIGH, "Complete or reject sign-off packs before staging readiness approval.", actor=actor, linked_production_simulation_run=run)[0])
    if not run.go_no_go_decisions.filter(status__in=[GoNoGoDecision.Status.APPROVED_GO, GoNoGoDecision.Status.CONDITIONAL_GO]).exists():
        blockers.append(_create_blocker("FPF-READY-SIM-GO-NOGO", source, "Go/no-go decision is missing", "No approved go or conditional-go decision exists for the latest production simulation run.", StagingReadinessBlocker.Severity.HIGH, "Record an internal go/no-go decision before readiness pack approval.", actor=actor, linked_production_simulation_run=run)[0])
    return blockers


def _scan_backup_restore(actor=None):
    blockers = []
    verified_backup = BackupRecord.objects.filter(status__in=[BackupRecord.Status.VERIFIED, BackupRecord.Status.RESTORED_TESTED]).first()
    restore = RestoreTestRecord.objects.filter(status=RestoreTestRecord.Status.PASSED).first()
    if not verified_backup:
        blockers.append(_create_blocker("FPF-READY-BACKUP-VERIFIED", StagingReadinessBlocker.Source.BACKUP_RESTORE, "Verified backup evidence is missing", "No verified or restore-tested backup record exists.", StagingReadinessBlocker.Severity.HIGH, "Create and verify a backup record before staging readiness approval.", actor=actor)[0])
    if not restore:
        blockers.append(_create_blocker("FPF-READY-RESTORE-TESTED", StagingReadinessBlocker.Source.BACKUP_RESTORE, "Restore test evidence is missing", "No passed restore test record exists.", StagingReadinessBlocker.Severity.HIGH, "Run a disposable restore test and record the result.", actor=actor)[0])
    return blockers


def _scan_integrity_remediation(actor=None):
    blockers = []
    latest_integrity = IntegrityRun.objects.first()
    if not latest_integrity or latest_integrity.status not in {IntegrityRun.Status.COMPLETED, IntegrityRun.Status.COMPLETED_WITH_WARNINGS}:
        blockers.append(_create_blocker("FPF-READY-INTEGRITY-RUN", StagingReadinessBlocker.Source.SIGNOFF_PACK, "Current integrity run evidence is missing", "No completed integrity run exists.", StagingReadinessBlocker.Severity.HIGH, "Run the Integrity Center checks and review issues before staging readiness approval.", actor=actor)[0])
    critical = IntegrityIssue.objects.filter(status__in=["open", "in_review", "deferred"], severity="critical")
    if critical.exists():
        blockers.append(_create_blocker("FPF-READY-INTEGRITY-CRITICAL", StagingReadinessBlocker.Source.SIGNOFF_PACK, "Critical integrity issues remain open", f"{critical.count()} critical issue(s) remain open/in review/deferred.", StagingReadinessBlocker.Severity.CRITICAL, "Resolve through controlled module workflows or explicitly accept risk where policy allows.", actor=actor)[0])
    expired = RemediationException.objects.filter(status=RemediationException.Status.ACTIVE, expires_at__lte=timezone.now())
    if expired.exists():
        blockers.append(_create_blocker("FPF-READY-REMEDIATION-EXPIRED", StagingReadinessBlocker.Source.SIGNOFF_PACK, "Expired remediation exceptions exist", f"{expired.count()} active exception(s) have expired.", StagingReadinessBlocker.Severity.HIGH, "Review, revoke, replace, or resolve expired exceptions.", actor=actor)[0])
    signoff = OperationalSignoffChecklist.objects.filter(status=OperationalSignoffChecklist.Status.SIGNED_OFF).first()
    if not signoff:
        blockers.append(_create_blocker("FPF-READY-OPERATIONAL-SIGNOFF", StagingReadinessBlocker.Source.SIGNOFF_PACK, "Operational sign-off is missing", "No signed operational sign-off checklist exists.", StagingReadinessBlocker.Severity.HIGH, "Complete operational sign-off through the Remediation Center.", actor=actor)[0])
    return blockers


def _scan_staging_dry_run(actor=None):
    blockers = []
    dry_run = StagingDeploymentDryRun.objects.first()
    source = StagingReadinessBlocker.Source.STAGING_DRY_RUN
    if not dry_run:
        blockers.append(_create_blocker("FPF-READY-STAGE-MISSING", source, "Staging dry run has not been run", "No StagingDeploymentDryRun exists.", StagingReadinessBlocker.Severity.HIGH, "Run the local staging deployment dry run.", actor=actor)[0])
        return blockers
    if dry_run.status == StagingDeploymentDryRun.Status.FAILED:
        blockers.append(_create_blocker("FPF-READY-STAGE-FAILED", source, "Latest staging dry run failed", dry_run.failure_summary or dry_run.overall_summary, StagingReadinessBlocker.Severity.HIGH, "Resolve failed dry-run steps before staging source handoff.", actor=actor, linked_staging_dry_run=dry_run)[0])
    critical_steps = dry_run.steps.filter(status=StagingDeploymentStep.Status.FAILED, severity=StagingDeploymentStep.Severity.CRITICAL)
    if critical_steps.exists():
        blockers.append(_create_blocker("FPF-READY-STAGE-CRITICAL-STEPS", source, "Critical staging dry-run steps failed", "\n".join(f"{step.step_reference}: {step.title}" for step in critical_steps[:50]), StagingReadinessBlocker.Severity.CRITICAL, "Resolve critical staging dry-run steps.", actor=actor, linked_staging_dry_run=dry_run)[0])
    if not dry_run.evidence_archive:
        blockers.append(_create_blocker("FPF-READY-STAGE-ARCHIVE", source, "Staging evidence archive is missing", "The latest staging dry run has no protected evidence archive.", StagingReadinessBlocker.Severity.HIGH, "Generate the protected staging dry-run evidence archive.", actor=actor, linked_staging_dry_run=dry_run)[0])
    return blockers


def _scan_environment(actor=None):
    blockers = []
    env_check = check_staging_env_template()
    prod_check = check_prod_settings_with_staging_env()
    if env_check.get("status") == "failed":
        blockers.append(_create_blocker("FPF-READY-ENV-TEMPLATES", StagingReadinessBlocker.Source.ENVIRONMENT, "Staging/production env examples are incomplete", "\n".join(env_check.get("failures", [])), StagingReadinessBlocker.Severity.CRITICAL, "Update .env.staging.example and .env.production.example with placeholders only.", actor=actor)[0])
    if prod_check.get("status") == "failed":
        blockers.append(_create_blocker("FPF-READY-PROD-SETTINGS-IMPORT", StagingReadinessBlocker.Source.ENVIRONMENT, "Production settings import check failed", "\n".join(prod_check.get("failures", [])), StagingReadinessBlocker.Severity.CRITICAL, "Fix settings_prod dummy-env import and fail-fast production setting validation.", actor=actor)[0])
    return blockers


def scan_staging_readiness_blockers(actor=None):
    if actor is not None and not can_manage_staging_readiness(actor):
        raise PermissionDenied("Only Founder Admin can scan staging readiness blockers.")
    all_blockers = []
    scan_details = {}
    git_blockers, git_result = _scan_git_source(actor=actor)
    all_blockers.extend(git_blockers)
    scan_details["git_source"] = git_result
    for scanner in [_scan_preflight, _scan_simulation, _scan_backup_restore, _scan_integrity_remediation, _scan_staging_dry_run, _scan_environment]:
        all_blockers.extend(scanner(actor=actor))
    open_blockers = StagingReadinessBlocker.objects.filter(status__in=OPEN_BLOCKER_STATUSES)
    return {
        "created_or_open_references": sorted({blocker.blocker_reference for blocker in all_blockers}),
        "open_critical_count": open_blockers.filter(severity=StagingReadinessBlocker.Severity.CRITICAL).count(),
        "open_high_count": open_blockers.filter(severity=StagingReadinessBlocker.Severity.HIGH).count(),
        "open_total_count": open_blockers.count(),
        "accepted_risk_count": StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK).count(),
        "scan_details": scan_details,
    }


def _latest_signoff():
    return OperationalSignoffChecklist.objects.filter(status=OperationalSignoffChecklist.Status.SIGNED_OFF).first() or OperationalSignoffChecklist.objects.first()


def _pack_counts():
    open_blockers = StagingReadinessBlocker.objects.filter(status__in=OPEN_BLOCKER_STATUSES)
    accepted = StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK)
    return {
        "open_critical": open_blockers.filter(severity=StagingReadinessBlocker.Severity.CRITICAL).count(),
        "open_high": open_blockers.filter(severity=StagingReadinessBlocker.Severity.HIGH).count(),
        "accepted": accepted.count(),
        "open_total": open_blockers.count(),
    }


@transaction.atomic
def create_staging_readiness_pack(actor, title="Staging Readiness Pack", notes=""):
    require_staging_readiness_manage(actor)
    counts = _pack_counts()
    pack = StagingReadinessPack.objects.create(
        pack_reference=readiness_reference("FPF-READY-PACK"),
        title=title,
        status=StagingReadinessPack.Status.DRAFT,
        latest_source_snapshot=SourceHandoffSnapshot.objects.first(),
        latest_staging_dry_run=StagingDeploymentDryRun.objects.first(),
        latest_production_preflight=ProductionPreflightCheck.objects.first(),
        latest_production_simulation_run=ProductionSimulationRun.objects.first(),
        latest_integrity_run=IntegrityRun.objects.first(),
        latest_remediation_signoff=_latest_signoff(),
        blocker_summary=f"Open critical: {counts['open_critical']}; open high: {counts['open_high']}; accepted risks: {counts['accepted']}.",
        open_critical_count=counts["open_critical"],
        open_high_count=counts["open_high"],
        accepted_risk_count=counts["accepted"],
        generated_by=_actor(actor),
        notes=notes or "",
    )
    _decision(StagingReadinessDecision.DecisionType.READINESS_PACK_CREATED, actor, readiness_pack=pack, new_status=pack.status)
    _audit("staging readiness pack created", pack, actor=actor)
    return pack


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
            blocker.created_at,
            blocker.resolved_at,
            blocker.accepted_at,
            blocker.expires_at,
        ]
        for blocker in queryset[:5000]
    ]


def run_staging_readiness_gate(fail_on_critical=False):
    counts = _pack_counts()
    latest_snapshot = SourceHandoffSnapshot.objects.first()
    latest_pack = StagingReadinessPack.objects.first()
    status = "failed" if counts["open_critical"] else "warning" if counts["open_high"] or counts["accepted"] else "passed"
    result = {
        "status": status,
        "open_critical_count": counts["open_critical"],
        "open_high_count": counts["open_high"],
        "accepted_risk_count": counts["accepted"],
        "latest_source_snapshot": latest_snapshot.snapshot_reference if latest_snapshot else "",
        "latest_readiness_pack": latest_pack.pack_reference if latest_pack else "",
        "recommended_next_action": "Resolve or explicitly accept critical blockers." if counts["open_critical"] else "Review high blockers and accepted risks before sign-off." if status == "warning" else "Readiness gate is clear for local staging handoff review.",
        "fail_on_critical": fail_on_critical,
    }
    return result


def _source_snapshot_payload(snapshot):
    if not snapshot:
        return {"snapshot_reference": "", "status": "missing"}
    return {
        "snapshot_reference": snapshot.snapshot_reference,
        "status": snapshot.status,
        "branch_name": snapshot.branch_name,
        "commit_hash": snapshot.commit_hash,
        "remote_origin_redacted": snapshot.remote_origin_redacted,
        "github_remote_detected": snapshot.github_remote_detected,
        "working_tree_clean": snapshot.working_tree_clean,
        "forbidden_tracked_files_count": snapshot.forbidden_tracked_files_count,
        "forbidden_tracked_files_summary": snapshot.forbidden_tracked_files_summary,
        "large_static_files_count": snapshot.large_static_files_count,
        "large_static_files_summary": snapshot.large_static_files_summary,
        "gitignore_status": snapshot.gitignore_status,
        "dockerignore_status": snapshot.dockerignore_status,
        "env_examples_status": snapshot.env_examples_status,
        "source_handoff_summary": snapshot.source_handoff_summary,
        "created_at": snapshot.created_at.isoformat() if snapshot.created_at else "",
    }


def _large_asset_decision_payload():
    blocker = StagingReadinessBlocker.objects.filter(blocker_reference="FPF-READY-LARGE-LOGIN-VIDEO").first()
    path = Path(settings.BASE_DIR) / LARGE_VIDEO_PATH
    return {
        "path": LARGE_VIDEO_PATH,
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "decision_status": blocker.status if blocker else "not_recorded",
        "decision": blocker.evidence_reference if blocker else "",
        "remediation_result": blocker.remediation_result if blocker else "",
        "accepted_risk_reason": blocker.accepted_risk_reason if blocker else "",
        "notes": "Milestone 28 records the decision only. It does not compress, upload, remove, or enable Git LFS.",
    }


def _readiness_archive_files(pack):
    source_result = validate_git_source_handoff()
    readiness_gate = run_staging_readiness_gate()
    latest_preflight = pack.latest_production_preflight or ProductionPreflightCheck.objects.first()
    latest_simulation = pack.latest_production_simulation_run or ProductionSimulationRun.objects.first()
    latest_staging = pack.latest_staging_dry_run or StagingDeploymentDryRun.objects.first()
    latest_integrity = pack.latest_integrity_run or IntegrityRun.objects.first()
    latest_signoff = pack.latest_remediation_signoff or _latest_signoff()
    manifest = {
        "archive_type": "staging_readiness_handoff_pack",
        "pack_reference": pack.pack_reference,
        "generated_at": timezone.now().isoformat(),
        "exclusions": [".env", ".env.production", ".env.staging", "databases", "protected media contents", "backups", "exports", "zip archives", "dependency caches", "member-sensitive data"],
    }
    files = {
        "README.txt": (
            "First Principal Fund staging readiness blocker-resolution and clean source handoff pack.\n"
            "This archive is local readiness evidence only. It does not deploy the application and excludes secrets, database dumps, protected media contents, backups, exports, zip archives, dependency caches, and member-sensitive data by default.\n"
        ),
        "manifest.json": json.dumps(manifest, indent=2, default=str),
        "source_handoff_snapshot.json": json.dumps(_source_snapshot_payload(pack.latest_source_snapshot or SourceHandoffSnapshot.objects.first()), indent=2, default=str),
        "forbidden_tracked_files.csv": _csv_rows(["path"], [[path] for path in source_result.get("forbidden_files", [])]),
        "large_static_asset_decision.json": json.dumps(_large_asset_decision_payload(), indent=2, default=str),
        "staging_readiness_blockers.csv": _csv_rows(["reference", "source", "title", "severity", "status", "evidence", "created_at", "resolved_at", "accepted_at", "expires_at"], _blocker_rows(StagingReadinessBlocker.objects.all())),
        "resolved_blockers.csv": _csv_rows(["reference", "source", "title", "severity", "status", "evidence", "created_at", "resolved_at", "accepted_at", "expires_at"], _blocker_rows(StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.RESOLVED))),
        "accepted_risks.csv": _csv_rows(["reference", "source", "title", "severity", "status", "evidence", "created_at", "resolved_at", "accepted_at", "expires_at"], _blocker_rows(StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK))),
        "production_preflight_summary.csv": _csv_rows(
            ["reference", "environment", "status", "summary", "warnings", "failures"],
            [[check.check_reference, check.environment_name, check.status, check.overall_summary, check.warning_summary, check.failure_summary] for check in ProductionPreflightCheck.objects.all()[:1000]],
        ),
        "production_simulation_summary.csv": _csv_rows(
            ["reference", "title", "status", "archive", "summary", "warnings", "failures"],
            [[run.run_reference, run.title, run.status, run.evidence_archive_id or "", run.overall_summary, run.warning_summary, run.failure_summary] for run in ProductionSimulationRun.objects.all()[:1000]],
        ),
        "staging_dry_run_summary.csv": _csv_rows(
            ["reference", "profile", "status", "branch", "commit", "archive", "summary", "warnings", "failures"],
            [[dry.dry_run_reference, dry.staging_profile.name, dry.status, dry.source_branch, dry.source_commit, dry.evidence_archive_id or "", dry.overall_summary, dry.warning_summary, dry.failure_summary] for dry in StagingDeploymentDryRun.objects.select_related("staging_profile")[:1000]],
        ),
        "backup_restore_summary.csv": _csv_rows(
            ["type", "reference", "status", "created_or_completed"],
            [[backup.backup_type, backup.backup_reference, backup.status, backup.completed_at or backup.created_at] for backup in BackupRecord.objects.all()[:1000]]
            + [["restore_test", restore.test_reference, restore.status, restore.completed_at or restore.created_at] for restore in RestoreTestRecord.objects.all()[:1000]],
        ),
        "integrity_remediation_summary.csv": _csv_rows(
            ["record_type", "reference", "status", "summary"],
            ([[ "integrity_run", latest_integrity.run_reference, latest_integrity.status, latest_integrity.summary] ] if latest_integrity else [])
            + ([[ "operational_signoff", latest_signoff.checklist_reference, latest_signoff.status, latest_signoff.data_quality_summary] ] if latest_signoff else [])
            + [[ "critical_integrity_issue", issue.issue_reference, issue.status, issue.title] for issue in IntegrityIssue.objects.filter(status__in=["open", "in_review", "deferred"], severity="critical")[:1000]],
        ),
        "signoff_pack_summary.csv": _csv_rows(
            ["reference", "status", "signed_off_by", "signed_off_at", "summary"],
            [[latest_signoff.checklist_reference, latest_signoff.status, latest_signoff.signed_off_by.email if latest_signoff and latest_signoff.signed_off_by else "", latest_signoff.signed_off_at if latest_signoff else "", latest_signoff.data_quality_summary if latest_signoff else ""]]
            if latest_signoff
            else [],
        ),
        "readiness_gate_result.json": json.dumps(readiness_gate, indent=2, default=str),
        "command_outputs.txt": (
            "Recommended local readiness commands:\n"
            "python manage.py source_handoff_snapshot --format text\n"
            "python manage.py staging_readiness_scan --format text --fail-on-critical\n"
            "python manage.py large_static_asset_decision --decision keep_in_git --format text\n"
            "python manage.py generate_staging_readiness_pack --generate-archive --format text\n"
            "python manage.py staging_readiness_gate --fail-on-critical --format text\n"
            "python manage.py route_permission_check --format text\n"
            "python manage.py test\n"
        ),
        "docs_index.txt": (
            "docs/staging-readiness-blocker-resolution.md\n"
            "docs/staging-deployment-dry-run.md\n"
            "docs/production-deployment-hardening.md\n"
            "docs/production-simulation-and-local-pilot-signoff.md\n"
            "deployment/README.md\n"
        ),
    }
    return files, manifest


@transaction.atomic
def generate_staging_readiness_evidence_archive(pack, actor=None):
    require_staging_readiness_manage(actor)
    pack = StagingReadinessPack.objects.select_for_update().get(pk=pack.pk)
    before = _object_state(pack)
    previous = pack.status
    pack.status = StagingReadinessPack.Status.GENERATING
    pack.save(update_fields=["status", "updated_at"])
    try:
        buffer = BytesIO()
        files, manifest = _readiness_archive_files(pack)
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for name, content in files.items():
                zip_file.writestr(name, content)
        payload = buffer.getvalue()
        filename = f"{pack.pack_reference}.zip"
        pack.evidence_archive.save(filename, ContentFile(payload), save=False)
        pack.evidence_archive_filename = filename
        pack.evidence_archive_size_bytes = len(payload)
        pack.evidence_archive_checksum_sha256 = hashlib.sha256(payload).hexdigest()
        pack.status = StagingReadinessPack.Status.FAILED if previous == StagingReadinessPack.Status.FAILED else StagingReadinessPack.Status.READY_FOR_REVIEW
        pack.generated_by = _actor(actor)
        pack.generated_at = timezone.now()
        pack.save()
        _decision(StagingReadinessDecision.DecisionType.EVIDENCE_ARCHIVE_GENERATED, actor, readiness_pack=pack, previous_status=previous, new_status=pack.status, notes=json.dumps(manifest, default=str))
        _audit("staging readiness evidence archive generated", pack, actor=actor, before_state=before, after_state={"filename": filename, "checksum": pack.evidence_archive_checksum_sha256})
        _safe_notification("staging_readiness_pack_generated", pack, actor=actor, context={"pack_reference": pack.pack_reference})
        return pack
    except Exception as exc:
        pack.status = StagingReadinessPack.Status.FAILED
        pack.notes = "\n".join(filter(None, [pack.notes, f"Archive generation failed: {exc}"]))
        pack.save(update_fields=["status", "notes", "updated_at"])
        _audit("staging readiness evidence archive failed", pack, actor=actor, reason=str(exc))
        raise


@transaction.atomic
def generate_staging_readiness_pack(pack, actor=None, generate_archive=False):
    require_staging_readiness_manage(actor)
    pack = StagingReadinessPack.objects.select_for_update().get(pk=pack.pk)
    counts = _pack_counts()
    previous = pack.status
    pack.latest_source_snapshot = SourceHandoffSnapshot.objects.first()
    pack.latest_staging_dry_run = StagingDeploymentDryRun.objects.first()
    pack.latest_production_preflight = ProductionPreflightCheck.objects.first()
    pack.latest_production_simulation_run = ProductionSimulationRun.objects.first()
    pack.latest_integrity_run = IntegrityRun.objects.first()
    pack.latest_remediation_signoff = _latest_signoff()
    pack.open_critical_count = counts["open_critical"]
    pack.open_high_count = counts["open_high"]
    pack.accepted_risk_count = counts["accepted"]
    pack.blocker_summary = f"Open critical: {counts['open_critical']}; open high: {counts['open_high']}; accepted risks: {counts['accepted']}."
    pack.status = StagingReadinessPack.Status.READY_FOR_REVIEW if not counts["open_critical"] else StagingReadinessPack.Status.FAILED
    pack.generated_by = _actor(actor)
    pack.generated_at = timezone.now()
    pack.save()
    _decision(StagingReadinessDecision.DecisionType.READINESS_PACK_GENERATED, actor, readiness_pack=pack, previous_status=previous, new_status=pack.status)
    _audit("staging readiness pack generated", pack, actor=actor)
    if generate_archive:
        pack = generate_staging_readiness_evidence_archive(pack, actor=actor)
    return pack


@transaction.atomic
def approve_staging_readiness_pack(pack, actor, reason="", notes=""):
    require_staging_readiness_manage(actor)
    counts = _pack_counts()
    if counts["open_critical"]:
        raise ValidationError("Open critical staging readiness blockers prevent approval.")
    pack = StagingReadinessPack.objects.select_for_update().get(pk=pack.pk)
    previous = pack.status
    pack.status = StagingReadinessPack.Status.APPROVED
    pack.reviewed_by = _actor(actor)
    pack.reviewed_at = timezone.now()
    pack.approved_by = _actor(actor)
    pack.approved_at = timezone.now()
    pack.notes = "\n".join(filter(None, [pack.notes, notes]))
    pack.save()
    _decision(StagingReadinessDecision.DecisionType.READINESS_PACK_APPROVED, actor, readiness_pack=pack, previous_status=previous, new_status=pack.status, reason=reason, notes=notes)
    _audit("staging readiness pack approved", pack, actor=actor, reason=reason)
    return pack


@transaction.atomic
def reject_staging_readiness_pack(pack, actor, reason, notes=""):
    require_staging_readiness_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("A rejection reason is required.")
    pack = StagingReadinessPack.objects.select_for_update().get(pk=pack.pk)
    previous = pack.status
    pack.status = StagingReadinessPack.Status.REJECTED
    pack.reviewed_by = _actor(actor)
    pack.reviewed_at = timezone.now()
    pack.rejected_by = _actor(actor)
    pack.rejected_at = timezone.now()
    pack.rejection_reason = reason
    pack.notes = "\n".join(filter(None, [pack.notes, notes]))
    pack.save()
    _decision(StagingReadinessDecision.DecisionType.READINESS_PACK_REJECTED, actor, readiness_pack=pack, previous_status=previous, new_status=pack.status, reason=reason, notes=notes)
    _audit("staging readiness pack rejected", pack, actor=actor, reason=reason)
    return pack


def protected_staging_readiness_archive_download(pack, actor, request=None):
    if not can_view_staging_readiness(actor):
        _audit("denied staging readiness archive download", pack, actor=actor, request=request)
        raise PermissionDenied("You do not have permission to download staging readiness evidence archives.")
    if not pack.evidence_archive:
        raise ValidationError("No readiness evidence archive is attached.")
    from .pilot_read_only import is_external_read_only
    if not is_external_read_only():
        _decision(StagingReadinessDecision.DecisionType.EVIDENCE_ARCHIVE_DOWNLOADED, actor, readiness_pack=pack, new_status=pack.status)
    _audit("staging readiness evidence archive downloaded", pack, actor=actor, request=request)
    return pack.evidence_archive


def check_large_static_asset_decision(actor=None, decision=None, reason="", notes=""):
    if decision and decision not in LARGE_STATIC_DECISIONS:
        raise ValidationError(f"Decision must be one of: {', '.join(sorted(LARGE_STATIC_DECISIONS))}.")
    large_files = detect_large_static_files([LARGE_VIDEO_PATH])
    path = Path(settings.BASE_DIR) / LARGE_VIDEO_PATH
    blocker, _ = create_or_update_readiness_blocker(
        blocker_reference="FPF-READY-LARGE-LOGIN-VIDEO",
        source=StagingReadinessBlocker.Source.LARGE_STATIC_ASSET,
        title="Large login background video decision",
        description=f"{LARGE_VIDEO_PATH} exists={path.exists()} size={path.stat().st_size if path.exists() else 0} bytes.",
        severity=StagingReadinessBlocker.Severity.WARNING if large_files else StagingReadinessBlocker.Severity.INFO,
        remediation_plan="Record whether to keep in Git, compress later, move to Git LFS later, move to deployment storage later, or defer to external storage decision.",
        actor=actor,
        evidence_reference=f"pending; size={path.stat().st_size if path.exists() else 0}",
        notes=notes,
    )
    if decision:
        return resolve_readiness_blocker(
            blocker,
            actor,
            remediation_result=f"Large static asset decision recorded: {decision}. Milestone 28 does not compress, upload, remove, or enable Git LFS.",
            evidence_reference=f"decision={decision}; size={path.stat().st_size if path.exists() else 0}",
            notes=reason or notes,
        )
    return blocker


def get_staging_readiness_dashboard_summary():
    counts = _pack_counts()
    latest_pack = StagingReadinessPack.objects.first()
    latest_snapshot = SourceHandoffSnapshot.objects.first()
    latest_blocker = StagingReadinessBlocker.objects.filter(status__in=OPEN_BLOCKER_STATUSES).first()
    return {
        "latest_pack": latest_pack,
        "latest_source_snapshot": latest_snapshot,
        "open_critical_count": counts["open_critical"],
        "open_high_count": counts["open_high"],
        "accepted_risk_count": counts["accepted"],
        "open_total_count": counts["open_total"],
        "latest_open_blocker": latest_blocker,
        "large_static_asset_decision": _large_asset_decision_payload(),
        "readiness_gate": run_staging_readiness_gate(),
        "recommended_next_action": "Resolve critical staging readiness blockers." if counts["open_critical"] else "Generate and approve the readiness pack." if not latest_pack or latest_pack.status != StagingReadinessPack.Status.APPROVED else "Readiness pack approved for local staging handoff review.",
    }


def staging_readiness_status_context():
    summary = get_staging_readiness_dashboard_summary()
    return {
        "summary": summary,
        "latest_pack": summary["latest_pack"],
        "latest_source_snapshot": summary["latest_source_snapshot"],
        "open_blockers": StagingReadinessBlocker.objects.filter(status__in=OPEN_BLOCKER_STATUSES)[:100],
        "latest_decisions": StagingReadinessDecision.objects.select_related("actor", "blocker", "source_snapshot", "readiness_pack")[:100],
    }


def export_staging_readiness_report(report_type="blockers", actor=None):
    if not can_view_staging_readiness(actor):
        raise PermissionDenied("You do not have permission to export staging readiness reports.")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="staging-readiness-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "open-critical":
        writer.writerow(["reference", "source", "title", "severity", "status", "remediation", "evidence"])
        for blocker in StagingReadinessBlocker.objects.filter(status__in=OPEN_BLOCKER_STATUSES, severity=StagingReadinessBlocker.Severity.CRITICAL)[:2000]:
            writer.writerow([blocker.blocker_reference, blocker.source, blocker.title, blocker.severity, blocker.status, blocker.remediation_plan, blocker.evidence_reference])
    elif report_type == "accepted-risks":
        writer.writerow(["reference", "source", "title", "reason", "accepted_by", "accepted_at", "expires_at"])
        for blocker in StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK).select_related("accepted_by")[:2000]:
            writer.writerow([blocker.blocker_reference, blocker.source, blocker.title, blocker.accepted_risk_reason, blocker.accepted_by.email if blocker.accepted_by else "", blocker.accepted_at, blocker.expires_at])
    elif report_type == "source-snapshots":
        writer.writerow(["reference", "status", "branch", "commit", "github_remote", "working_tree_clean", "forbidden_count", "large_count", "created_at"])
        for snapshot in SourceHandoffSnapshot.objects.all()[:2000]:
            writer.writerow([snapshot.snapshot_reference, snapshot.status, snapshot.branch_name, snapshot.commit_hash, snapshot.github_remote_detected, snapshot.working_tree_clean, snapshot.forbidden_tracked_files_count, snapshot.large_static_files_count, snapshot.created_at])
    elif report_type == "large-static-asset":
        writer.writerow(["metric", "value"])
        for key, value in _large_asset_decision_payload().items():
            writer.writerow([key, value])
    elif report_type == "packs":
        writer.writerow(["reference", "title", "status", "critical", "high", "accepted", "archive", "generated_at", "approved_at"])
        for pack in StagingReadinessPack.objects.all()[:2000]:
            writer.writerow([pack.pack_reference, pack.title, pack.status, pack.open_critical_count, pack.open_high_count, pack.accepted_risk_count, pack.evidence_archive_filename, pack.generated_at, pack.approved_at])
    elif report_type == "decisions":
        writer.writerow(["date", "type", "actor", "blocker", "snapshot", "pack", "previous", "new", "reason", "notes"])
        for decision in StagingReadinessDecision.objects.select_related("actor", "blocker", "source_snapshot", "readiness_pack")[:5000]:
            writer.writerow([
                decision.decision_date,
                decision.decision_type,
                decision.actor.email if decision.actor else "",
                decision.blocker.blocker_reference if decision.blocker else "",
                decision.source_snapshot.snapshot_reference if decision.source_snapshot else "",
                decision.readiness_pack.pack_reference if decision.readiness_pack else "",
                decision.previous_status,
                decision.new_status,
                decision.reason,
                decision.notes,
            ])
    else:
        writer.writerow(["reference", "source", "title", "severity", "status", "remediation", "evidence", "created_at"])
        for blocker in StagingReadinessBlocker.objects.all()[:5000]:
            writer.writerow([blocker.blocker_reference, blocker.source, blocker.title, blocker.severity, blocker.status, blocker.remediation_plan, blocker.evidence_reference, blocker.created_at])
    target = StagingReadinessPack.objects.first() or StagingReadinessBlocker.objects.first() or Fund.objects.first()
    if target:
        _audit("staging readiness report exported", target, actor=actor, after_state={"report_type": report_type})
    return response
