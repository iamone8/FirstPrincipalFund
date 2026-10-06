import csv
import hashlib
import json
import logging
import zipfile
from io import BytesIO, StringIO
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.db import transaction
from django.http import HttpResponse
from django.test import Client
from django.utils import timezone

from accounts.models import MemberProfile
from .acceptance import route_matrix_csv, run_route_permission_matrix
from .models import (
    AcceptanceTestCase,
    AcceptanceTestPack,
    AuditLog,
    BackupRecord,
    CleanPilotDatasetRun,
    ExportPack,
    Fund,
    GoNoGoDecision,
    IntegrityIssue,
    IntegrityRun,
    LedgerTransaction,
    NotificationEventLog,
    NotificationMessage,
    OperationalSignoffChecklist,
    PilotSignoffItem,
    PilotSignoffPack,
    ProductionSimulationCheck,
    ProductionSimulationDecision,
    ProductionSimulationPolicy,
    ProductionSimulationRun,
    ProductionPreflightCheck,
    ProductionPreflightItem,
    RestoreTestRecord,
    RoutePermissionCheckRun,
    SimulationEvidenceArchive,
    StagingDeploymentDryRun,
    StagingDeploymentStep,
    StagingReleaseArtifact,
)
from .operations import backup_path
from .services import (
    is_auditor,
    is_founder_admin,
    is_secretary,
    is_treasurer,
    queue_created_notification,
    user_role_name,
)


PRODUCTION_SIMULATION_STAFF_ROLES = {"Founder Admin", "Treasurer", "Secretary", "Auditor"}
PRODUCTION_SIMULATION_MANAGER_ROLES = {"Founder Admin"}
OPEN_INTEGRITY_STATUSES = {
    IntegrityIssue.Status.OPEN,
    IntegrityIssue.Status.IN_REVIEW,
    IntegrityIssue.Status.DEFERRED,
}
PASSING_CHECK_STATUSES = {
    ProductionSimulationCheck.Status.PASSED,
    ProductionSimulationCheck.Status.NOT_APPLICABLE,
    ProductionSimulationCheck.Status.SKIPPED,
}


def simulation_reference(prefix):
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
    run=None,
    check=None,
    pack=None,
    item=None,
    archive=None,
    go_no_go=None,
    previous_status="",
    new_status="",
    reason="",
    notes="",
    governance_decision=None,
):
    return ProductionSimulationDecision.objects.create(
        production_simulation_run=run,
        simulation_check=check,
        signoff_pack=pack,
        signoff_item=item,
        evidence_archive=archive,
        go_no_go_decision=go_no_go,
        decision_type=decision_type,
        actor=_actor(actor),
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
        linked_governance_decision=governance_decision,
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


def _safe_notification(event_type, related_object=None, actor=None, recipient_user=None, context=None, priority=None):
    try:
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
                event_reference=simulation_reference("FPF-NOTIF-EVT"),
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


def can_view_production_simulation(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_manage_production_simulation(user):
    return bool(getattr(user, "is_authenticated", False) and is_founder_admin(user) and not is_auditor(user))


def can_edit_production_simulation_policy(user):
    return can_manage_production_simulation(user)


def can_download_simulation_archive(user, archive=None):
    return can_view_production_simulation(user)


def can_signoff_pilot_pack(user, pack=None):
    if not getattr(user, "is_authenticated", False) or is_auditor(user):
        return False
    if is_founder_admin(user):
        return True
    role = user_role_name(user)
    if pack is None:
        return role in {"Treasurer", "Secretary"}
    return bool(
        role
        and role in {"Treasurer", "Secretary"}
        and (pack.owner_role == role or pack.reviewer_role == role or pack.owner_user_id == user.id or pack.reviewer_user_id == user.id)
    )


def _route_matrix_host():
    for host in getattr(settings, "ALLOWED_HOSTS", []):
        if host and host != "*":
            return host
    return "localhost"


def _current_fund():
    fund = Fund.objects.filter(name="First Principal Fund").select_related("base_currency").first() or Fund.objects.select_related("base_currency").first()
    if fund is None:
        call_command("seed_demo", verbosity=0)
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
    return fund


def get_production_simulation_policy(fund=None):
    fund = fund or _current_fund()
    policy = ProductionSimulationPolicy.objects.filter(fund=fund).first()
    if policy:
        return policy
    from .pilot_read_only import is_external_read_only
    if is_external_read_only():
        return ProductionSimulationPolicy(fund=fund)
    return ProductionSimulationPolicy.objects.create(fund=fund)


@transaction.atomic
def update_production_simulation_policy(policy, actor, **fields):
    if not can_edit_production_simulation_policy(actor):
        raise PermissionDenied("Only Founder Admin can update production simulation policy.")
    before = _object_state(policy)
    for field, value in fields.items():
        if hasattr(policy, field):
            setattr(policy, field, value)
    policy.updated_by = _actor(actor)
    policy.save()
    _audit("production simulation policy updated", policy, actor=actor, before_state=before)
    _decision(ProductionSimulationDecision.DecisionType.NOTE_ADDED, actor, notes="Production simulation policy updated.")
    return policy


@transaction.atomic
def create_production_simulation_run(actor, data):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can create production simulation runs.")
    run = ProductionSimulationRun.objects.create(
        run_reference=simulation_reference("FPF-SIM"),
        fund=data.get("fund") or _current_fund(),
        title=data.get("title") or "Local Production Simulation",
        simulation_type=data.get("simulation_type") or ProductionSimulationRun.SimulationType.LOCAL_PILOT,
        status=ProductionSimulationRun.Status.DRAFT,
        started_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    seed_default_simulation_checks(run, actor=actor)
    _decision(ProductionSimulationDecision.DecisionType.SIMULATION_CREATED, actor, run=run, new_status=run.status)
    _audit("production simulation run created", run, actor=actor)
    return run


@transaction.atomic
def start_production_simulation_run(run, actor=None):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can start production simulation runs.")
    run = ProductionSimulationRun.objects.select_for_update().get(pk=run.pk)
    previous = run.status
    run.status = ProductionSimulationRun.Status.RUNNING
    run.started_by = _actor(actor)
    run.started_at = timezone.now()
    run.save(update_fields=["status", "started_by", "started_at", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.SIMULATION_STARTED, actor, run=run, previous_status=previous, new_status=run.status)
    _audit("production simulation run started", run, actor=actor, before_state={"status": previous})
    return run


def create_or_update_simulation_check(run, data, actor=None):
    check, created = ProductionSimulationCheck.objects.update_or_create(
        simulation_run=run,
        check_reference=data["check_reference"],
        defaults={
            "category": data.get("category") or ProductionSimulationCheck.Category.OTHER,
            "title": data["title"],
            "description": data.get("description", ""),
            "status": data.get("status") or ProductionSimulationCheck.Status.NOT_STARTED,
            "severity": data.get("severity") or ProductionSimulationCheck.Severity.INFO,
            "source_command": data.get("source_command") or "",
            "source_route": data.get("source_route") or "",
            "expected_result": data.get("expected_result", ""),
            "actual_result": data.get("actual_result", ""),
            "evidence_reference": data.get("evidence_reference") or "",
            "checked_by": _actor(actor) if data.get("checked") else None,
            "checked_at": timezone.now() if data.get("checked") else None,
            "notes": data.get("notes", ""),
        },
    )
    if not created and data.get("checked"):
        check.checked_by = _actor(actor)
        check.checked_at = timezone.now()
        check.save(update_fields=["checked_by", "checked_at", "updated_at"])
    if data.get("checked"):
        decision_type = {
            ProductionSimulationCheck.Status.PASSED: ProductionSimulationDecision.DecisionType.CHECK_PASSED,
            ProductionSimulationCheck.Status.WARNING: ProductionSimulationDecision.DecisionType.CHECK_WARNING,
            ProductionSimulationCheck.Status.FAILED: ProductionSimulationDecision.DecisionType.CHECK_FAILED,
        }.get(check.status)
        if decision_type:
            _decision(decision_type, actor, run=run, check=check, new_status=check.status, notes=check.actual_result)
    return check


DEFAULT_SIMULATION_CHECKS = [
    ("SIM-ENV-DJANGO-CHECK", ProductionSimulationCheck.Category.ENVIRONMENT, "Django system check", "python manage.py check", "", "Django system checks pass.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-ENV-STATIC-ASSETS", ProductionSimulationCheck.Category.ENVIRONMENT, "Local branding and login assets", "", "", "Logo, favicon, and login video are present as local static assets.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-ENV-PHASE1-DEPRECATED", ProductionSimulationCheck.Category.ENVIRONMENT, "Deprecated Phase 1 route", "", "/phase1/", "/phase1/ returns 410 Gone.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-ROUTE-MATRIX", ProductionSimulationCheck.Category.ROUTE_MATRIX, "Route permission matrix", "python manage.py route_permission_check --fail-on-error", "", "Permission-aware route matrix passes.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-TEST-SUITE", ProductionSimulationCheck.Category.TESTS, "Full Django test suite evidence", "python manage.py test", "", "Latest test run evidence is reviewed for this simulation.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-SECURITY-PRIVILEGED-2FA", ProductionSimulationCheck.Category.SECURITY, "Privileged 2FA policy", "python manage.py security_status", "", "Privileged users have enforced 2FA or documented local demo bypass.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-SECURITY-MEMBER-BLOCKED", ProductionSimulationCheck.Category.SECURITY, "Member access blocked for simulation center", "", "/production-simulation/", "Members cannot reach internal production simulation routes.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-BACKUP-DATABASE", ProductionSimulationCheck.Category.BACKUPS, "Verified database backup", "python manage.py backup_database && python manage.py verify_backup", "", "A recent verified database backup exists.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-BACKUP-MEDIA", ProductionSimulationCheck.Category.BACKUPS, "Verified media backup", "python manage.py backup_media && python manage.py verify_backup", "", "A recent verified media backup exists.", ProductionSimulationCheck.Severity.WARNING),
    ("SIM-RESTORE-TEST", ProductionSimulationCheck.Category.RESTORE_TEST, "Non-destructive restore test", "", "/operations/restore-tests/", "A passed restore-test record exists.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-INTEGRITY-RUN", ProductionSimulationCheck.Category.INTEGRITY, "Latest integrity run", "python manage.py run_integrity_checks", "/integrity/", "Latest integrity run is present and completed.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-INTEGRITY-BLOCKERS", ProductionSimulationCheck.Category.INTEGRITY, "No open critical/high integrity blockers", "", "/integrity/issues/", "Open critical/high integrity issues are resolved or governance-accepted.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-REMEDIATION-SIGNOFF", ProductionSimulationCheck.Category.REMEDIATION, "Operational remediation sign-off", "python manage.py run_pre_live_readiness_gate", "/remediation/signoff/", "Operational sign-off is signed off or explicitly waived by policy.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-ACCEPTANCE-PACKS", ProductionSimulationCheck.Category.ACCEPTANCE, "Acceptance packs", "python manage.py acceptance_status", "/acceptance/", "Acceptance packs are passed or outstanding exceptions are documented.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-CLEAN-PILOT", ProductionSimulationCheck.Category.ACCEPTANCE, "Clean pilot dataset run", "python manage.py seed_clean_pilot_dataset --dry-run", "/acceptance/reports/", "Clean pilot dataset evidence exists.", ProductionSimulationCheck.Severity.WARNING),
    ("SIM-MEMBER-JOURNEY", ProductionSimulationCheck.Category.MEMBER_JOURNEY, "Member journey routes", "", "/dashboard/", "Member dashboard and member-only routes remain permission-aware.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-TREASURER-JOURNEY", ProductionSimulationCheck.Category.TREASURER_JOURNEY, "Treasurer journey routes", "", "/contributions/", "Treasurer finance routes load without exposing admin-only actions.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-AUDITOR-JOURNEY", ProductionSimulationCheck.Category.AUDITOR_JOURNEY, "Auditor read-only journey", "", "/ledger/", "Auditor routes remain read-only.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-FOUNDER-JOURNEY", ProductionSimulationCheck.Category.FOUNDER_ADMIN_JOURNEY, "Founder Admin journey routes", "", "/dashboard/", "Founder Admin core operational routes load.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-REPORTING-EXPORT", ProductionSimulationCheck.Category.REPORTING_EXPORTS, "Reporting/export pack evidence", "", "/reporting/export-packs/", "A reporting export pack exists or a gap is documented.", ProductionSimulationCheck.Severity.WARNING),
    ("SIM-RUNBOOKS", ProductionSimulationCheck.Category.OPERATIONS_RUNBOOKS, "Operations runbooks", "", "/operations/runbooks/", "Operations runbooks are reachable.", ProductionSimulationCheck.Severity.HIGH),
    ("SIM-DEPLOYMENT-PREFLIGHT", ProductionSimulationCheck.Category.DEPLOYMENT_PREFLIGHT, "Production hardening preflight", "python manage.py production_preflight", "/deployment-hardening/", "Latest production hardening preflight has no critical failures.", ProductionSimulationCheck.Severity.CRITICAL),
    ("SIM-STAGING-DRY-RUN", ProductionSimulationCheck.Category.DEPLOYMENT_PREFLIGHT, "Staging deployment dry run", "python manage.py staging_deployment_dry_run", "/staging-deployment/", "Latest staging dry run has no critical failures and evidence can be generated.", ProductionSimulationCheck.Severity.CRITICAL),
]


def seed_default_simulation_checks(run, actor=None):
    created = 0
    updated = 0
    for reference, category, title, command, route, expected, severity in DEFAULT_SIMULATION_CHECKS:
        _, was_created = ProductionSimulationCheck.objects.update_or_create(
            simulation_run=run,
            check_reference=reference,
            defaults={
                "category": category,
                "title": title,
                "description": expected,
                "source_command": command,
                "source_route": route,
                "expected_result": expected,
                "severity": severity,
            },
        )
        created += int(was_created)
        updated += int(not was_created)
    _audit("production simulation checks seeded", run, actor=actor, after_state={"created": created, "updated": updated})
    return {"created": created, "updated": updated}


def _set_check(run, reference, status, actual_result, actor=None, evidence_reference="", notes=""):
    check = run.checks.get(check_reference=reference)
    previous = check.status
    check.status = status
    check.actual_result = actual_result or ""
    check.evidence_reference = evidence_reference or ""
    check.notes = notes or ""
    check.checked_by = _actor(actor)
    check.checked_at = timezone.now()
    check.save(update_fields=["status", "actual_result", "evidence_reference", "notes", "checked_by", "checked_at", "updated_at"])
    decision_type = {
        ProductionSimulationCheck.Status.PASSED: ProductionSimulationDecision.DecisionType.CHECK_PASSED,
        ProductionSimulationCheck.Status.WARNING: ProductionSimulationDecision.DecisionType.CHECK_WARNING,
        ProductionSimulationCheck.Status.FAILED: ProductionSimulationDecision.DecisionType.CHECK_FAILED,
    }.get(status)
    if decision_type and previous != status:
        _decision(decision_type, actor, run=run, check=check, previous_status=previous, new_status=status, notes=actual_result)
    if status == ProductionSimulationCheck.Status.FAILED:
        _safe_notification(
            "production_simulation_check_failed",
            actor=actor,
            related_object=check,
            context={"run_reference": run.run_reference, "check_reference": check.check_reference, "title": check.title},
            priority=NotificationMessage.Priority.URGENT if check.severity == ProductionSimulationCheck.Severity.CRITICAL else NotificationMessage.Priority.HIGH,
        )
    return check


def _status_from_queryset(checks):
    statuses = set(checks.values_list("status", flat=True))
    if not statuses:
        return ProductionSimulationRun.CheckStatus.UNKNOWN
    if ProductionSimulationCheck.Status.FAILED in statuses:
        return ProductionSimulationRun.CheckStatus.FAILED
    if ProductionSimulationCheck.Status.WARNING in statuses:
        return ProductionSimulationRun.CheckStatus.WARNINGS
    if statuses <= PASSING_CHECK_STATUSES:
        return ProductionSimulationRun.CheckStatus.PASSED
    return ProductionSimulationRun.CheckStatus.UNKNOWN


def _first_user_matching(role_name):
    return _first_user_for_role(role_name)


def _client_status(path, user=None):
    logger = logging.getLogger("django.request")
    previous_disabled = logger.disabled
    logger.disabled = True
    try:
        client = Client(raise_request_exception=False, HTTP_HOST=_route_matrix_host())
        if user is not None:
            client.force_login(user)
        return client.get(path).status_code
    finally:
        logger.disabled = previous_disabled


def _latest_verified_backup(backup_type):
    return BackupRecord.objects.filter(
        backup_type=backup_type,
        status__in=[BackupRecord.Status.VERIFIED, BackupRecord.Status.RESTORED_TESTED],
    ).first()


def _run_django_check():
    output = StringIO()
    call_command("check", stdout=output, stderr=output)
    return output.getvalue().strip() or "Django system check completed."


@transaction.atomic
def run_production_simulation_checks(run, actor=None):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can run production simulation checks.")
    run = ProductionSimulationRun.objects.select_for_update().get(pk=run.pk)
    if run.status in {ProductionSimulationRun.Status.DRAFT, ProductionSimulationRun.Status.QUEUED}:
        start_production_simulation_run(run, actor=actor)
        run = ProductionSimulationRun.objects.select_for_update().get(pk=run.pk)
    seed_default_simulation_checks(run, actor=actor)
    policy = get_production_simulation_policy(run.fund)

    try:
        _set_check(run, "SIM-ENV-DJANGO-CHECK", ProductionSimulationCheck.Status.PASSED, _run_django_check(), actor=actor)
    except Exception as exc:
        _set_check(run, "SIM-ENV-DJANGO-CHECK", ProductionSimulationCheck.Status.FAILED, str(exc), actor=actor)

    static_files = [
        settings.BASE_DIR / "static" / "images" / "brand" / "fpf_logo.png",
        settings.BASE_DIR / "static" / "images" / "brand" / "favicon-512.png",
        settings.BASE_DIR / "static" / "videos" / "login_background.mp4",
    ]
    missing = [str(path) for path in static_files if not path.exists()]
    _set_check(
        run,
        "SIM-ENV-STATIC-ASSETS",
        ProductionSimulationCheck.Status.FAILED if missing else ProductionSimulationCheck.Status.PASSED,
        "Missing local static assets: " + ", ".join(missing) if missing else "Logo, favicon, and login background video are present locally.",
        actor=actor,
    )
    phase1_status = _client_status("/phase1/", _actor(actor))
    _set_check(
        run,
        "SIM-ENV-PHASE1-DEPRECATED",
        ProductionSimulationCheck.Status.PASSED if phase1_status == 410 else ProductionSimulationCheck.Status.FAILED,
        f"/phase1/ returned HTTP {phase1_status}.",
        actor=actor,
    )

    route_run = run_route_permission_matrix(actor=actor)
    _set_check(
        run,
        "SIM-ROUTE-MATRIX",
        ProductionSimulationCheck.Status.PASSED if route_run.status == RoutePermissionCheckRun.Status.PASSED else ProductionSimulationCheck.Status.FAILED,
        route_run.summary,
        actor=actor,
        evidence_reference=route_run.run_reference,
    )

    _set_check(
        run,
        "SIM-TEST-SUITE",
        ProductionSimulationCheck.Status.WARNING,
        "Full test suite is verified by the dedicated test command outside the read-only simulation check.",
        actor=actor,
        evidence_reference="python manage.py test",
    )

    _set_check(
        run,
        "SIM-SECURITY-PRIVILEGED-2FA",
        ProductionSimulationCheck.Status.PASSED if getattr(settings, "SECURITY_DEVELOPMENT_2FA_BYPASS", False) else ProductionSimulationCheck.Status.WARNING,
        "Privileged 2FA development bypass is documented for local simulation." if getattr(settings, "SECURITY_DEVELOPMENT_2FA_BYPASS", False) else "2FA policy should be verified with python manage.py security_status.",
        actor=actor,
    )
    member_user = _first_user_matching("Founder Member")
    member_status = _client_status("/production-simulation/", member_user)
    _set_check(
        run,
        "SIM-SECURITY-MEMBER-BLOCKED",
        ProductionSimulationCheck.Status.PASSED if member_status == 403 else ProductionSimulationCheck.Status.FAILED,
        f"Founder Member request to /production-simulation/ returned HTTP {member_status}.",
        actor=actor,
    )

    db_backup = _latest_verified_backup(BackupRecord.BackupType.DATABASE)
    media_backup = _latest_verified_backup(BackupRecord.BackupType.MEDIA)
    _set_check(
        run,
        "SIM-BACKUP-DATABASE",
        ProductionSimulationCheck.Status.PASSED if db_backup else (ProductionSimulationCheck.Status.FAILED if policy.require_verified_database_backup else ProductionSimulationCheck.Status.WARNING),
        f"Latest verified database backup: {db_backup.backup_reference if db_backup else 'none'}",
        actor=actor,
        evidence_reference=db_backup.backup_reference if db_backup else "",
    )
    _set_check(
        run,
        "SIM-BACKUP-MEDIA",
        ProductionSimulationCheck.Status.PASSED if media_backup else (ProductionSimulationCheck.Status.WARNING if policy.require_verified_media_backup else ProductionSimulationCheck.Status.NOT_APPLICABLE),
        f"Latest verified media backup: {media_backup.backup_reference if media_backup else 'none'}",
        actor=actor,
        evidence_reference=media_backup.backup_reference if media_backup else "",
    )
    restore = RestoreTestRecord.objects.filter(status=RestoreTestRecord.Status.PASSED).first()
    _set_check(
        run,
        "SIM-RESTORE-TEST",
        ProductionSimulationCheck.Status.PASSED if restore else (ProductionSimulationCheck.Status.FAILED if policy.require_restore_test_record else ProductionSimulationCheck.Status.WARNING),
        f"Latest passed restore test: {restore.test_reference if restore else 'none'}",
        actor=actor,
        evidence_reference=restore.test_reference if restore else "",
    )

    latest_integrity = IntegrityRun.objects.filter(fund=run.fund).first() or IntegrityRun.objects.first()
    integrity_status = ProductionSimulationCheck.Status.PASSED if latest_integrity and latest_integrity.status in {IntegrityRun.Status.COMPLETED, IntegrityRun.Status.COMPLETED_WITH_WARNINGS} else ProductionSimulationCheck.Status.FAILED
    _set_check(
        run,
        "SIM-INTEGRITY-RUN",
        integrity_status if policy.require_latest_integrity_run else ProductionSimulationCheck.Status.WARNING,
        f"Latest integrity run: {latest_integrity.run_reference if latest_integrity else 'none'}",
        actor=actor,
        evidence_reference=latest_integrity.run_reference if latest_integrity else "",
    )
    blockers = IntegrityIssue.objects.filter(status__in=OPEN_INTEGRITY_STATUSES, severity__in=["critical", "high"])
    if run.fund:
        blockers = blockers.filter(fund=run.fund)
    critical_count = blockers.filter(severity="critical").count()
    high_count = blockers.filter(severity="high").count()
    blocker_status = ProductionSimulationCheck.Status.PASSED
    if critical_count and policy.require_no_open_critical_integrity_issues:
        blocker_status = ProductionSimulationCheck.Status.FAILED
    elif high_count and policy.require_no_open_high_integrity_issues:
        blocker_status = ProductionSimulationCheck.Status.FAILED
    elif critical_count or high_count:
        blocker_status = ProductionSimulationCheck.Status.WARNING
    _set_check(run, "SIM-INTEGRITY-BLOCKERS", blocker_status, f"Open critical issues: {critical_count}; open high issues: {high_count}.", actor=actor)

    signoff = OperationalSignoffChecklist.objects.filter(
        fund=run.fund,
        checklist_type__in=[OperationalSignoffChecklist.ChecklistType.PRE_LIVE_PILOT, OperationalSignoffChecklist.ChecklistType.PRODUCTION_SIMULATION],
        status=OperationalSignoffChecklist.Status.SIGNED_OFF,
    ).first()
    _set_check(
        run,
        "SIM-REMEDIATION-SIGNOFF",
        ProductionSimulationCheck.Status.PASSED if signoff else (ProductionSimulationCheck.Status.FAILED if policy.require_remediation_signoff else ProductionSimulationCheck.Status.WARNING),
        f"Latest signed operational sign-off: {signoff.checklist_reference if signoff else 'none'}",
        actor=actor,
        evidence_reference=signoff.checklist_reference if signoff else "",
    )

    packs = AcceptanceTestPack.objects.all()
    failed_packs = packs.filter(status=AcceptanceTestPack.Status.FAILED).count()
    non_passing = packs.exclude(status__in=[AcceptanceTestPack.Status.PASSED, AcceptanceTestPack.Status.ARCHIVED]).count()
    _set_check(
        run,
        "SIM-ACCEPTANCE-PACKS",
        ProductionSimulationCheck.Status.PASSED if not failed_packs and not non_passing else (ProductionSimulationCheck.Status.FAILED if policy.require_acceptance_packs_passed and failed_packs else ProductionSimulationCheck.Status.WARNING),
        f"Acceptance packs: {packs.count()} total, {failed_packs} failed, {non_passing} not passed.",
        actor=actor,
    )
    clean = CleanPilotDatasetRun.objects.filter(status=CleanPilotDatasetRun.Status.COMPLETED).first()
    _set_check(
        run,
        "SIM-CLEAN-PILOT",
        ProductionSimulationCheck.Status.PASSED if clean else (ProductionSimulationCheck.Status.WARNING if policy.require_clean_pilot_dataset else ProductionSimulationCheck.Status.NOT_APPLICABLE),
        f"Latest completed clean pilot dataset run: {clean.run_reference if clean else 'none'}",
        actor=actor,
        evidence_reference=clean.run_reference if clean else "",
    )

    route_users = {
        "SIM-MEMBER-JOURNEY": _first_user_matching("Founder Member"),
        "SIM-TREASURER-JOURNEY": _first_user_matching("Treasurer"),
        "SIM-AUDITOR-JOURNEY": _first_user_matching("Auditor"),
        "SIM-FOUNDER-JOURNEY": _actor(actor) or _first_user_matching("Founder Admin"),
    }
    journey_routes = {
        "SIM-MEMBER-JOURNEY": "/dashboard/",
        "SIM-TREASURER-JOURNEY": "/contributions/",
        "SIM-AUDITOR-JOURNEY": "/ledger/",
        "SIM-FOUNDER-JOURNEY": "/dashboard/",
    }
    for reference, user in route_users.items():
        status_code = _client_status(journey_routes[reference], user) if user else 0
        _set_check(
            run,
            reference,
            ProductionSimulationCheck.Status.PASSED if status_code == 200 else ProductionSimulationCheck.Status.WARNING,
            f"{journey_routes[reference]} returned HTTP {status_code or 'no seeded user'} for the journey user.",
            actor=actor,
        )

    export_pack = ExportPack.objects.filter(status__in=[ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED]).first()
    _set_check(
        run,
        "SIM-REPORTING-EXPORT",
        ProductionSimulationCheck.Status.PASSED if export_pack else (ProductionSimulationCheck.Status.WARNING if policy.require_export_pack_generation else ProductionSimulationCheck.Status.NOT_APPLICABLE),
        f"Latest generated reporting export pack: {export_pack.pack_reference if export_pack else 'none'}",
        actor=actor,
        evidence_reference=export_pack.pack_reference if export_pack else "",
    )
    runbook_status = _client_status("/operations/runbooks/", _actor(actor))
    _set_check(
        run,
        "SIM-RUNBOOKS",
        ProductionSimulationCheck.Status.PASSED if runbook_status == 200 else ProductionSimulationCheck.Status.FAILED,
        f"/operations/runbooks/ returned HTTP {runbook_status}.",
        actor=actor,
    )
    preflight = ProductionPreflightCheck.objects.first()
    critical_items = ProductionPreflightItem.objects.filter(
        preflight_check=preflight,
        status=ProductionPreflightItem.Status.FAILED,
        severity=ProductionPreflightItem.Severity.CRITICAL,
    ).count() if preflight else 0
    if preflight and preflight.status in {ProductionPreflightCheck.Status.PASSED, ProductionPreflightCheck.Status.PASSED_WITH_WARNINGS} and critical_items == 0:
        preflight_status = ProductionSimulationCheck.Status.PASSED if preflight.status == ProductionPreflightCheck.Status.PASSED else ProductionSimulationCheck.Status.WARNING
    else:
        preflight_status = ProductionSimulationCheck.Status.FAILED
    _set_check(
        run,
        "SIM-DEPLOYMENT-PREFLIGHT",
        preflight_status,
        f"Latest production preflight: {preflight.check_reference if preflight else 'none'}; status={preflight.status if preflight else 'missing'}; critical failed items={critical_items}.",
        actor=actor,
        evidence_reference=preflight.check_reference if preflight else "",
    )
    staging_run = StagingDeploymentDryRun.objects.first()
    staging_critical = StagingDeploymentStep.objects.filter(
        dry_run=staging_run,
        status=StagingDeploymentStep.Status.FAILED,
        severity=StagingDeploymentStep.Severity.CRITICAL,
    ).count() if staging_run else 0
    if staging_run and staging_run.status in {StagingDeploymentDryRun.Status.PASSED, StagingDeploymentDryRun.Status.PASSED_WITH_WARNINGS} and staging_critical == 0:
        staging_status = ProductionSimulationCheck.Status.PASSED if staging_run.status == StagingDeploymentDryRun.Status.PASSED else ProductionSimulationCheck.Status.WARNING
    else:
        staging_status = ProductionSimulationCheck.Status.FAILED
    _set_check(
        run,
        "SIM-STAGING-DRY-RUN",
        staging_status,
        f"Latest staging dry run: {staging_run.dry_run_reference if staging_run else 'none'}; status={staging_run.status if staging_run else 'missing'}; critical failed steps={staging_critical}.",
        actor=actor,
        evidence_reference=staging_run.dry_run_reference if staging_run else "",
    )

    return complete_production_simulation_run(run, actor=actor)


@transaction.atomic
def complete_production_simulation_run(run, actor=None):
    run = ProductionSimulationRun.objects.select_for_update().get(pk=run.pk)
    checks = run.checks.all()
    failed_checks = checks.filter(status=ProductionSimulationCheck.Status.FAILED)
    warning_checks = checks.filter(status=ProductionSimulationCheck.Status.WARNING)
    critical_failed = failed_checks.filter(severity=ProductionSimulationCheck.Severity.CRITICAL).count()
    previous = run.status
    if failed_checks.exists():
        run.status = ProductionSimulationRun.Status.FAILED
    elif warning_checks.exists():
        run.status = ProductionSimulationRun.Status.PASSED_WITH_WARNINGS
    else:
        run.status = ProductionSimulationRun.Status.PASSED
    run.completed_at = timezone.now()
    run.overall_summary = f"{checks.count() - failed_checks.count() - warning_checks.count()} passed, {warning_checks.count()} warning(s), {failed_checks.count()} failed."
    run.warning_summary = "\n".join(f"{item.check_reference}: {item.actual_result}" for item in warning_checks[:20])
    run.failure_summary = "\n".join(f"{item.check_reference}: {item.actual_result}" for item in failed_checks[:20])
    for field, category in [
        ("route_matrix_status", ProductionSimulationCheck.Category.ROUTE_MATRIX),
        ("test_suite_status", ProductionSimulationCheck.Category.TESTS),
        ("integrity_status", ProductionSimulationCheck.Category.INTEGRITY),
        ("remediation_status", ProductionSimulationCheck.Category.REMEDIATION),
        ("acceptance_status", ProductionSimulationCheck.Category.ACCEPTANCE),
        ("backup_status", ProductionSimulationCheck.Category.BACKUPS),
        ("restore_test_status", ProductionSimulationCheck.Category.RESTORE_TEST),
        ("security_status", ProductionSimulationCheck.Category.SECURITY),
        ("export_pack_status", ProductionSimulationCheck.Category.REPORTING_EXPORTS),
        ("member_journey_status", ProductionSimulationCheck.Category.MEMBER_JOURNEY),
    ]:
        setattr(run, field, _status_from_queryset(checks.filter(category=category)))
    run.save()
    _decision(ProductionSimulationDecision.DecisionType.SIMULATION_COMPLETED, actor, run=run, previous_status=previous, new_status=run.status, notes=run.overall_summary)
    _audit("production simulation run completed", run, actor=actor, before_state={"status": previous})
    if run.status == ProductionSimulationRun.Status.FAILED:
        _decision(ProductionSimulationDecision.DecisionType.SIMULATION_FAILED, actor, run=run, previous_status=previous, new_status=run.status, notes=run.failure_summary)
        _safe_notification(
            "production_simulation_failed",
            actor=actor,
            related_object=run,
            context={"run_reference": run.run_reference, "summary": run.overall_summary, "critical_failed": critical_failed},
            priority=NotificationMessage.Priority.URGENT,
        )
    return run


@transaction.atomic
def fail_production_simulation_run(run, actor=None, reason=""):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can fail production simulation runs.")
    if not reason.strip():
        raise ValidationError("A reason is required.")
    run = ProductionSimulationRun.objects.select_for_update().get(pk=run.pk)
    previous = run.status
    run.status = ProductionSimulationRun.Status.FAILED
    run.failure_summary = reason
    run.completed_at = timezone.now()
    run.save(update_fields=["status", "failure_summary", "completed_at", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.SIMULATION_FAILED, actor, run=run, previous_status=previous, new_status=run.status, reason=reason)
    _audit("production simulation run failed", run, actor=actor, reason=reason, before_state={"status": previous})
    return run


SEEDED_SIGNOFF_PACKS = [
    (
        "Founder Admin Local Pilot Sign-Off",
        PilotSignoffPack.PackType.FOUNDER_ADMIN,
        "Founder Admin",
        [
            ("FA-LOGIN", PilotSignoffItem.Category.LOGIN, "Founder Admin login and 2FA path reviewed", ProductionSimulationCheck.Severity.CRITICAL, True),
            ("FA-DASHBOARD", PilotSignoffItem.Category.DASHBOARD, "Founder Admin dashboard routes load", ProductionSimulationCheck.Severity.HIGH, False),
            ("FA-ACCEPTANCE", PilotSignoffItem.Category.ACCEPTANCE, "Acceptance Center evidence reviewed", ProductionSimulationCheck.Severity.CRITICAL, True),
            ("FA-GO-NOGO", PilotSignoffItem.Category.OPERATIONS, "Go/no-go decision is ready for approval", ProductionSimulationCheck.Severity.CRITICAL, True),
        ],
    ),
    (
        "Treasurer Local Pilot Sign-Off",
        PilotSignoffPack.PackType.TREASURER,
        "Treasurer",
        [
            ("TR-CONTRIBUTIONS", PilotSignoffItem.Category.CONTRIBUTIONS, "Contribution workflow checked", ProductionSimulationCheck.Severity.HIGH, False),
            ("TR-BANK", PilotSignoffItem.Category.BANK_RECONCILIATION, "Bank reconciliation routes checked", ProductionSimulationCheck.Severity.HIGH, False),
            ("TR-REPORTING", PilotSignoffItem.Category.REPORTING, "Finance report/export evidence reviewed", ProductionSimulationCheck.Severity.HIGH, True),
        ],
    ),
    (
        "Auditor Read-Only Local Pilot Sign-Off",
        PilotSignoffPack.PackType.AUDITOR,
        "Auditor",
        [
            ("AU-READONLY", PilotSignoffItem.Category.AUDITOR_JOURNEY, "Auditor remains read-only", ProductionSimulationCheck.Severity.CRITICAL, True),
            ("AU-INTEGRITY", PilotSignoffItem.Category.INTEGRITY, "Integrity and remediation evidence visible read-only", ProductionSimulationCheck.Severity.HIGH, False),
            ("AU-EXPORTS", PilotSignoffItem.Category.REPORTING, "Auditor export access follows policy", ProductionSimulationCheck.Severity.HIGH, False),
        ],
    ),
    (
        "Member Local Pilot Sign-Off",
        PilotSignoffPack.PackType.MEMBER,
        "Founder Member",
        [
            ("MB-DASHBOARD", PilotSignoffItem.Category.MEMBER_JOURNEY, "Member dashboard loads", ProductionSimulationCheck.Severity.HIGH, False),
            ("MB-OWN-DATA", PilotSignoffItem.Category.MEMBER_JOURNEY, "Member can access only own records", ProductionSimulationCheck.Severity.CRITICAL, True),
            ("MB-NO-INTERNAL", PilotSignoffItem.Category.SECURITY, "Member cannot access internal centers", ProductionSimulationCheck.Severity.CRITICAL, True),
        ],
    ),
    (
        "Combined Local Pilot Sign-Off Pack",
        PilotSignoffPack.PackType.COMBINED_LOCAL_PILOT,
        "Founder Admin",
        [
            ("LP-ROUTE-MATRIX", PilotSignoffItem.Category.ROUTE_MATRIX, "Route permission matrix reviewed", ProductionSimulationCheck.Severity.CRITICAL, True),
            ("LP-BACKUP-RESTORE", PilotSignoffItem.Category.BACKUP_RESTORE, "Backup and restore-test evidence reviewed", ProductionSimulationCheck.Severity.HIGH, True),
            ("LP-RUNBOOKS", PilotSignoffItem.Category.OPERATIONS, "Operations runbooks reviewed", ProductionSimulationCheck.Severity.HIGH, False),
            ("LP-EVIDENCE-ARCHIVE", PilotSignoffItem.Category.ACCEPTANCE, "Evidence archive generated", ProductionSimulationCheck.Severity.HIGH, True),
        ],
    ),
]


@transaction.atomic
def create_pilot_signoff_pack(actor, data, simulation_run=None):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can create pilot sign-off packs.")
    pack = PilotSignoffPack.objects.create(
        pack_reference=simulation_reference("FPF-SIGNOFF"),
        fund=data.get("fund") or _current_fund(),
        production_simulation_run=simulation_run,
        title=data["title"],
        pack_type=data.get("pack_type") or PilotSignoffPack.PackType.CUSTOM,
        owner_user=data.get("owner_user"),
        owner_role=data.get("owner_role") or "",
        reviewer_user=data.get("reviewer_user"),
        reviewer_role=data.get("reviewer_role") or "",
        created_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    _decision(ProductionSimulationDecision.DecisionType.PACK_CREATED, actor, pack=pack, new_status=pack.status)
    _audit("pilot signoff pack created", pack, actor=actor)
    return pack


def seed_pilot_signoff_items(pack, actor=None):
    seed_spec = next((items for title, _pack_type, _role, items in SEEDED_SIGNOFF_PACKS if title == pack.title), None) or []
    created = 0
    updated = 0
    for index, (reference_suffix, category, title, severity, evidence_required) in enumerate(seed_spec, start=1):
        _, was_created = PilotSignoffItem.objects.update_or_create(
            signoff_pack=pack,
            item_reference=f"{pack.pack_reference}-{reference_suffix}",
            defaults={
                "category": category,
                "title": title,
                "description": title,
                "expected_result": title,
                "severity": severity,
                "evidence_required": evidence_required,
            },
        )
        created += int(was_created)
        updated += int(not was_created)
    if seed_spec:
        _audit("pilot signoff items seeded", pack, actor=actor, after_state={"created": created, "updated": updated})
    return {"created": created, "updated": updated}


@transaction.atomic
def seed_production_simulation_packs(actor=None, fund=None, run=None):
    fund = fund or _current_fund()
    created = 0
    updated = 0
    item_created = 0
    item_updated = 0
    for title, pack_type, owner_role, _items in SEEDED_SIGNOFF_PACKS:
        existing_reference = PilotSignoffPack.objects.filter(title=title, fund=fund).values_list("pack_reference", flat=True).first()
        pack, was_created = PilotSignoffPack.objects.update_or_create(
            title=title,
            fund=fund,
            defaults={
                "pack_reference": existing_reference or simulation_reference("FPF-SIGNOFF"),
                "production_simulation_run": run,
                "pack_type": pack_type,
                "status": PilotSignoffPack.Status.IN_PROGRESS,
                "owner_user": _first_user_for_role(owner_role),
                "owner_role": owner_role,
                "reviewer_user": _first_user_for_role("Founder Admin"),
                "reviewer_role": "Founder Admin",
                "created_by": _actor(actor),
                "notes": "Seeded Milestone 25(b) local pilot sign-off pack.",
            },
        )
        created += int(was_created)
        updated += int(not was_created)
        if was_created:
            _decision(ProductionSimulationDecision.DecisionType.PACK_CREATED, actor, pack=pack, new_status=pack.status)
        counts = seed_pilot_signoff_items(pack, actor=actor)
        item_created += counts["created"]
        item_updated += counts["updated"]
    _audit("production simulation signoff packs seeded", fund, actor=actor, after_state={"created": created, "updated": updated, "item_created": item_created, "item_updated": item_updated})
    return {"created": created, "updated": updated, "item_created": item_created, "item_updated": item_updated}


def _update_pack_status_from_items(pack):
    statuses = set(pack.items.values_list("status", flat=True))
    previous = pack.status
    if statuses and statuses <= {PilotSignoffItem.Status.PASSED, PilotSignoffItem.Status.WAIVED, PilotSignoffItem.Status.NOT_APPLICABLE}:
        pack.status = PilotSignoffPack.Status.READY_FOR_REVIEW
    elif PilotSignoffItem.Status.FAILED in statuses:
        pack.status = PilotSignoffPack.Status.REJECTED
    elif pack.status == PilotSignoffPack.Status.DRAFT:
        pack.status = PilotSignoffPack.Status.IN_PROGRESS
    if pack.status != previous:
        pack.save(update_fields=["status", "updated_at"])
    return pack


@transaction.atomic
def update_pilot_signoff_item(item, actor, status, reason="", notes="", governance_decision=None):
    if not can_signoff_pilot_pack(actor, item.signoff_pack):
        raise PermissionDenied("You do not have permission to update this pilot sign-off item.")
    if status in {PilotSignoffItem.Status.FAILED, PilotSignoffItem.Status.WAIVED} and not (reason or notes).strip():
        raise ValidationError("A reason or note is required.")
    item = PilotSignoffItem.objects.select_for_update().select_related("signoff_pack").get(pk=item.pk)
    previous = item.status
    item.status = status
    item.checked_by = _actor(actor)
    item.checked_at = timezone.now()
    item.notes = notes or item.notes
    if status == PilotSignoffItem.Status.WAIVED:
        item.waived_by = _actor(actor)
        item.waived_at = timezone.now()
        item.waiver_reason = reason
    item.save(update_fields=["status", "checked_by", "checked_at", "notes", "waived_by", "waived_at", "waiver_reason", "updated_at"])
    decision_type = ProductionSimulationDecision.DecisionType.ITEM_WAIVED if status == PilotSignoffItem.Status.WAIVED else ProductionSimulationDecision.DecisionType.ITEM_CHECKED
    _decision(decision_type, actor, pack=item.signoff_pack, item=item, previous_status=previous, new_status=status, reason=reason, notes=notes, governance_decision=governance_decision)
    _audit("pilot signoff item updated", item, actor=actor, reason=reason or notes, before_state={"status": previous})
    _update_pack_status_from_items(item.signoff_pack)
    return item


@transaction.atomic
def mark_signoff_pack_ready(pack, actor=None):
    if not can_signoff_pilot_pack(actor, pack):
        raise PermissionDenied("You do not have permission to mark this pack ready.")
    pack = PilotSignoffPack.objects.select_for_update().get(pk=pack.pk)
    blockers = pack.items.filter(status=PilotSignoffItem.Status.FAILED, severity=ProductionSimulationCheck.Severity.CRITICAL)
    if blockers.exists():
        raise ValidationError("Critical failed items must be resolved or waived before review.")
    previous = pack.status
    pack.status = PilotSignoffPack.Status.READY_FOR_REVIEW
    pack.save(update_fields=["status", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.PACK_READY_FOR_REVIEW, actor, pack=pack, previous_status=previous, new_status=pack.status)
    _safe_notification("pilot_signoff_pack_ready", actor=actor, related_object=pack, context={"pack_reference": pack.pack_reference, "title": pack.title})
    return pack


@transaction.atomic
def signoff_pilot_pack(pack, actor=None, reason="", notes=""):
    if not can_signoff_pilot_pack(actor, pack):
        raise PermissionDenied("You do not have permission to sign off this pack.")
    pack = PilotSignoffPack.objects.select_for_update().get(pk=pack.pk)
    critical_blockers = pack.items.filter(status=PilotSignoffItem.Status.FAILED, severity=ProductionSimulationCheck.Severity.CRITICAL)
    if critical_blockers.exists():
        raise ValidationError("Critical failed items block sign-off.")
    previous = pack.status
    pack.status = PilotSignoffPack.Status.SIGNED_OFF
    pack.signed_off_by = _actor(actor)
    pack.signed_off_at = timezone.now()
    pack.notes = "\n".join(filter(None, [pack.notes, notes]))
    pack.save(update_fields=["status", "signed_off_by", "signed_off_at", "notes", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.PACK_SIGNED_OFF, actor, pack=pack, previous_status=previous, new_status=pack.status, reason=reason, notes=notes)
    _audit("pilot signoff pack signed off", pack, actor=actor, reason=reason or notes, before_state={"status": previous})
    _safe_notification("pilot_signoff_pack_signed_off", actor=actor, related_object=pack, context={"pack_reference": pack.pack_reference, "title": pack.title})
    return pack


@transaction.atomic
def reject_pilot_pack(pack, actor=None, reason=""):
    if not can_signoff_pilot_pack(actor, pack):
        raise PermissionDenied("You do not have permission to reject this pack.")
    if not reason.strip():
        raise ValidationError("A rejection reason is required.")
    pack = PilotSignoffPack.objects.select_for_update().get(pk=pack.pk)
    previous = pack.status
    pack.status = PilotSignoffPack.Status.REJECTED
    pack.rejected_by = _actor(actor)
    pack.rejected_at = timezone.now()
    pack.rejection_reason = reason
    pack.save(update_fields=["status", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.PACK_REJECTED, actor, pack=pack, previous_status=previous, new_status=pack.status, reason=reason)
    _audit("pilot signoff pack rejected", pack, actor=actor, reason=reason, before_state={"status": previous})
    _safe_notification("pilot_signoff_pack_rejected", actor=actor, related_object=pack, context={"pack_reference": pack.pack_reference, "title": pack.title})
    return pack


def _csv_rows(headers, rows):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return output.getvalue()


def _archive_manifest(run, include_sensitive_files=False):
    return {
        "archive_type": "production_simulation_evidence",
        "generated_at": timezone.now().isoformat(),
        "run_reference": run.run_reference if run else "",
        "include_sensitive_files": bool(include_sensitive_files),
        "sensitive_files_excluded_by_default": not include_sensitive_files,
        "disclaimer": "Local production simulation evidence only. This pack does not deploy the application, provide legal advice, or prove tax/accounting treatment.",
    }


def _archive_files_for_run(run, include_sensitive_files=False):
    latest_route = RoutePermissionCheckRun.objects.first()
    manifest = _archive_manifest(run, include_sensitive_files=include_sensitive_files)
    files = {
        "README.txt": (
            "First Principal Fund local production simulation evidence archive.\n\n"
            "This archive contains source-data summaries and readiness evidence for local pilot sign-off only. "
            "It excludes sensitive evidence files by default and does not deploy or provision production infrastructure.\n"
        ),
        "manifest.json": json.dumps(manifest, indent=2, default=str),
        "simulation_run_summary.json": json.dumps(
            {
                "run_reference": run.run_reference,
                "title": run.title,
                "status": run.status,
                "overall_summary": run.overall_summary,
                "warning_summary": run.warning_summary,
                "failure_summary": run.failure_summary,
            },
            indent=2,
            default=str,
        ),
        "simulation_checks.csv": _csv_rows(
            ["reference", "category", "title", "status", "severity", "expected_result", "actual_result", "evidence_reference"],
            [
                [check.check_reference, check.category, check.title, check.status, check.severity, check.expected_result, check.actual_result, check.evidence_reference]
                for check in run.checks.all()
            ],
        ),
        "route_matrix.csv": route_matrix_csv(latest_route.results if latest_route else []),
        "acceptance_packs.csv": _csv_rows(
            ["reference", "title", "type", "status", "case_count"],
            [[pack.pack_reference, pack.title, pack.pack_type, pack.status, pack.test_cases.count()] for pack in AcceptanceTestPack.objects.all()[:1000]],
        ),
        "integrity_summary.csv": _csv_rows(
            ["reference", "status", "run_type", "critical", "high", "failed", "summary"],
            [[item.run_reference, item.status, item.run_type, item.critical_checks, item.high_checks, item.failed_checks, item.summary] for item in IntegrityRun.objects.all()[:1000]],
        ),
        "backup_restore_summary.csv": _csv_rows(
            ["record_type", "reference", "type", "status", "completed_at"],
            [[
                "backup",
                backup.backup_reference,
                backup.backup_type,
                backup.status,
                backup.completed_at,
            ] for backup in BackupRecord.objects.all()[:1000]]
            + [[
                "restore_test",
                restore.test_reference,
                restore.test_environment,
                restore.status,
                restore.completed_at,
            ] for restore in RestoreTestRecord.objects.all()[:1000]],
        ),
        "pilot_signoff_packs.csv": _csv_rows(
            ["reference", "title", "type", "status", "owner_role", "reviewer_role"],
            [[pack.pack_reference, pack.title, pack.pack_type, pack.status, pack.owner_role, pack.reviewer_role] for pack in PilotSignoffPack.objects.all()[:1000]],
        ),
        "pilot_signoff_items.csv": _csv_rows(
            ["reference", "pack", "category", "title", "status", "severity", "evidence_required", "waiver_reason"],
            [[item.item_reference, item.signoff_pack.pack_reference, item.category, item.title, item.status, item.severity, item.evidence_required, item.waiver_reason] for item in PilotSignoffItem.objects.select_related("signoff_pack")[:2000]],
        ),
        "go_no_go_decisions.csv": _csv_rows(
            ["reference", "title", "scope", "status", "conditions", "blockers", "accepted_risks"],
            [[decision.decision_reference, decision.decision_title, decision.go_live_scope, decision.status, decision.conditions, decision.blockers_summary, decision.accepted_risks_summary] for decision in GoNoGoDecision.objects.all()[:1000]],
        ),
        "production_preflight_summary.csv": _csv_rows(
            ["reference", "environment", "status", "started_at", "completed_at", "summary", "warnings", "failures"],
            [[check.check_reference, check.environment_name, check.status, check.started_at, check.completed_at, check.overall_summary, check.warning_summary, check.failure_summary] for check in ProductionPreflightCheck.objects.all()[:1000]],
        ),
        "production_preflight_items.csv": _csv_rows(
            ["preflight", "reference", "category", "title", "status", "severity", "actual", "remediation"],
            [[item.preflight_check.check_reference, item.item_reference, item.category, item.title, item.status, item.severity, item.actual_result, item.remediation_hint] for item in ProductionPreflightItem.objects.select_related("preflight_check")[:3000]],
        ),
        "staging_dry_run_summary.csv": _csv_rows(
            ["reference", "profile", "status", "branch", "commit", "summary", "warnings", "failures"],
            [[item.dry_run_reference, item.staging_profile.name, item.status, item.source_branch, item.source_commit, item.overall_summary, item.warning_summary, item.failure_summary] for item in StagingDeploymentDryRun.objects.select_related("staging_profile")[:1000]],
        ),
        "staging_artifacts.csv": _csv_rows(
            ["reference", "dry_run", "status", "filename", "checksum", "generated_at", "downloaded_at"],
            [[artifact.artifact_reference, artifact.dry_run.dry_run_reference if artifact.dry_run else "", artifact.status, artifact.filename, artifact.checksum_sha256, artifact.generated_at, artifact.downloaded_at] for artifact in StagingReleaseArtifact.objects.select_related("dry_run")[:1000]],
        ),
        "command_outputs.txt": (
            "Recommended verification commands:\n"
            "python manage.py check\n"
            "python manage.py migrate\n"
            "python manage.py ui_polish_status\n"
            "python manage.py route_permission_check --fail-on-error\n"
            "python manage.py git_source_handoff_check\n"
            "python manage.py staging_deployment_status\n"
            "python manage.py production_preflight\n"
            "python manage.py production_settings_check\n"
            "python manage.py email_preflight\n"
            "python manage.py protected_media_check\n"
            "python manage.py production_simulation_status\n"
            "python manage.py test\n"
        ),
    }
    if include_sensitive_files:
        files["sensitive-files-not-included.txt"] = "Sensitive source evidence remains referenced by protected routes; raw files are not bundled by this milestone."
    return files, manifest


@transaction.atomic
def generate_simulation_evidence_archive(run, actor=None, include_sensitive_files=False, notes=""):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can generate simulation evidence archives.")
    if include_sensitive_files:
        raise ValidationError("Sensitive evidence files are excluded by default in Milestone 25(b).")
    run = ProductionSimulationRun.objects.select_for_update().get(pk=run.pk)
    archive = SimulationEvidenceArchive.objects.create(
        archive_reference=simulation_reference("FPF-SIM-ARCH"),
        fund=run.fund,
        production_simulation_run=run,
        title=f"Evidence archive for {run.run_reference}",
        status=SimulationEvidenceArchive.Status.GENERATING,
        generated_by=_actor(actor),
        notes=notes,
    )
    try:
        buffer = BytesIO()
        files, manifest = _archive_files_for_run(run, include_sensitive_files=include_sensitive_files)
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for name, content in files.items():
                zip_file.writestr(name, content)
        payload = buffer.getvalue()
        filename = f"{archive.archive_reference}.zip"
        archive.file.save(filename, ContentFile(payload), save=False)
        archive.filename = filename
        archive.file_size_bytes = len(payload)
        archive.checksum_sha256 = hashlib.sha256(payload).hexdigest()
        archive.status = SimulationEvidenceArchive.Status.COMPLETED
        archive.generated_at = timezone.now()
        archive.included_sections = sorted(files.keys())
        archive.manifest = manifest
        archive.error_message = ""
        archive.save()
        run.evidence_archive = archive
        run.save(update_fields=["evidence_archive", "updated_at"])
        _decision(ProductionSimulationDecision.DecisionType.EVIDENCE_ARCHIVE_GENERATED, actor, run=run, archive=archive, new_status=archive.status)
        _audit("production simulation evidence archive generated", archive, actor=actor, after_state={"filename": filename, "checksum": archive.checksum_sha256})
        _safe_notification("simulation_evidence_archive_generated", actor=actor, related_object=archive, context={"archive_reference": archive.archive_reference, "run_reference": run.run_reference})
        return archive
    except Exception as exc:
        archive.status = SimulationEvidenceArchive.Status.FAILED
        archive.error_message = str(exc)
        archive.generated_at = timezone.now()
        archive.save(update_fields=["status", "error_message", "generated_at", "updated_at"])
        _audit("production simulation evidence archive failed", archive, actor=actor, reason=str(exc))
        raise


def protected_simulation_archive_download(archive, actor, request=None):
    if not can_download_simulation_archive(actor, archive):
        _audit("denied production simulation archive download", archive, actor=actor, request=request)
        raise PermissionDenied("You do not have permission to download this archive.")
    if not archive.file:
        raise ValidationError("No archive file is attached.")
    from .pilot_read_only import is_external_read_only
    if archive.status == SimulationEvidenceArchive.Status.COMPLETED and not is_external_read_only():
        previous = archive.status
        archive.status = SimulationEvidenceArchive.Status.DOWNLOADED
        archive.downloaded_by = _actor(actor)
        archive.downloaded_at = timezone.now()
        archive.save(update_fields=["status", "downloaded_by", "downloaded_at", "updated_at"])
        _decision(ProductionSimulationDecision.DecisionType.EVIDENCE_ARCHIVE_DOWNLOADED, actor, archive=archive, previous_status=previous, new_status=archive.status)
    _audit("production simulation archive downloaded", archive, actor=actor, request=request)
    return archive.file


def _critical_blockers(run):
    return list(
        run.checks.filter(status=ProductionSimulationCheck.Status.FAILED, severity=ProductionSimulationCheck.Severity.CRITICAL).values_list("check_reference", "title")
    )


@transaction.atomic
def create_go_no_go_decision(run, actor, data):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can create go/no-go decisions.")
    decision = GoNoGoDecision.objects.create(
        decision_reference=simulation_reference("FPF-GNG"),
        fund=run.fund,
        production_simulation_run=run,
        decision_title=data["decision_title"],
        decision_summary=data.get("decision_summary", ""),
        go_live_scope=data.get("go_live_scope") or GoNoGoDecision.GoLiveScope.LOCAL_PILOT,
        conditions=data.get("conditions", ""),
        blockers_summary=data.get("blockers_summary", ""),
        accepted_risks_summary=data.get("accepted_risks_summary", ""),
        linked_governance_decision=data.get("linked_governance_decision"),
        expires_at=data.get("expires_at"),
        created_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    _decision(ProductionSimulationDecision.DecisionType.NOTE_ADDED, actor, run=run, go_no_go=decision, new_status=decision.status, notes="Go/no-go decision drafted.")
    _audit("go no-go decision created", decision, actor=actor)
    return decision


@transaction.atomic
def submit_go_no_go_decision(decision, actor=None, reason="", notes=""):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can submit go/no-go decisions.")
    decision = GoNoGoDecision.objects.select_for_update().get(pk=decision.pk)
    previous = decision.status
    decision.status = GoNoGoDecision.Status.SUBMITTED
    decision.submitted_by = _actor(actor)
    decision.submitted_at = timezone.now()
    decision.notes = "\n".join(filter(None, [decision.notes, notes]))
    decision.save(update_fields=["status", "submitted_by", "submitted_at", "notes", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.GO_NO_GO_SUBMITTED, actor, run=decision.production_simulation_run, go_no_go=decision, previous_status=previous, new_status=decision.status, reason=reason, notes=notes)
    _safe_notification("go_no_go_submitted", actor=actor, related_object=decision, context={"decision_reference": decision.decision_reference})
    return decision


@transaction.atomic
def approve_go_decision(decision, actor=None, reason="", notes=""):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can approve go decisions.")
    decision = GoNoGoDecision.objects.select_for_update().select_related("production_simulation_run").get(pk=decision.pk)
    blockers = _critical_blockers(decision.production_simulation_run)
    policy = get_production_simulation_policy(decision.fund)
    if blockers and not policy.allow_governance_exception:
        raise ValidationError("Critical blockers prevent go approval unless policy allows a documented governance exception.")
    if blockers and not (reason or decision.linked_governance_decision):
        raise ValidationError("A reason or linked governance decision is required to approve with blockers.")
    previous = decision.status
    decision.status = GoNoGoDecision.Status.APPROVED_GO
    decision.approved_by = _actor(actor)
    decision.approved_at = timezone.now()
    decision.notes = "\n".join(filter(None, [decision.notes, notes]))
    decision.save(update_fields=["status", "approved_by", "approved_at", "notes", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.GO_DECISION_APPROVED, actor, run=decision.production_simulation_run, go_no_go=decision, previous_status=previous, new_status=decision.status, reason=reason, notes=notes, governance_decision=decision.linked_governance_decision)
    _safe_notification("go_no_go_approved", actor=actor, related_object=decision, context={"decision_reference": decision.decision_reference})
    return decision


@transaction.atomic
def approve_conditional_go_decision(decision, actor=None, reason="", notes=""):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can approve conditional go decisions.")
    decision = GoNoGoDecision.objects.select_for_update().get(pk=decision.pk)
    if not (decision.conditions or notes or reason).strip():
        raise ValidationError("Conditions or a reason are required for conditional go.")
    previous = decision.status
    decision.status = GoNoGoDecision.Status.CONDITIONAL_GO
    decision.approved_by = _actor(actor)
    decision.approved_at = timezone.now()
    decision.notes = "\n".join(filter(None, [decision.notes, notes]))
    decision.save(update_fields=["status", "approved_by", "approved_at", "notes", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.CONDITIONAL_GO_APPROVED, actor, run=decision.production_simulation_run, go_no_go=decision, previous_status=previous, new_status=decision.status, reason=reason, notes=notes, governance_decision=decision.linked_governance_decision)
    _safe_notification("conditional_go_approved", actor=actor, related_object=decision, context={"decision_reference": decision.decision_reference})
    return decision


@transaction.atomic
def reject_go_decision(decision, actor=None, reason=""):
    if not can_manage_production_simulation(actor):
        raise PermissionDenied("Only Founder Admin can reject go/no-go decisions.")
    if not reason.strip():
        raise ValidationError("A rejection reason is required.")
    decision = GoNoGoDecision.objects.select_for_update().get(pk=decision.pk)
    previous = decision.status
    decision.status = GoNoGoDecision.Status.REJECTED_NO_GO
    decision.rejected_by = _actor(actor)
    decision.rejected_at = timezone.now()
    decision.rejection_reason = reason
    decision.save(update_fields=["status", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    _decision(ProductionSimulationDecision.DecisionType.NO_GO_DECISION_REJECTED, actor, run=decision.production_simulation_run, go_no_go=decision, previous_status=previous, new_status=decision.status, reason=reason)
    _safe_notification("no_go_rejected", actor=actor, related_object=decision, context={"decision_reference": decision.decision_reference})
    return decision


def run_go_no_go_gate(run):
    blockers = _critical_blockers(run)
    packs_unsigned = PilotSignoffPack.objects.filter(fund=run.fund).exclude(status=PilotSignoffPack.Status.SIGNED_OFF).count()
    recommendation = "go" if not blockers and packs_unsigned == 0 and run.status in {ProductionSimulationRun.Status.PASSED, ProductionSimulationRun.Status.PASSED_WITH_WARNINGS} else "no_go"
    return {
        "run_reference": run.run_reference,
        "run_status": run.status,
        "critical_blockers": blockers,
        "unsigned_pack_count": packs_unsigned,
        "recommendation": recommendation,
    }


def get_production_simulation_dashboard_summary():
    latest_run = ProductionSimulationRun.objects.first()
    latest_archive = SimulationEvidenceArchive.objects.first()
    latest_decision = GoNoGoDecision.objects.first()
    latest_staging_run = StagingDeploymentDryRun.objects.first()
    return {
        "run_count": ProductionSimulationRun.objects.count(),
        "latest_run": latest_run,
        "failed_check_count": ProductionSimulationCheck.objects.filter(status=ProductionSimulationCheck.Status.FAILED).count(),
        "warning_check_count": ProductionSimulationCheck.objects.filter(status=ProductionSimulationCheck.Status.WARNING).count(),
        "signoff_pack_count": PilotSignoffPack.objects.count(),
        "unsigned_pack_count": PilotSignoffPack.objects.exclude(status=PilotSignoffPack.Status.SIGNED_OFF).count(),
        "latest_archive": latest_archive,
        "latest_go_no_go": latest_decision,
        "latest_staging_dry_run": latest_staging_run,
        "go_no_go_gate": run_go_no_go_gate(latest_run) if latest_run else None,
    }


def export_production_simulation_report(report_type, actor=None):
    if not can_view_production_simulation(actor):
        raise PermissionDenied("You do not have permission to export production simulation reports.")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="production-simulation-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "checks":
        writer.writerow(["run", "reference", "category", "title", "status", "severity", "expected", "actual", "evidence"])
        for check in ProductionSimulationCheck.objects.select_related("simulation_run")[:3000]:
            writer.writerow([check.simulation_run.run_reference, check.check_reference, check.category, check.title, check.status, check.severity, check.expected_result, check.actual_result, check.evidence_reference])
    elif report_type == "signoff-packs":
        writer.writerow(["reference", "title", "type", "status", "owner_role", "reviewer_role", "signed_off_at"])
        for pack in PilotSignoffPack.objects.all()[:1000]:
            writer.writerow([pack.pack_reference, pack.title, pack.pack_type, pack.status, pack.owner_role, pack.reviewer_role, pack.signed_off_at])
    elif report_type == "signoff-items":
        writer.writerow(["reference", "pack", "category", "title", "status", "severity", "evidence_required"])
        for item in PilotSignoffItem.objects.select_related("signoff_pack")[:3000]:
            writer.writerow([item.item_reference, item.signoff_pack.pack_reference, item.category, item.title, item.status, item.severity, item.evidence_required])
    elif report_type == "archives":
        writer.writerow(["reference", "run", "status", "filename", "checksum", "generated_at", "downloaded_at"])
        for archive in SimulationEvidenceArchive.objects.select_related("production_simulation_run")[:1000]:
            writer.writerow([archive.archive_reference, archive.production_simulation_run.run_reference if archive.production_simulation_run else "", archive.status, archive.filename, archive.checksum_sha256, archive.generated_at, archive.downloaded_at])
    elif report_type == "go-no-go":
        writer.writerow(["reference", "run", "title", "scope", "status", "submitted_at", "approved_at", "rejected_at"])
        for decision in GoNoGoDecision.objects.select_related("production_simulation_run")[:1000]:
            writer.writerow([decision.decision_reference, decision.production_simulation_run.run_reference, decision.decision_title, decision.go_live_scope, decision.status, decision.submitted_at, decision.approved_at, decision.rejected_at])
    elif report_type == "decisions":
        writer.writerow(["date", "type", "actor", "run", "pack", "item", "archive", "go_no_go", "previous", "new", "reason", "notes"])
        for decision in ProductionSimulationDecision.objects.select_related("actor", "production_simulation_run", "signoff_pack", "signoff_item", "evidence_archive", "go_no_go_decision")[:3000]:
            writer.writerow([
                decision.decision_date,
                decision.decision_type,
                decision.actor.email if decision.actor else "",
                decision.production_simulation_run.run_reference if decision.production_simulation_run else "",
                decision.signoff_pack.pack_reference if decision.signoff_pack else "",
                decision.signoff_item.item_reference if decision.signoff_item else "",
                decision.evidence_archive.archive_reference if decision.evidence_archive else "",
                decision.go_no_go_decision.decision_reference if decision.go_no_go_decision else "",
                decision.previous_status,
                decision.new_status,
                decision.reason,
                decision.notes,
            ])
    else:
        writer.writerow(["reference", "title", "type", "status", "started_at", "completed_at", "summary"])
        for run in ProductionSimulationRun.objects.all()[:1000]:
            writer.writerow([run.run_reference, run.title, run.simulation_type, run.status, run.started_at, run.completed_at, run.overall_summary])
    target = ProductionSimulationRun.objects.first() or Fund.objects.first()
    if target:
        _audit("production simulation report exported", target, actor=actor, after_state={"report_type": report_type})
    return response


def production_simulation_status_context():
    latest_run = ProductionSimulationRun.objects.first()
    return {
        "summary": get_production_simulation_dashboard_summary(),
        "latest_route": RoutePermissionCheckRun.objects.first(),
        "latest_clean": CleanPilotDatasetRun.objects.first(),
        "latest_integrity": IntegrityRun.objects.first(),
        "latest_backup": BackupRecord.objects.first(),
        "latest_restore": RestoreTestRecord.objects.first(),
        "latest_production_preflight": ProductionPreflightCheck.objects.first(),
        "latest_staging_dry_run": StagingDeploymentDryRun.objects.first(),
        "ledger_transaction_count": LedgerTransaction.objects.count(),
        "latest_run": latest_run,
        "gate": run_go_no_go_gate(latest_run) if latest_run else None,
    }
