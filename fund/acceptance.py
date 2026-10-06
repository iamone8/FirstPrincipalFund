import csv
import hashlib
import logging
from datetime import date
from io import StringIO
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.test import Client
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import MemberProfile, Role
from .models import (
    AcceptanceTestCase,
    AcceptanceTestDecision,
    AcceptanceTestEvidence,
    AcceptanceTestPack,
    AcceptanceTestRun,
    AuditLog,
    CleanPilotDatasetRun,
    Currency,
    Fund,
    LedgerTransaction,
    MemberAccount,
    NotificationEventLog,
    NotificationMessage,
    OperationalSignoffChecklist,
    RemediationPlan,
    RoutePermissionCheckRun,
)
from .services import (
    create_contribution_transaction,
    ensure_member_account,
    is_auditor,
    is_founder_admin,
    is_secretary,
    is_treasurer,
    write_audit_log,
)


ACCEPTANCE_STAFF_ROLES = {"Founder Admin", "Treasurer", "Secretary", "Auditor"}
ACCEPTANCE_MANAGER_ROLES = {"Founder Admin", "Treasurer", "Secretary"}
PILOT_PASSWORD_NOTICE = "Seeded users use unusable random passwords. Set passwords or send reset links locally."


def acceptance_reference(prefix):
    return f"{prefix}-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def _actor(actor):
    return actor if getattr(actor, "is_authenticated", False) else None


def user_role_name(user):
    try:
        return user.profile.role.name
    except Exception:
        return "Founder Admin" if getattr(user, "is_superuser", False) else ""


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


def _decision(decision_type, actor=None, *, pack=None, case=None, evidence=None, run=None, previous_status="", new_status="", reason="", notes=""):
    return AcceptanceTestDecision.objects.create(
        acceptance_pack=pack,
        test_case=case,
        evidence=evidence,
        test_run=run,
        decision_type=decision_type,
        actor=_actor(actor),
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
    )


def _first_user_for_role(role_name):
    if not role_name:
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

        recipient_user = recipient_user or _first_user_for_role("Founder Admin")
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
                event_reference=acceptance_reference("FPF-NOTIF-EVT"),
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


def can_view_acceptance(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_manage_acceptance(user):
    return bool(getattr(user, "is_authenticated", False) and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user)) and not is_auditor(user))


def can_archive_acceptance_pack(user):
    return is_founder_admin(user)


def can_verify_acceptance_evidence(user):
    return can_manage_acceptance(user)


def can_download_acceptance_evidence(user, evidence=None):
    return can_view_acceptance(user)


def _hash_file(file_obj):
    if not file_obj:
        return ""
    position = file_obj.tell() if hasattr(file_obj, "tell") else None
    if hasattr(file_obj, "seek"):
        file_obj.seek(0)
    digest = hashlib.sha256()
    for chunk in file_obj.chunks() if hasattr(file_obj, "chunks") else iter(lambda: file_obj.read(8192), b""):
        if not chunk:
            break
        digest.update(chunk)
    if position is not None and hasattr(file_obj, "seek"):
        file_obj.seek(position)
    return digest.hexdigest()


@transaction.atomic
def create_acceptance_pack(actor, data):
    if not can_manage_acceptance(actor):
        raise PermissionDenied("You do not have permission to create acceptance packs.")
    pack = AcceptanceTestPack.objects.create(
        pack_reference=acceptance_reference("FPF-ACPT-PACK"),
        fund=data.get("fund"),
        title=data["title"],
        description=data.get("description", ""),
        status=data.get("status") or AcceptanceTestPack.Status.DRAFT,
        pack_type=data.get("pack_type") or AcceptanceTestPack.PackType.CUSTOM,
        created_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    _decision(AcceptanceTestDecision.DecisionType.PACK_CREATED, actor, pack=pack, new_status=pack.status)
    _audit("acceptance pack created", pack, actor=actor)
    return pack


@transaction.atomic
def start_acceptance_pack(pack, actor):
    if not can_manage_acceptance(actor):
        raise PermissionDenied("You do not have permission to start acceptance packs.")
    pack = AcceptanceTestPack.objects.select_for_update().get(pk=pack.pk)
    previous = pack.status
    pack.status = AcceptanceTestPack.Status.IN_PROGRESS
    pack.save(update_fields=["status", "updated_at"])
    run = AcceptanceTestRun.objects.create(
        run_reference=acceptance_reference("FPF-ACPT-RUN"),
        acceptance_pack=pack,
        status=AcceptanceTestRun.Status.RUNNING,
        started_by=_actor(actor),
        total_cases=pack.test_cases.count(),
    )
    _decision(AcceptanceTestDecision.DecisionType.PACK_STARTED, actor, pack=pack, run=run, previous_status=previous, new_status=pack.status)
    _decision(AcceptanceTestDecision.DecisionType.RUN_STARTED, actor, pack=pack, run=run, new_status=run.status)
    _audit("acceptance pack started", pack, actor=actor, before_state={"status": previous})
    return run


@transaction.atomic
def archive_acceptance_pack(pack, actor, reason=""):
    if not can_archive_acceptance_pack(actor):
        raise PermissionDenied("Only Founder Admin can archive acceptance packs.")
    if not reason.strip():
        raise ValidationError("A reason is required to archive an acceptance pack.")
    pack = AcceptanceTestPack.objects.select_for_update().get(pk=pack.pk)
    previous = pack.status
    pack.status = AcceptanceTestPack.Status.ARCHIVED
    pack.notes = "\n".join(filter(None, [pack.notes, f"Archived: {reason}"]))
    pack.save(update_fields=["status", "notes", "updated_at"])
    _decision(AcceptanceTestDecision.DecisionType.PACK_ARCHIVED, actor, pack=pack, previous_status=previous, new_status=pack.status, reason=reason)
    _audit("acceptance pack archived", pack, actor=actor, reason=reason, before_state={"status": previous})
    return pack


def refresh_acceptance_pack_status(pack, actor=None):
    statuses = list(pack.test_cases.values_list("status", flat=True))
    if not statuses:
        return pack
    previous = pack.status
    if any(status in {AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED} for status in statuses):
        pack.status = AcceptanceTestPack.Status.FAILED
    elif all(status in {AcceptanceTestCase.Status.PASSED, AcceptanceTestCase.Status.SKIPPED} for status in statuses):
        pack.status = AcceptanceTestPack.Status.PASSED
    elif any(status != AcceptanceTestCase.Status.NOT_STARTED for status in statuses):
        pack.status = AcceptanceTestPack.Status.IN_PROGRESS
    elif pack.status == AcceptanceTestPack.Status.DRAFT:
        pack.status = AcceptanceTestPack.Status.READY
    if pack.status != previous:
        pack.save(update_fields=["status", "updated_at"])
        if pack.status == AcceptanceTestPack.Status.FAILED:
            _safe_notification(
                "acceptance_pack_failed",
                actor=actor,
                related_object=pack,
                context={"pack_reference": pack.pack_reference, "title": pack.title, "acceptance_url": "/acceptance/"},
            )
        if pack.status == AcceptanceTestPack.Status.PASSED:
            _safe_notification(
                "acceptance_pack_passed",
                actor=actor,
                related_object=pack,
                context={"pack_reference": pack.pack_reference, "title": pack.title, "acceptance_url": "/acceptance/"},
            )
    return pack


@transaction.atomic
def update_acceptance_case_status(test_case, actor, status, reason="", notes=""):
    if not can_manage_acceptance(actor):
        raise PermissionDenied("You do not have permission to update acceptance cases.")
    if status in {AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED} and not (reason or notes).strip():
        raise ValidationError("A reason or note is required for failed or blocked acceptance cases.")
    test_case = AcceptanceTestCase.objects.select_for_update().select_related("acceptance_pack").get(pk=test_case.pk)
    previous = test_case.status
    test_case.status = status
    test_case.completed_by = _actor(actor) if status in {AcceptanceTestCase.Status.PASSED, AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED, AcceptanceTestCase.Status.SKIPPED} else None
    test_case.completed_at = timezone.now() if test_case.completed_by else None
    test_case.failure_notes = reason or notes or ""
    test_case.save(update_fields=["status", "completed_by", "completed_at", "failure_notes", "updated_at"])
    decision_type = {
        AcceptanceTestCase.Status.PASSED: AcceptanceTestDecision.DecisionType.CASE_PASSED,
        AcceptanceTestCase.Status.FAILED: AcceptanceTestDecision.DecisionType.CASE_FAILED,
        AcceptanceTestCase.Status.BLOCKED: AcceptanceTestDecision.DecisionType.CASE_BLOCKED,
        AcceptanceTestCase.Status.SKIPPED: AcceptanceTestDecision.DecisionType.CASE_SKIPPED,
    }[status]
    _decision(decision_type, actor, pack=test_case.acceptance_pack, case=test_case, previous_status=previous, new_status=status, reason=reason, notes=notes)
    _audit("acceptance case status updated", test_case, actor=actor, reason=reason or notes, before_state={"status": previous})
    if status == AcceptanceTestCase.Status.FAILED and test_case.severity == AcceptanceTestCase.Severity.CRITICAL:
        _safe_notification(
            "critical_acceptance_case_failed",
            actor=actor,
            related_object=test_case,
            context={"test_reference": test_case.test_reference, "title": test_case.title, "acceptance_url": "/acceptance/"},
            priority=NotificationMessage.Priority.URGENT,
        )
    refresh_acceptance_pack_status(test_case.acceptance_pack, actor=actor)
    return test_case


@transaction.atomic
def upload_acceptance_evidence(test_case, actor, *, file=None, evidence_type=None, notes=""):
    if not can_manage_acceptance(actor):
        raise PermissionDenied("You do not have permission to upload acceptance evidence.")
    evidence = AcceptanceTestEvidence.objects.create(
        evidence_reference=acceptance_reference("FPF-ACPT-EVD"),
        test_case=test_case,
        evidence_type=evidence_type or AcceptanceTestEvidence.EvidenceType.OTHER,
        file=file,
        file_hash=_hash_file(file) if file else "",
        notes=notes or "",
        uploaded_by=_actor(actor),
    )
    _decision(AcceptanceTestDecision.DecisionType.EVIDENCE_UPLOADED, actor, pack=test_case.acceptance_pack, case=test_case, evidence=evidence, new_status=evidence.verification_status)
    _audit("acceptance evidence uploaded", evidence, actor=actor)
    return evidence


@transaction.atomic
def verify_acceptance_evidence(evidence, actor, reason=""):
    if not can_verify_acceptance_evidence(actor):
        raise PermissionDenied("You do not have permission to verify acceptance evidence.")
    evidence = AcceptanceTestEvidence.objects.select_for_update().select_related("test_case__acceptance_pack").get(pk=evidence.pk)
    previous = evidence.verification_status
    evidence.verification_status = AcceptanceTestEvidence.VerificationStatus.VERIFIED
    evidence.verified_by = _actor(actor)
    evidence.verified_at = timezone.now()
    evidence.save(update_fields=["verification_status", "verified_by", "verified_at"])
    _decision(AcceptanceTestDecision.DecisionType.EVIDENCE_VERIFIED, actor, pack=evidence.test_case.acceptance_pack, case=evidence.test_case, evidence=evidence, previous_status=previous, new_status=evidence.verification_status, reason=reason)
    _audit("acceptance evidence verified", evidence, actor=actor, reason=reason, before_state={"verification_status": previous})
    return evidence


@transaction.atomic
def reject_acceptance_evidence(evidence, actor, reason):
    if not can_verify_acceptance_evidence(actor):
        raise PermissionDenied("You do not have permission to reject acceptance evidence.")
    if not reason.strip():
        raise ValidationError("A rejection reason is required.")
    evidence = AcceptanceTestEvidence.objects.select_for_update().select_related("test_case__acceptance_pack").get(pk=evidence.pk)
    previous = evidence.verification_status
    evidence.verification_status = AcceptanceTestEvidence.VerificationStatus.REJECTED
    evidence.verified_by = _actor(actor)
    evidence.verified_at = timezone.now()
    evidence.save(update_fields=["verification_status", "verified_by", "verified_at"])
    _decision(AcceptanceTestDecision.DecisionType.EVIDENCE_REJECTED, actor, pack=evidence.test_case.acceptance_pack, case=evidence.test_case, evidence=evidence, previous_status=previous, new_status=evidence.verification_status, reason=reason)
    _audit("acceptance evidence rejected", evidence, actor=actor, reason=reason, before_state={"verification_status": previous})
    return evidence


def protected_acceptance_evidence_download(evidence, actor, request=None):
    if not can_download_acceptance_evidence(actor, evidence=evidence):
        _audit("denied acceptance evidence download", evidence, actor=actor, request=request)
        raise PermissionDenied("You do not have permission to download acceptance evidence.")
    _audit("acceptance evidence downloaded", evidence, actor=actor, request=request)
    if not evidence.file:
        raise ValidationError("No evidence file is attached.")
    return evidence.file


def complete_acceptance_run(run, actor=None):
    run = AcceptanceTestRun.objects.select_for_update().select_related("acceptance_pack").get(pk=run.pk)
    pack = run.acceptance_pack
    cases = pack.test_cases.all()
    run.total_cases = cases.count()
    run.passed_cases = cases.filter(status=AcceptanceTestCase.Status.PASSED).count()
    run.failed_cases = cases.filter(status=AcceptanceTestCase.Status.FAILED).count()
    run.blocked_cases = cases.filter(status=AcceptanceTestCase.Status.BLOCKED).count()
    run.skipped_cases = cases.filter(status=AcceptanceTestCase.Status.SKIPPED).count()
    run.completed_at = timezone.now()
    run.status = AcceptanceTestRun.Status.COMPLETED_WITH_FAILURES if run.failed_cases or run.blocked_cases else AcceptanceTestRun.Status.COMPLETED
    run.summary = f"Passed {run.passed_cases}, failed {run.failed_cases}, blocked {run.blocked_cases}, skipped {run.skipped_cases} of {run.total_cases}."
    run.save(update_fields=["total_cases", "passed_cases", "failed_cases", "blocked_cases", "skipped_cases", "completed_at", "status", "summary", "updated_at"])
    _decision(AcceptanceTestDecision.DecisionType.RUN_COMPLETED, actor, pack=pack, run=run, new_status=run.status, notes=run.summary)
    _audit("acceptance run completed", run, actor=actor, after_state={"status": run.status, "summary": run.summary})
    return run


SEEDED_ACCEPTANCE_PACKS = [
    (
        "Founder Admin Acceptance Pack",
        AcceptanceTestPack.PackType.FOUNDER_ADMIN,
        "Founder Admin acceptance checks for local pilot readiness.",
        [
            ("Login as Founder Admin", "security", "Founder Admin", "Founder Admin can log in and reach the dashboard.", "/dashboard/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Dashboard loads", "dashboard", "Founder Admin", "Dashboard cards render without server errors.", "/dashboard/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Ledger loads", "ledger", "Founder Admin", "Ledger register loads and shows transaction columns.", "/ledger/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Contribution workflow visible", "contributions", "Founder Admin", "Contribution schedules page loads.", "/contributions/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Monthly close workflow visible", "monthly_close", "Founder Admin", "Monthly close register loads.", "/monthly-close/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Statement workflow visible", "statements", "Founder Admin", "Statements page loads.", "/statements/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Withdrawal workflow visible", "withdrawals", "Founder Admin", "Withdrawals page loads.", "/withdrawals/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Investment workflow visible", "investments", "Founder Admin", "Investments page loads.", "/investments/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Loan workflow visible", "loans", "Founder Admin", "Loans page loads.", "/loans/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Distribution workflow visible", "distributions", "Founder Admin", "Distributions page loads.", "/distributions/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Reporting workflow visible", "reporting", "Founder Admin", "Reporting dashboard loads.", "/reporting/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Integrity Center visible", "integrity", "Founder Admin", "Integrity dashboard loads.", "/integrity/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Remediation sign-off visible", "remediation", "Founder Admin", "Remediation dashboard loads.", "/remediation/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Security settings visible", "security", "Founder Admin", "Security dashboard loads.", "/security/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Operations backup visible", "operations", "Founder Admin", "Operations dashboard loads.", "/operations/", "", AcceptanceTestCase.Severity.HIGH, False),
        ],
    ),
    (
        "Treasurer Acceptance Pack",
        AcceptanceTestPack.PackType.TREASURER,
        "Treasurer finance workflow and limitation checks.",
        [
            ("Finance dashboard access", "dashboard", "Treasurer", "Treasurer dashboard loads.", "/dashboard/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Contribution records access", "contributions", "Treasurer", "Treasurer can access contribution records.", "/contributions/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Bank reconciliation access", "bank", "Treasurer", "Treasurer can access bank reconciliation.", "/bank/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Monthly close support", "monthly_close", "Treasurer", "Treasurer can support monthly close screens.", "/monthly-close/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Loan support according to permissions", "loans", "Treasurer", "Loan screens respect Treasurer permissions.", "/loans/", "", AcceptanceTestCase.Severity.WARNING, False),
            ("Distribution evidence support", "distributions", "Treasurer", "Distribution workflow respects Treasurer permissions.", "/distributions/", "", AcceptanceTestCase.Severity.WARNING, False),
            ("Reports access", "reporting", "Treasurer", "Reporting pages follow Treasurer policy.", "/reporting/", "", AcceptanceTestCase.Severity.WARNING, False),
            ("Founder Admin-only action blocked", "permissions", "Treasurer", "Treasurer cannot edit Founder Admin-only settings.", "/remediation/policy/", "", AcceptanceTestCase.Severity.CRITICAL, True),
        ],
    ),
    (
        "Auditor Acceptance Pack",
        AcceptanceTestPack.PackType.AUDITOR,
        "Auditor read-only access checks.",
        [
            ("Read-only dashboard", "dashboard", "Auditor", "Auditor dashboard loads.", "/dashboard/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Ledger read-only", "ledger", "Auditor", "Auditor can view ledger but not mutate records.", "/ledger/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Audit reports", "audit", "Auditor", "Audit log page loads.", "/audit-log/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Integrity read-only", "integrity", "Auditor", "Integrity Center loads read-only.", "/integrity/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Remediation read-only", "remediation", "Auditor", "Remediation Center loads read-only.", "/remediation/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Export packs according to policy", "reporting", "Auditor", "Export pack register follows policy.", "/reporting/export-packs/", "", AcceptanceTestCase.Severity.WARNING, False),
            ("Cannot mutate financial records", "permissions", "Auditor", "Auditor mutation attempts are blocked.", "/ledger/new/", "", AcceptanceTestCase.Severity.CRITICAL, True),
        ],
    ),
    (
        "Member Acceptance Pack",
        AcceptanceTestPack.PackType.MEMBER,
        "Member-only visibility and privacy checks.",
        [
            ("Member login", "security", "Founder Member", "Member can log in.", "/dashboard/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Member dashboard", "dashboard", "Founder Member", "Member dashboard loads.", "/dashboard/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Own profile/account", "members", "Founder Member", "Member can see own account.", "/member-accounts/me/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Own contributions", "contributions", "Founder Member", "Member contributions page loads.", "/my/contributions/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Own statements", "statements", "Founder Member", "Member statements page loads.", "/my/statements/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Own withdrawals", "withdrawals", "Founder Member", "Member withdrawals page loads.", "/my/withdrawals/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Own loans", "loans", "Founder Member", "Member loans page loads.", "/my/loans/", "", AcceptanceTestCase.Severity.WARNING, False),
            ("Own distributions", "distributions", "Founder Member", "Member distributions page loads.", "/my/distributions/", "", AcceptanceTestCase.Severity.WARNING, False),
            ("Own annual summaries", "reporting", "Founder Member", "Member annual summaries page loads.", "/reporting/my/summaries/", "", AcceptanceTestCase.Severity.WARNING, False),
            ("No internal acceptance access", "permissions", "Founder Member", "Acceptance Center is blocked for ordinary members.", "/acceptance/", "", AcceptanceTestCase.Severity.CRITICAL, True),
            ("No internal admin pages", "permissions", "Founder Member", "Operations page is blocked for ordinary members.", "/operations/", "", AcceptanceTestCase.Severity.CRITICAL, True),
        ],
    ),
    (
        "End-to-End Operational Acceptance Pack",
        AcceptanceTestPack.PackType.END_TO_END,
        "Local pilot readiness command and route matrix checks.",
        [
            ("Seed clean pilot dataset", "operations", "Founder Admin", "Clean pilot dataset command completes safely.", "", "python manage.py seed_clean_pilot_dataset --fund \"First Principal Fund\"", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Run checks", "integrity", "Founder Admin", "Integrity and remediation checks can be reviewed.", "/integrity/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Resolve or accept demo blockers", "remediation", "Founder Admin", "Demo blockers are resolved or accepted through controlled workflows.", "/remediation/", "", AcceptanceTestCase.Severity.HIGH, True),
            ("Run readiness gate", "remediation", "Founder Admin", "Pre-live readiness gate can run.", "", "python manage.py run_pre_live_readiness_gate", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Generate reporting pack", "reporting", "Founder Admin", "Reporting export workflow remains available.", "/reporting/export-packs/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Verify route matrix", "acceptance", "Founder Admin", "Route permission check completes.", "", "python manage.py route_permission_check --fail-on-error", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Confirm no critical broken pages", "acceptance", "Founder Admin", "Route matrix has no unexpected 500 errors.", "/acceptance/reports/", "", AcceptanceTestCase.Severity.CRITICAL, True),
        ],
    ),
    (
        "Milestone 25a UI Polish Acceptance Pack",
        AcceptanceTestPack.PackType.CUSTOM,
        "UI/UX refinement, search, settings, NAV chart, and route regression checks.",
        [
            ("Login text removed", "login", "Founder Admin", "Obsolete no-public-registration text is absent.", "/accounts/login/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Login card opacity", "login", "Founder Admin", "Login card opacity is 0.9.", "/accounts/login/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Login panel colour", "login", "Founder Admin", "Auth panel fallback uses #7D77F5.", "/accounts/login/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Login background video present", "login", "Founder Admin", "Local static login background video is rendered.", "/accounts/login/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Login video local and accessible", "login", "Founder Admin", "Video is muted, autoplaying, looping, playsinline, and locally served.", "/accounts/login/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Reduced motion fallback", "login", "Founder Admin", "Reduced-motion CSS fallback exists.", "/accounts/login/", "", AcceptanceTestCase.Severity.WARNING, False),
            ("Sidebar logo and FPFund text", "navigation", "Founder Admin", "Sidebar shows local logo and FPFund text.", "/dashboard/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Sidebar colour and active state", "navigation", "Founder Admin", "Sidebar remains #7D77F5 and active item remains white.", "/dashboard/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Clickable metric cards", "dashboard", "Founder Admin", "Representative metric cards link to source pages.", "/dashboard/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Floating Home button", "navigation", "Founder Admin", "Internal pages show a Home button linking to /dashboard/.", "/ledger/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Fund NAV actual data", "dashboard", "Founder Admin", "Fund NAV chart uses closed MonthlyValuation data or a clear empty state.", "/dashboard/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Search functionality", "search", "Founder Admin", "Header search and /search/ return permission-aware results.", "/search/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Permission-aware navigation", "navigation", "Founder Member", "Member sidebar hides staff-only modules.", "/dashboard/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Settings theme change", "settings", "Founder Admin", "User can persist Light/Dark/System theme preference.", "/modules/settings/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Ledger remains fixed", "ledger", "Founder Admin", "Ledger route returns 200.", "/ledger/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Phase1 remains deprecated", "navigation", "Founder Admin", "/phase1/ returns 410 Gone.", "/phase1/", "", AcceptanceTestCase.Severity.CRITICAL, False),
        ],
    ),
    (
        "Milestone 26 Production Deployment Hardening Acceptance Pack",
        AcceptanceTestPack.PackType.CUSTOM,
        "Production settings, preflight, healthcheck, protected media, SMTP, Docker, and access-control readiness checks.",
        [
            ("Production settings check command", "deployment", "Founder Admin", "production_settings_check command validates settings with redacted output.", "", "python manage.py production_settings_check", AcceptanceTestCase.Severity.CRITICAL, True),
            ("DEBUG false readiness", "deployment", "Founder Admin", "Production settings enforce DEBUG=False.", "", "DJANGO_SETTINGS_MODULE=first_principal_fund.settings_prod python manage.py check", AcceptanceTestCase.Severity.CRITICAL, True),
            ("SECRET_KEY env only", "deployment", "Founder Admin", "Production SECRET_KEY comes from environment and is not committed.", "", "python manage.py production_settings_check --format json", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Secure cookies", "security", "Founder Admin", "Production secure cookie settings are validated.", "", "python manage.py production_settings_check", AcceptanceTestCase.Severity.CRITICAL, True),
            ("2FA bypass disabled", "security", "Founder Admin", "Production 2FA development bypass is disabled.", "", "python manage.py production_settings_check", AcceptanceTestCase.Severity.CRITICAL, True),
            ("SMTP readiness", "email", "Founder Admin", "SMTP readiness validates config without sending by default.", "", "python manage.py email_preflight", AcceptanceTestCase.Severity.HIGH, True),
            ("Protected media check", "media", "Founder Admin", "Protected media paths and route-only downloads are validated.", "", "python manage.py protected_media_check", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Health endpoint", "healthcheck", "Founder Admin", "/health/ returns safe JSON.", "/health/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Production Docker Compose", "deployment", "Founder Admin", "docker-compose.prod.yml is checked for production-safe defaults.", "", "python manage.py production_preflight", AcceptanceTestCase.Severity.HIGH, True),
            ("Backup restore script readiness", "backup", "Founder Admin", "Backup and restore dry-run scripts exist and are documented.", "", "python manage.py protected_media_check", AcceptanceTestCase.Severity.HIGH, True),
            ("Admin URL hardening warning", "admin", "Founder Admin", "Default admin path produces a production readiness warning.", "", "python manage.py production_settings_check", AcceptanceTestCase.Severity.WARNING, True),
            ("Deployment dashboard access", "deployment", "Founder Admin", "Founder Admin can view Deployment Hardening Center.", "/deployment-hardening/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Member blocked from deployment dashboard", "permissions", "Founder Member", "Founder Member cannot view Deployment Hardening Center.", "/deployment-hardening/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Auditor read-only hardening access", "permissions", "Auditor", "Auditor can view but not mutate deployment hardening records.", "/deployment-hardening/", "", AcceptanceTestCase.Severity.HIGH, False),
        ],
    ),
    (
        "Milestone 27 Staging Deployment Dry Run Acceptance Pack",
        AcceptanceTestPack.PackType.CUSTOM,
        "GitHub source handoff, staging dry-run, evidence archive, and route-access readiness checks.",
        [
            ("GitHub source handoff check", "staging", "Founder Admin", "git_source_handoff_check reports readiness without internet access.", "", "python manage.py git_source_handoff_check", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Forbidden tracked files detection", "staging", "Founder Admin", "Forbidden tracked files are detected if present.", "", "python manage.py git_source_handoff_check --format json", AcceptanceTestCase.Severity.CRITICAL, True),
            (".sqlite_deps exclusion", "staging", "Founder Admin", ".sqlite_deps is forbidden if tracked and excluded by ignore files.", "", "python manage.py git_source_handoff_check", AcceptanceTestCase.Severity.HIGH, True),
            (".env exclusion", "staging", "Founder Admin", ".env is forbidden if tracked and examples are allowed.", "", "python manage.py git_source_handoff_check", AcceptanceTestCase.Severity.CRITICAL, True),
            (".gitignore validation", "staging", "Founder Admin", ".gitignore exists and excludes runtime files.", "", "python manage.py git_source_handoff_check", AcceptanceTestCase.Severity.HIGH, True),
            (".dockerignore validation", "staging", "Founder Admin", ".dockerignore exists and excludes runtime files.", "", "python manage.py git_source_handoff_check", AcceptanceTestCase.Severity.HIGH, True),
            (".env.staging.example validation", "staging", "Founder Admin", "Staging env template uses placeholders only.", "", "python manage.py staging_env_template_check", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Production settings import with dummy env", "staging", "Founder Admin", "Production settings import under safe dummy staging env.", "", "python manage.py staging_deployment_dry_run --profile \"Local Staging Dry Run\"", AcceptanceTestCase.Severity.CRITICAL, True),
            ("docker-compose.prod.yml staging readiness", "staging", "Founder Admin", "Production compose readiness is checked without deployment.", "", "python manage.py staging_deployment_dry_run --profile \"Local Staging Dry Run\"", AcceptanceTestCase.Severity.HIGH, True),
            ("collectstatic staging readiness", "staging", "Founder Admin", "collectstatic dry-run and local static assets are checked.", "", "python manage.py staging_deployment_dry_run --profile \"Local Staging Dry Run\"", AcceptanceTestCase.Severity.HIGH, True),
            ("Protected media staging readiness", "staging", "Founder Admin", "Protected media download routes remain controlled.", "", "python manage.py staging_deployment_dry_run --profile \"Local Staging Dry Run\"", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Backup restore dry-run plan", "staging", "Founder Admin", "Backup/restore scripts are checked without destructive restore.", "", "python manage.py staging_deployment_dry_run --profile \"Local Staging Dry Run\"", AcceptanceTestCase.Severity.HIGH, True),
            ("Reverse proxy example validation", "staging", "Founder Admin", "Reverse proxy examples and proxy headers are documented.", "", "python manage.py staging_deployment_dry_run --profile \"Local Staging Dry Run\"", AcceptanceTestCase.Severity.WARNING, True),
            ("Staging deployment dashboard access", "staging", "Founder Admin", "Founder Admin can view Staging Deployment Center.", "/staging-deployment/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Member blocked from staging deployment pages", "permissions", "Founder Member", "Founder Member cannot view Staging Deployment Center.", "/staging-deployment/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Auditor read-only staging access", "permissions", "Auditor", "Auditor can view staging records but not mutate them.", "/staging-deployment/", "", AcceptanceTestCase.Severity.HIGH, False),
            ("Staging evidence archive generated", "staging", "Founder Admin", "Staging evidence archive can be generated as a protected artifact.", "", "python manage.py staging_deployment_dry_run --profile \"Local Staging Dry Run\" --generate-archive", AcceptanceTestCase.Severity.HIGH, True),
        ],
    ),
    (
        "Milestone 28 Staging Readiness Acceptance Pack",
        AcceptanceTestPack.PackType.CUSTOM,
        "Staging readiness blocker resolution, clean source handoff, large asset decision, protected readiness pack, and route-access checks.",
        [
            ("Staging Readiness Center visible", "staging_readiness", "Founder Admin", "Founder Admin can view Staging Readiness Center.", "/staging-readiness/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Readiness blocker scan", "staging_readiness", "Founder Admin", "Readiness blocker scan completes without mutating financial source data.", "", "python manage.py staging_readiness_scan --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Source handoff snapshot", "staging_readiness", "Founder Admin", "Source handoff snapshot can be created and reports forbidden tracked files.", "", "python manage.py source_handoff_snapshot --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Large login video decision", "staging_readiness", "Founder Admin", "Large static asset decision is recorded explicitly without compression/upload/removal.", "", "python manage.py large_static_asset_decision --decision keep_in_git --format text", AcceptanceTestCase.Severity.HIGH, True),
            ("Readiness pack archive", "staging_readiness", "Founder Admin", "Protected readiness archive can be generated.", "", "python manage.py generate_staging_readiness_pack --generate-archive --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Readiness gate", "staging_readiness", "Founder Admin", "Readiness gate reports open blockers and can fail on critical.", "", "python manage.py staging_readiness_gate --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Member blocked from staging readiness pages", "permissions", "Founder Member", "Founder Member cannot view Staging Readiness Center.", "/staging-readiness/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Auditor read-only staging readiness access", "permissions", "Auditor", "Auditor can view but not mutate staging readiness records.", "/staging-readiness/", "", AcceptanceTestCase.Severity.HIGH, False),
        ],
    ),
    (
        "Milestone 29 Readiness Closure Acceptance Pack",
        AcceptanceTestPack.PackType.CUSTOM,
        "Critical readiness blocker closure, accepted risk expiry, protected evidence archive, and internal staging go/no-go checks.",
        [
            ("Readiness closure dashboard visible", "readiness_closure", "Founder Admin", "Founder Admin can view Readiness Closure Center.", "/readiness-closure/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Readiness blocker detail report", "readiness_closure", "Founder Admin", "Blocker detail report classifies current open blockers.", "", "python manage.py readiness_blocker_detail --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Closure plan creation", "readiness_closure", "Founder Admin", "Closure plan can be created from current blockers.", "", "python manage.py create_readiness_closure_plan --seed-items --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Closure plan execution", "readiness_closure", "Founder Admin", "Conservative execution records evidence and accepted risks only when explicitly allowed.", "", "python manage.py execute_readiness_closure_plan --plan PLAN --auto-accept-local-only --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Readiness gate rerun", "readiness_closure", "Founder Admin", "Readiness gate can be rerun and readiness pack regenerated.", "", "python manage.py rerun_readiness_gate --generate-pack --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Readiness go/no-go approval", "readiness_closure", "Founder Admin", "Internal readiness go/no-go can be created without deploying.", "", "python manage.py create_readiness_go_no_go --scope staging_readiness_only --conditional --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Member blocked from readiness closure pages", "permissions", "Founder Member", "Founder Member cannot view Readiness Closure Center.", "/readiness-closure/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Auditor read-only readiness closure access", "permissions", "Auditor", "Auditor can view readiness closure records but cannot mutate them.", "/readiness-closure/", "", AcceptanceTestCase.Severity.HIGH, False),
        ],
    ),
    (
        "Milestone 30 Real Staging VPS Activation Acceptance Pack",
        AcceptanceTestPack.PackType.CUSTOM,
        "Plan-only/local staging VPS rehearsal, remote preflight, smoke tests, backup/restore drill, protected evidence archive, and staging approval checks.",
        [
            ("Staging Activation Center visible", "staging_activation", "Founder Admin", "Founder Admin can view Staging Activation Center.", "/staging-activation/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Staging server profile command", "staging_activation", "Founder Admin", "Profile can be created with placeholders and no secrets.", "", "python manage.py create_staging_server_profile --name \"Local VPS Rehearsal\" --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Staging deployment rehearsal command", "staging_activation", "Founder Admin", "Plan-only rehearsal runs without deploying.", "", "python manage.py staging_deployment_rehearsal --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Remote preflight command", "staging_activation", "Founder Admin", "Remote preflight remains plan-only unless explicitly executed.", "", "python manage.py staging_remote_preflight --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Smoke test command", "staging_activation", "Founder Admin", "Staging smoke test command validates configured URLs.", "", "python manage.py staging_smoke_test --format text", AcceptanceTestCase.Severity.HIGH, True),
            ("Backup restore drill command", "staging_activation", "Founder Admin", "Backup/restore drill is non-destructive.", "", "python manage.py staging_backup_restore_drill --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Evidence archive command", "staging_activation", "Founder Admin", "Protected staging activation evidence archive is generated without secrets.", "", "python manage.py generate_staging_activation_archive --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Staging activation approval command", "staging_activation", "Founder Admin", "Internal staging approval records go/no-go without deploying or enabling external users.", "", "python manage.py create_staging_activation_approval --conditional --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Member blocked from staging activation pages", "permissions", "Founder Member", "Founder Member cannot view Staging Activation Center.", "/staging-activation/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Auditor read-only staging activation access", "permissions", "Auditor", "Auditor can view but not mutate staging activation records.", "/staging-activation/", "", AcceptanceTestCase.Severity.HIGH, False),
        ],
    ),
    (
        "Milestone 31 Cloudflare Tunnel Local Access Window Acceptance Pack",
        AcceptanceTestPack.PackType.CUSTOM,
        "Local hosting access windows, Cloudflare Access evidence, preflight checks, manual tunnel confirmation, protected archive, and route-access checks.",
        [
            ("Local Access Windows Center visible", "local_access_windows", "Founder Admin", "Founder Admin can view Local Access Windows Center.", "/local-access-windows/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Local online settings check", "local_access_windows", "Founder Admin", "Local-online settings check reports safe/unsafe settings without storing secrets.", "", "python manage.py local_online_settings_check --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Local access preflight command", "local_access_windows", "Founder Admin", "Preflight validates Cloudflare Access evidence, allowed users, backup evidence, settings, health, and database readiness without starting the tunnel.", "", "python manage.py local_access_window_preflight --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Create local access window", "local_access_windows", "Founder Admin", "A scheduled local access window can be created without enabling external users.", "", "python manage.py create_local_access_window --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Approve local access window", "local_access_windows", "Founder Admin", "A local access window can be approved only after prerequisites are recorded.", "", "python manage.py approve_local_access_window --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Open local access window", "local_access_windows", "Founder Admin", "Opening records manual Cloudflare Tunnel running confirmation and never starts the tunnel automatically.", "", "python manage.py open_local_access_window --confirm-tunnel-running --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Close local access window", "local_access_windows", "Founder Admin", "Closing records manual tunnel stopped confirmation, post-window backup, and incident review.", "", "python manage.py close_local_access_window --confirm-tunnel-stopped --incidents-reviewed --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Local access archive", "local_access_windows", "Founder Admin", "Protected evidence archive is generated without secrets, raw backups, databases, or protected media contents.", "", "python manage.py generate_local_access_window_archive --format text", AcceptanceTestCase.Severity.CRITICAL, True),
            ("Member blocked from local access windows pages", "permissions", "Founder Member", "Founder Member cannot view Local Access Windows Center.", "/local-access-windows/", "", AcceptanceTestCase.Severity.CRITICAL, False),
            ("Auditor read-only local access window access", "permissions", "Auditor", "Auditor can view but not mutate Local Access Window records.", "/local-access-windows/", "", AcceptanceTestCase.Severity.HIGH, False),
        ],
    ),
]


def seed_acceptance_packs(actor=None, fund=None):
    fund = fund or Fund.objects.filter(name="First Principal Fund").first()
    created = 0
    updated = 0
    case_created = 0
    case_updated = 0
    for title, pack_type, description, cases in SEEDED_ACCEPTANCE_PACKS:
        pack, was_created = AcceptanceTestPack.objects.update_or_create(
            title=title,
            defaults={
                "pack_reference": AcceptanceTestPack.objects.filter(title=title).values_list("pack_reference", flat=True).first() or acceptance_reference("FPF-ACPT-PACK"),
                "fund": fund,
                "description": description,
                "status": AcceptanceTestPack.Status.READY,
                "pack_type": pack_type,
                "created_by": _actor(actor),
                "notes": "Seeded Milestone 24 acceptance pack.",
            },
        )
        created += 1 if was_created else 0
        updated += 0 if was_created else 1
        if was_created:
            _decision(AcceptanceTestDecision.DecisionType.PACK_CREATED, actor, pack=pack, new_status=pack.status)
        for index, (case_title, module_area, role_required, expected_result, route_path, command, severity, evidence_required) in enumerate(cases, start=1):
            test_case, case_was_created = AcceptanceTestCase.objects.update_or_create(
                acceptance_pack=pack,
                title=case_title,
                defaults={
                    "test_reference": AcceptanceTestCase.objects.filter(acceptance_pack=pack, title=case_title).values_list("test_reference", flat=True).first()
                    or f"{pack.pack_reference}-CASE-{index:02d}",
                    "description": expected_result,
                    "module_area": module_area,
                    "role_required": role_required,
                    "expected_result": expected_result,
                    "route_path": route_path,
                    "command": command,
                    "severity": severity,
                    "evidence_required": evidence_required,
                },
            )
            case_created += 1 if case_was_created else 0
            case_updated += 0 if case_was_created else 1
    target = fund or AcceptanceTestPack.objects.first()
    if target:
        _audit("acceptance packs seeded", target, actor=actor, after_state={"created": created, "updated": updated, "case_created": case_created, "case_updated": case_updated})
    return {"created": created, "updated": updated, "case_created": case_created, "case_updated": case_updated}


AUTHENTICATED_ROUTE_STATUSES = [200, 302, 403]
PRIVATE_ROUTE_STATUSES = [302, 403]

ROUTE_PERMISSION_MATRIX = [
    ("health", "/health/", {"Anonymous": [200], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [200], "Applicant": [200]}),
    ("dashboard", "/dashboard/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [200], "Applicant": [200]}),
    ("search", "/search/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [200], "Applicant": [200]}),
    ("settings", "/modules/settings/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [200], "Applicant": [200]}),
    ("ledger", "/ledger/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": AUTHENTICATED_ROUTE_STATUSES, "Applicant": AUTHENTICATED_ROUTE_STATUSES}),
    ("contributions", "/contributions/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": AUTHENTICATED_ROUTE_STATUSES, "Applicant": AUTHENTICATED_ROUTE_STATUSES}),
    ("bank", "/bank/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("monthly_close", "/monthly-close/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("statements", "/statements/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("withdrawals", "/withdrawals/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("governance", "/governance/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": AUTHENTICATED_ROUTE_STATUSES, "Secretary": [200], "Auditor": [200], "Founder Member": AUTHENTICATED_ROUTE_STATUSES, "Applicant": AUTHENTICATED_ROUTE_STATUSES}),
    ("onboarding", "/members/onboarding/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": AUTHENTICATED_ROUTE_STATUSES, "Secretary": [200], "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("security", "/security/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [200], "Applicant": [200]}),
    ("operations", "/operations/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("operations_runbooks", "/operations/runbooks/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("investments", "/investments/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": AUTHENTICATED_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("performance", "/performance/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": AUTHENTICATED_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("notifications", "/notifications/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": AUTHENTICATED_ROUTE_STATUSES, "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("loans", "/loans/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": AUTHENTICATED_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("distributions", "/distributions/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": AUTHENTICATED_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("reporting", "/reporting/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": AUTHENTICATED_ROUTE_STATUSES, "Auditor": [200], "Founder Member": PRIVATE_ROUTE_STATUSES, "Applicant": PRIVATE_ROUTE_STATUSES}),
    ("integrity", "/integrity/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("remediation", "/remediation/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("acceptance", "/acceptance/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("production_simulation", "/production-simulation/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("production_simulation_runs", "/production-simulation/runs/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("production_simulation_signoff", "/production-simulation/signoff-packs/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("production_simulation_go_no_go", "/production-simulation/go-no-go/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("production_simulation_policy", "/production-simulation/policy/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("production_simulation_reports", "/production-simulation/reports/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("deployment_hardening", "/deployment-hardening/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("deployment_hardening_preflight", "/deployment-hardening/preflight/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("deployment_hardening_settings", "/deployment-hardening/settings/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("deployment_hardening_reports", "/deployment-hardening/reports/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("deployment_hardening_runbook", "/deployment-hardening/runbook/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_deployment", "/staging-deployment/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_deployment_profiles", "/staging-deployment/profiles/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_deployment_dry_runs", "/staging-deployment/dry-runs/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_deployment_reports", "/staging-deployment/reports/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_deployment_runbook", "/staging-deployment/runbook/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_readiness", "/staging-readiness/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_readiness_blockers", "/staging-readiness/blockers/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_readiness_source", "/staging-readiness/source-handoff/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_readiness_packs", "/staging-readiness/packs/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_readiness_reports", "/staging-readiness/reports/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_readiness_runbook", "/staging-readiness/runbook/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("readiness_closure", "/readiness-closure/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("readiness_closure_plans", "/readiness-closure/plans/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("readiness_closure_go_no_go", "/readiness-closure/go-no-go/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("readiness_closure_reports", "/readiness-closure/reports/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("readiness_closure_runbook", "/readiness-closure/runbook/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation", "/staging-activation/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation_profiles", "/staging-activation/profiles/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation_rehearsals", "/staging-activation/rehearsals/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation_remote_checks", "/staging-activation/remote-checks/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation_smoke_tests", "/staging-activation/smoke-tests/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation_backup_restore", "/staging-activation/backup-restore/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation_approvals", "/staging-activation/approvals/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation_reports", "/staging-activation/reports/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("staging_activation_runbook", "/staging-activation/runbook/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_windows", "/local-access-windows/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("live_access_verification", "/local-access-windows/live-verification/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("three_user_pilots", "/local-access-windows/three-user-pilots/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("three_user_pilot_runbook", "/local-access-windows/three-user-pilots/runbook/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_profiles", "/local-access-windows/profiles/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_window_list", "/local-access-windows/windows/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_allowed_users", "/local-access-windows/allowed-users/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_preflight", "/local-access-windows/preflight/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_backups", "/local-access-windows/backups/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_notifications", "/local-access-windows/notifications/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_incidents", "/local-access-windows/incidents/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_reports", "/local-access-windows/reports/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("local_access_runbook", "/local-access-windows/runbook/", {"Anonymous": [302], "Founder Admin": [200], "Treasurer": [200], "Secretary": [200], "Auditor": [200], "Founder Member": [403], "Applicant": [403]}),
    ("phase1_deprecated", "/phase1/", {"Anonymous": [410], "Founder Admin": [410], "Treasurer": [410], "Secretary": [410], "Auditor": [410], "Founder Member": [410], "Applicant": [410]}),
]


def _role_fixture(role_name):
    role, _ = Role.objects.get_or_create(
        slug=slugify(role_name),
        defaults={"name": role_name, "is_privileged": role_name in ACCEPTANCE_STAFF_ROLES},
    )
    if role.name != role_name:
        role.name = role_name
        role.save(update_fields=["name", "updated_at"])
    return role


def _ensure_route_user(role_name, fund, currency):
    if role_name == "Anonymous":
        return None
    email_slug = role_name.lower().replace(" ", ".").replace("-", ".")
    email = f"route.{email_slug}@firstprincipalfund.local"
    User = get_user_model()
    user, created = User.objects.update_or_create(
        email=email,
        defaults={
            "username": f"route_{email_slug}".replace(".", "_"),
            "first_name": "Route",
            "last_name": role_name,
            "is_active": True,
            "is_staff": role_name in ACCEPTANCE_STAFF_ROLES,
            "is_superuser": role_name == "Founder Admin",
        },
    )
    user.set_password("RouteCheck!2026")
    user.save(update_fields=["password", "username", "first_name", "last_name", "is_active", "is_staff", "is_superuser"])
    role = _role_fixture(role_name if role_name != "Applicant" else "Founder Member")
    status = MemberProfile.Status.APPLICANT if role_name == "Applicant" else MemberProfile.Status.ACTIVE
    membership_number = f"FPF-ROUTE-{role_name.upper().replace(' ', '-')[:12]}"
    profile, _ = MemberProfile.objects.update_or_create(
        user=user,
        defaults={
            "membership_number": membership_number,
            "role": role,
            "status": status,
            "default_currency": currency,
            "date_joined_fund": date.today(),
        },
    )
    if status == MemberProfile.Status.ACTIVE:
        ensure_member_account(profile, fund, actor=user)
    return user


def _route_matrix_host():
    for host in getattr(settings, "ALLOWED_HOSTS", []):
        if host and host != "*":
            return host
    return "localhost"


def run_route_permission_matrix(actor=None):
    fund = Fund.objects.filter(name="First Principal Fund").select_related("base_currency").first()
    if fund is None:
        call_command("seed_demo", verbosity=0)
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
    currency = fund.base_currency
    User = get_user_model()
    role_users = {
        role: _ensure_route_user(role, fund, currency)
        for role in ["Founder Admin", "Treasurer", "Secretary", "Auditor", "Founder Member", "Applicant"]
    }
    results = []
    failed = 0
    total = 0
    request_logger = logging.getLogger("django.request")
    previous_disabled = request_logger.disabled
    request_logger.disabled = True
    try:
        for route_name, path, expectations in ROUTE_PERMISSION_MATRIX:
            for role_name, expected_statuses in expectations.items():
                client = Client(raise_request_exception=False, HTTP_HOST=_route_matrix_host())
                if role_name != "Anonymous":
                    user = role_users[role_name]
                    client.force_login(user)
                response = client.get(path)
                actual = response.status_code
                passed = actual in expected_statuses
                total += 1
                failed += 0 if passed else 1
                results.append(
                    {
                        "route_name": route_name,
                        "path": path,
                        "role": role_name,
                        "expected": expected_statuses,
                        "actual": actual,
                        "passed": passed,
                    }
                )
    finally:
        request_logger.disabled = previous_disabled
    run = RoutePermissionCheckRun.objects.create(
        run_reference=acceptance_reference("FPF-ROUTE"),
        status=RoutePermissionCheckRun.Status.FAILED if failed else RoutePermissionCheckRun.Status.PASSED,
        total_routes=total,
        passed_routes=total - failed,
        failed_routes=failed,
        results=results,
        summary=f"{total - failed}/{total} route permission checks passed.",
        created_by=_actor(actor),
        completed_at=timezone.now(),
    )
    _decision(AcceptanceTestDecision.DecisionType.ROUTE_MATRIX_RUN, actor, new_status=run.status, notes=run.summary)
    _audit("route permission matrix run", run, actor=actor, after_state={"status": run.status, "failed": failed})
    if failed:
        _safe_notification(
            "route_permission_check_failed",
            actor=actor,
            related_object=run,
            context={"run_reference": run.run_reference, "summary": run.summary, "acceptance_url": "/acceptance/reports/"},
        )
    return run


def route_matrix_csv(results=None):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["route_name", "path", "role", "expected_statuses", "actual_status", "passed"])
    for row in results or []:
        writer.writerow([row["route_name"], row["path"], row["role"], "|".join(str(code) for code in row["expected"]), row.get("actual", ""), row.get("passed", "")])
    return output.getvalue()


def get_acceptance_dashboard_summary():
    latest_route = RoutePermissionCheckRun.objects.first()
    latest_clean = CleanPilotDatasetRun.objects.first()
    latest_gate = OperationalSignoffChecklist.objects.filter(
        checklist_type=OperationalSignoffChecklist.ChecklistType.PRE_LIVE_PILOT,
    ).first()
    return {
        "pack_count": AcceptanceTestPack.objects.count(),
        "ready_pack_count": AcceptanceTestPack.objects.filter(status=AcceptanceTestPack.Status.READY).count(),
        "failed_pack_count": AcceptanceTestPack.objects.filter(status=AcceptanceTestPack.Status.FAILED).count(),
        "failed_or_blocked_cases": AcceptanceTestCase.objects.filter(status__in=[AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED]).count(),
        "critical_failed_cases": AcceptanceTestCase.objects.filter(status=AcceptanceTestCase.Status.FAILED, severity=AcceptanceTestCase.Severity.CRITICAL).count(),
        "latest_route_check": latest_route,
        "latest_clean_pilot": latest_clean,
        "latest_gate": latest_gate,
        "open_remediation_blockers": RemediationPlan.objects.exclude(status__in=[RemediationPlan.Status.SIGNED_OFF, RemediationPlan.Status.CANCELLED, RemediationPlan.Status.ARCHIVED]).filter(severity__in=["critical", "high"]).count(),
    }


def export_acceptance_report(report_type, actor=None):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="acceptance-{report_type}.csv"'
    writer = csv.writer(response)
    target = AcceptanceTestPack.objects.first() or Fund.objects.first()
    if report_type == "cases":
        writer.writerow(["reference", "pack", "title", "module", "role", "status", "severity", "route", "command", "failure_notes"])
        for case in AcceptanceTestCase.objects.select_related("acceptance_pack", "completed_by")[:2000]:
            writer.writerow([case.test_reference, case.acceptance_pack.title, case.title, case.module_area, case.role_required, case.status, case.severity, case.route_path, case.command, case.failure_notes])
    elif report_type == "runs":
        writer.writerow(["reference", "pack", "status", "total", "passed", "failed", "blocked", "skipped", "started_at", "completed_at", "summary"])
        for run in AcceptanceTestRun.objects.select_related("acceptance_pack", "started_by")[:1000]:
            writer.writerow([run.run_reference, run.acceptance_pack.title, run.status, run.total_cases, run.passed_cases, run.failed_cases, run.blocked_cases, run.skipped_cases, run.started_at, run.completed_at, run.summary])
    elif report_type == "failed":
        writer.writerow(["reference", "pack", "title", "status", "severity", "failure_notes"])
        for case in AcceptanceTestCase.objects.filter(status__in=[AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED]).select_related("acceptance_pack")[:1000]:
            writer.writerow([case.test_reference, case.acceptance_pack.title, case.title, case.status, case.severity, case.failure_notes])
    elif report_type == "evidence":
        writer.writerow(["reference", "case", "type", "hash", "verification", "uploaded_by", "uploaded_at", "notes"])
        for evidence in AcceptanceTestEvidence.objects.select_related("test_case", "uploaded_by", "verified_by")[:1000]:
            writer.writerow([evidence.evidence_reference, evidence.test_case.test_reference, evidence.evidence_type, evidence.file_hash, evidence.verification_status, evidence.uploaded_by.email if evidence.uploaded_by else "", evidence.uploaded_at, evidence.notes])
    elif report_type == "route-matrix":
        latest = RoutePermissionCheckRun.objects.first()
        if latest:
            writer.writerow(["route_name", "path", "role", "expected_statuses", "actual_status", "passed"])
            for row in latest.results:
                writer.writerow([row["route_name"], row["path"], row["role"], "|".join(str(code) for code in row["expected"]), row.get("actual", ""), row.get("passed", "")])
    elif report_type == "clean-pilot":
        writer.writerow(["reference", "mode", "status", "fund", "members", "started_at", "completed_at", "summary"])
        for run in CleanPilotDatasetRun.objects.all()[:1000]:
            writer.writerow([run.run_reference, run.mode, run.status, run.fund_name, run.member_count, run.started_at, run.completed_at, run.summary])
    elif report_type == "operational-readiness":
        summary = get_acceptance_dashboard_summary()
        writer.writerow(["metric", "value"])
        for key, value in summary.items():
            writer.writerow([key, str(value)])
    else:
        writer.writerow(["reference", "title", "type", "status", "cases", "created_at", "updated_at", "notes"])
        for pack in AcceptanceTestPack.objects.all()[:1000]:
            writer.writerow([pack.pack_reference, pack.title, pack.pack_type, pack.status, pack.test_cases.count(), pack.created_at, pack.updated_at, pack.notes])
    if target:
        _audit("acceptance report exported", target, actor=actor, reason=report_type)
        _decision(AcceptanceTestDecision.DecisionType.REPORT_EXPORTED, actor, notes=report_type)
    return response


def seed_clean_pilot_dataset(
    *,
    fund_name="First Principal Fund",
    actor=None,
    founder_admin_email="founder.admin@firstprincipalfund.local",
    member_count=3,
    reset_demo_data=False,
    with_sample_ledger=False,
    with_sample_statements=False,
    with_sample_loans=False,
    with_sample_distributions=False,
    dry_run=False,
):
    mode = CleanPilotDatasetRun.Mode.DRY_RUN if dry_run else (CleanPilotDatasetRun.Mode.RESET_AND_SEED if reset_demo_data else CleanPilotDatasetRun.Mode.SEED)
    run = CleanPilotDatasetRun.objects.create(
        run_reference=acceptance_reference("FPF-PILOT"),
        mode=mode,
        fund_name=fund_name,
        member_count=member_count,
        with_sample_ledger=with_sample_ledger,
        with_sample_statements=with_sample_statements,
        with_sample_loans=with_sample_loans,
        with_sample_distributions=with_sample_distributions,
        started_by=_actor(actor),
    )
    created = {"users": [], "member_accounts": [], "optional_seeds": [], "membership_conflicts": []}
    try:
        if dry_run:
            run.status = CleanPilotDatasetRun.Status.COMPLETED
            run.summary = (
                f"Dry-run only. Would seed {member_count} pilot member(s) for {fund_name}. "
                "No data was changed."
            )
            run.completed_at = timezone.now()
            run.save(update_fields=["status", "summary", "completed_at"])
            _audit("clean pilot dataset dry-run", run, actor=actor)
            return run

        if reset_demo_data and not getattr(settings, "DEBUG", False):
            raise ValidationError("--reset-demo-data is local-development only and requires DEBUG=True.")

        gbp, _ = Currency.objects.update_or_create(
            code="GBP",
            defaults={"name": "Pound Sterling", "symbol": "GBP", "is_base_currency": True, "is_active": True},
        )
        Currency.objects.update_or_create(
            code="USD",
            defaults={"name": "US Dollar", "symbol": "USD", "is_base_currency": False, "is_active": True},
        )
        fund, _ = Fund.objects.update_or_create(
            name=fund_name,
            defaults={"base_currency": gbp, "monthly_contribution_amount": "100.00", "phase": "Phase 2 Pilot", "current_month_status": Fund.MonthStatus.OPEN},
        )
        role_names = ["Founder Admin", "Founder Member", "Treasurer", "Secretary", "Auditor", "Loans Officer", "Investment Officer", "Read-Only Member"]
        roles = {name: _role_fixture(name) for name in role_names}
        User = get_user_model()
        user_specs = [
            (founder_admin_email, "Founder", "Admin", "Founder Admin", "FPF-PILOT-001", True, True),
        ]
        for idx in range(1, member_count + 1):
            user_specs.append(
                (
                    f"pilot.member{idx}@firstprincipalfund.local",
                    "Pilot",
                    f"Member {idx}",
                    "Founder Member",
                    f"FPF-PILOT-{idx + 1:03d}",
                    False,
                    False,
                )
            )

        def available_pilot_membership_number(preferred, user):
            conflict = MemberProfile.objects.filter(membership_number=preferred).exclude(user=user).select_related("user").first()
            if conflict is None:
                return preferred
            prefix = "FPF-PILOT-"
            if not preferred.startswith(prefix):
                raise ValidationError(f"Membership number {preferred} is already assigned to another profile.")
            next_index = 1
            while True:
                candidate = f"{prefix}{next_index:03d}"
                if not MemberProfile.objects.filter(membership_number=candidate).exclude(user=user).exists():
                    created["membership_conflicts"].append(
                        {
                            "requested": preferred,
                            "assigned": candidate,
                            "existing_user": conflict.user.email,
                            "target_user": user.email,
                        }
                    )
                    return candidate
                next_index += 1

        for email, first_name, last_name, role_name, membership_number, is_staff, is_superuser in user_specs:
            user, was_user_created = User.objects.update_or_create(
                email=email,
                defaults={
                    "username": email.split("@")[0].replace(".", "_"),
                    "first_name": first_name,
                    "last_name": last_name,
                    "is_staff": is_staff,
                    "is_superuser": is_superuser,
                    "is_active": True,
                },
            )
            if was_user_created:
                user.set_unusable_password()
                user.save(update_fields=["password", "username", "first_name", "last_name", "is_staff", "is_superuser", "is_active"])
            else:
                user.save(update_fields=["username", "first_name", "last_name", "is_staff", "is_superuser", "is_active"])
            membership_number = available_pilot_membership_number(membership_number, user)
            profile, _ = MemberProfile.objects.update_or_create(
                user=user,
                defaults={
                    "membership_number": membership_number,
                    "role": roles[role_name],
                    "status": MemberProfile.Status.ACTIVE,
                    "default_currency": gbp,
                    "date_joined_fund": timezone.localdate(),
                },
            )
            account, account_created = ensure_member_account(profile, fund, actor=actor or user)
            created["users"].append(email)
            if account_created:
                created["member_accounts"].append(str(account.pk))
        if reset_demo_data:
            created["reset_note"] = "No immutable financial, statement, integrity, remediation, audit, or governance records were deleted. Existing local demo records were left intact."
        if with_sample_ledger:
            admin = User.objects.get(email=founder_admin_email)
            for profile in MemberProfile.objects.filter(membership_number__startswith="FPF-PILOT-", status=MemberProfile.Status.ACTIVE).exclude(user__email=founder_admin_email).select_related("user"):
                reference = f"PILOT-M24-{profile.membership_number}"
                if not LedgerTransaction.objects.filter(transaction_reference=reference).exists():
                    create_contribution_transaction(
                        fund=fund,
                        member=profile,
                        amount="100.00",
                        transaction_date=timezone.localdate(),
                        created_by=admin,
                        description=f"Milestone 24 clean pilot contribution for {profile.user.email}",
                        transaction_reference=reference,
                    )
            created["optional_seeds"].append("sample_ledger")
        optional_commands = [
            (with_sample_statements, "seed_milestone6_demo", "sample_statements"),
            (with_sample_loans, "seed_milestone18_demo", "sample_loans"),
            (with_sample_distributions, "seed_milestone20_demo", "sample_distributions"),
        ]
        for enabled, command_name, label in optional_commands:
            if enabled:
                call_command(command_name, verbosity=0)
                created["optional_seeds"].append(label)
        seed_acceptance_packs(actor=actor or User.objects.get(email=founder_admin_email), fund=fund)
        run.status = CleanPilotDatasetRun.Status.COMPLETED
        run.completed_at = timezone.now()
        run.objects_created = created
        run.summary = (
            f"Seeded clean local pilot dataset for {fund.name} with {member_count} member(s). "
            f"{PILOT_PASSWORD_NOTICE}"
        )
        run.save(update_fields=["status", "completed_at", "objects_created", "summary"])
        _decision(AcceptanceTestDecision.DecisionType.CLEAN_PILOT_SEEDED, actor, new_status=run.status, notes=run.summary)
        _audit("clean pilot dataset seeded", run, actor=actor, after_state=created)
        _safe_notification(
            "clean_pilot_dataset_seeded",
            actor=actor,
            related_object=run,
            context={"run_reference": run.run_reference, "summary": run.summary, "acceptance_url": "/acceptance/"},
        )
    except Exception as exc:
        run.status = CleanPilotDatasetRun.Status.FAILED
        run.completed_at = timezone.now()
        run.error_message = str(exc)
        run.summary = f"Clean pilot dataset failed: {exc}"
        run.objects_created = created
        run.save(update_fields=["status", "completed_at", "error_message", "summary", "objects_created"])
        _audit("clean pilot dataset failed", run, actor=actor, reason=str(exc))
        raise
    return run


def acceptance_status_summary():
    latest_route = RoutePermissionCheckRun.objects.first()
    latest_clean = CleanPilotDatasetRun.objects.first()
    latest_gate = OperationalSignoffChecklist.objects.filter(checklist_type=OperationalSignoffChecklist.ChecklistType.PRE_LIVE_PILOT).first()
    return {
        "packs_by_status": {row["status"]: row["count"] for row in AcceptanceTestPack.objects.values("status").annotate(count=Count("id")).order_by("status")},
        "failed_blocked_critical_cases": AcceptanceTestCase.objects.filter(status__in=[AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED], severity=AcceptanceTestCase.Severity.CRITICAL).count(),
        "latest_route_check": latest_route,
        "latest_readiness_gate": latest_gate,
        "latest_clean_pilot": latest_clean,
        "phase1_status": "Deprecated: /phase1/ returns 410 Gone and is not linked from the sidebar.",
    }
