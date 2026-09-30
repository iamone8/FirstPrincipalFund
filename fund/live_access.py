"""Founder-only manual verification. No Cloudflare calls or tunnel process control."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from accounts.security import user_has_enabled_2fa
from . import local_access_windows as law
from .models import (
    AuditLog, BackupRecord, FounderPilotSignoff, LiveAccessVerificationCheck,
    LiveAccessVerificationRun, LocalAccessWindow, LocalAccessWindowAllowedUser,
    LocalAccessWindowBackupEvidence, LocalAccessWindowDecision,
    LocalAccessWindowPreflightRun, LocalHostingProfile,
)

FOUNDER_EMAIL = "ryanzviuya@gmail.com"
HOSTNAME = "portal.firstprincipalfund.co.uk"
STATIC_ASSETS = (
    "nobleui/vendors/core/core.css", "nobleui/css/demo_1/style.css",
    "nobleui/fonts/feather-font/css/iconfont.css",
    "nobleui/vendors/flag-icon-css/css/flag-icon.min.css",
    "fund/css/app.css", "nobleui/vendors/core/core.js",
    "nobleui/vendors/feather-icons/feather.min.js", "nobleui/js/template.js",
    "images/brand/fpf_logo.png", "images/brand/favicon-512.png",
    "videos/login_background.mp4",
)
# Only fixed attestations are recorded. No free-text browser logs, cookies or credentials.
CHECKS = {
    "access_policy": ("pre", "Cloudflare policy reviewed: only Founder email, OTP required, no bypass/wildcard rule or alternate public origin."),
    "emergency_plan": ("pre", "Operator can stop the tunnel and verify unreachability; no port forwarding or alternate public ingress."),
    "access_frontdoor": ("live", "Cloudflare Access appeared before Django in a clean browser session."),
    "unapproved_denied": ("live", "An unapproved Cloudflare identity was denied."),
    "founder_otp": ("live", "Founder identity completed Cloudflare One-Time PIN before reaching Django."),
    "styled_login": ("live", "Login CSS, JS, logo, favicon and background loaded completely."),
    "https": ("live", "Browser used the exact HTTPS portal hostname."),
    "invalid_password": ("live", "Invalid Django password was safely rejected."),
    "csrf_login": ("live", "Correct Django password POST succeeded without a CSRF 403 and advanced to TOTP."),
    "totp_challenge": ("live", "Django TOTP challenge appeared."),
    "invalid_totp": ("live", "Invalid TOTP was rejected."),
    "valid_totp": ("live", "Valid TOTP was accepted and reached the dashboard."),
    "founder_identity": ("live", "Authenticated identity and role were the sole approved Founder Admin."),
    "dashboard_navigation": ("live", "Dashboard, sidebar and authenticated static assets loaded."),
    "search": ("live", "Permission-aware search worked."),
    "operations": ("live", "Local Access Windows and protected operational pages loaded."),
    "protected_download": ("live", "Authorized protected download worked; anonymous access was denied."),
    "no_proxy_errors": ("live", "No unexpected proxy 403/500 or broken static assets were observed."),
    "logout": ("live", "Django logout invalidated the authenticated session."),
    "tunnel_stopped": ("shutdown", "Operator manually stopped Cloudflare Tunnel."),
    "external_unreachable": ("shutdown", "A fresh external request could no longer reach local Django after tunnel shutdown."),
    "incidents_reviewed": ("shutdown", "Operator reviewed and recorded all pilot incidents."),
}


def _manage(actor):
    law.require_local_access_window_manage(actor)
    if not actor.is_active:
        raise ValidationError("An active Founder Admin is required.")


def _event(window, actor, action, state=None):
    # Audit failure must fail the operational action, not silently lose its evidence.
    AuditLog.objects.create(actor=actor, action=action, model_name="LocalAccessWindow",
                            object_id=str(window.pk), after_state=state or {})
    LocalAccessWindowDecision.objects.create(
        decision_reference=law.law_reference("FPF-LIVE-DEC"), window=window,
        decision_type=LocalAccessWindowDecision.DecisionType.LIVE_VERIFICATION,
        old_status=window.status, new_status=window.status,
        rationale=action, created_by=actor,
    )


def _pilot(window):
    if not window.founder_pilot:
        raise ValidationError("Use a new Founder pilot window, never a historical M31 window.")


def founder_allowlist_ok(window):
    rows = list(window.allowed_users.select_related("user", "member__user", "member__role"))
    if len(rows) != 1:
        return False
    row = rows[0]
    user = row.user
    return bool(user and user.email.lower() == FOUNDER_EMAIL and row.email.lower() == FOUNDER_EMAIL
                and user.is_active and user.is_staff and user.is_superuser
                and row.member and row.member.user_id == user.pk
                and row.member.role.name == "Founder Admin"
                and row.status == LocalAccessWindowAllowedUser.Status.APPROVED)


@transaction.atomic
def create_founder_pilot_window(actor, profile=None):
    _manage(actor)
    profile = profile or law.get_active_local_hosting_profile()
    if not profile or profile.hostname != HOSTNAME or not profile.is_active:
        raise ValidationError("An active portal local-hosting profile is required.")
    LocalHostingProfile.objects.select_for_update().get(pk=profile.pk)
    active = LocalAccessWindow.objects.filter(founder_pilot=True).exclude(
        status__in=["closed", "finalised", "cancelled"]).first()
    if active:
        return active
    founder = get_user_model().objects.filter(email__iexact=FOUNDER_EMAIL, is_active=True).first()
    if not founder or not founder.is_staff or not founder.is_superuser or not law.can_manage_local_access_windows(founder):
        raise ValidationError("The real Founder Admin account must already be provisioned.")
    window = law.create_local_access_window(actor, profile, {
        "title": "Founder-only live access pilot", "planned_start_at": timezone.now(),
        "planned_end_at": timezone.now() + timedelta(hours=2),
        "mode": LocalAccessWindow.Mode.ADMIN_MAINTENANCE,
    })
    law.add_allowed_user(actor, window, user=founder)
    window.founder_pilot = True
    window.save(update_fields=["founder_pilot"])
    if not founder_allowlist_ok(window):
        raise ValidationError("Founder profile must have the Founder Admin role.")
    _event(window, actor, "founder pilot created; not approved or opened")
    return window


@transaction.atomic
def create_live_access_verification(window, actor):
    _manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    _pilot(window)
    existing = LiveAccessVerificationRun.objects.filter(window=window).first()
    if existing:
        return existing
    if window.status not in {"scheduled", "draft", "preflight_failed"}:
        raise ValidationError("Create verification before approving or opening the pilot.")
    run = LiveAccessVerificationRun.objects.create(reference=law.law_reference("FPF-LIVE"), window=window, created_by=actor)
    _event(window, actor, "manual live verification created", {"reference": run.reference})
    return run


def _passed(window, codes):
    run = LiveAccessVerificationRun.objects.filter(window=window).first()
    results = dict(run.checks.order_by("recorded_at", "pk").values_list("code", "passed")) if run else {}
    return all(results.get(code) is True for code in codes)


@transaction.atomic
def attach_pilot_access_evidence(window, actor, evidence):
    _manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    _pilot(window)
    if window.status not in {"draft", "scheduled", "preflight_failed"} or evidence.profile_id != window.profile_id:
        raise ValidationError("Attach same-profile Access evidence before pilot approval.")
    window.cloudflare_access_evidence = evidence
    window.save(update_fields=["cloudflare_access_evidence", "updated_at"])
    _event(window, actor, "founder pilot Access evidence linked", {"evidence_id": evidence.pk})
    return window


def static_readiness():
    if settings.DEBUG or "whitenoise.middleware.WhiteNoiseMiddleware" not in settings.MIDDLEWARE:
        return False
    root = Path(settings.STATIC_ROOT).resolve()
    if any(root == Path(path).resolve() or root in Path(path).resolve().parents
           or Path(path).resolve() in root.parents
           for path in [settings.MEDIA_ROOT, settings.PROTECTED_MEDIA_ROOT, settings.BACKUP_ROOT]):
        return False
    if not all((root / asset).is_file() and (root / asset).stat().st_size for asset in STATIC_ASSETS):
        return False
    # HTTP serving is tested separately; this read-only gate checks collected assets.
    return settings.STATIC_URL in {"static/", "/static/"}


def verified_backup(window, phase, record_id=None):
    earliest = max(window.created_at, (window.actual_opened_at or timezone.now()) - timedelta(hours=24))
    if phase == "post_window":
        check = LiveAccessVerificationCheck.objects.filter(run__window=window, code="tunnel_stopped", passed=True).first()
        if not check:
            return False
        earliest = check.recorded_at
    evidence_rows = window.backup_evidence.filter(phase=phase, status="verified")
    if record_id is not None:
        evidence_rows = evidence_rows.filter(backup_record_id=record_id)
    for evidence in evidence_rows.select_related("backup_record"):
        record = evidence.backup_record
        if not record or record.status not in {"verified", "restored_tested"} or record.backup_type not in {"database", "full"}:
            continue
        if not record.completed_at or record.completed_at < earliest or record.completed_at > timezone.now() or not record.verified_at or not record.checksum_sha256:
            continue
        path = (Path(record.storage_location) / record.filename).resolve()
        if Path(settings.BACKUP_ROOT).resolve() not in path.parents or not path.is_file():
            continue
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum == record.checksum_sha256 and path.stat().st_size == record.file_size_bytes:
            return True
    return False


@transaction.atomic
def record_pilot_backup(window, actor, record, phase):
    _manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    _pilot(window)
    phases = {"pre_window": {"draft", "scheduled", "preflight_failed", "ready_to_open"},
              "post_window": {"open", "closing"}}
    if phase not in phases or window.status not in phases[phase]:
        raise ValidationError("Backup phase does not match the pilot lifecycle.")
    evidence = law.create_backup_evidence(actor, window, phase, {
        "backup_record": record, "backup_file_reference": record.backup_reference,
        "status": "verified", "checksum": record.checksum_sha256 or "", "size_bytes": record.file_size_bytes,
    })
    if not verified_backup(window, phase, record.pk):
        raise ValidationError("A current verified database/full backup with a matching protected file checksum is required.")
    _event(window, actor, "verified Founder pilot backup linked", {"phase": phase, "backup_id": record.pk})
    return evidence


def live_preflight_payload(window):
    _pilot(window)
    checks = {key: value["status"] == "passed" for key, value in law.local_online_settings_check_payload()["checks"].items()}
    checks["exact_hostname"] = window.profile.hostname == HOSTNAME == settings.LOCAL_ACCESS_WINDOW_HOSTNAME
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            checks["database"] = cursor.fetchone() == (1,)
        executor = MigrationExecutor(connection)
        checks["migrations_applied"] = not executor.migration_plan(executor.loader.graph.leaf_nodes())
    except Exception:
        checks["database"] = checks["migrations_applied"] = False
    checks["static_readiness"] = static_readiness()
    checks["protected_media_available"] = Path(settings.PROTECTED_MEDIA_ROOT).is_dir()
    checks["pre_window_backup"] = verified_backup(window, "pre_window")
    checks["founder_only_allowlist"] = founder_allowlist_ok(window)
    founder = get_user_model().objects.filter(email__iexact=FOUNDER_EMAIL).first()
    checks["founder_confirmed_2fa"] = bool(founder and user_has_enabled_2fa(founder) and founder.two_factor.confirmed_at)
    evidence = window.cloudflare_access_evidence
    checks["cloudflare_access_evidence"] = bool(evidence and evidence.profile_id == window.profile_id
        and evidence.application_domain == HOSTNAME and evidence.application_name == settings.LOCAL_ACCESS_WINDOW_ACCESS_APP_NAME
        and evidence.status == "verified" and evidence.approved_user_count == 1
        and evidence.exact_email_allowlist_confirmed and evidence.wildcard_email_rule_confirmed_absent and evidence.otp_required_confirmed)
    checks["operator_policy_and_shutdown_plan"] = _passed(window, ["access_policy", "emergency_plan"])
    checks["emergency_checklist"] = window.checklist_items.filter(title__icontains="Emergency shutdown", required=True).exists()
    checks["no_conflicting_window"] = not LocalAccessWindow.objects.exclude(pk=window.pk).filter(status__in=["open", "closing"]).exists()
    checks["scheduled_period"] = window.planned_end_at > timezone.now()
    checks["no_failed_manual_checks"] = not LiveAccessVerificationCheck.objects.filter(run__window=window, passed=False).exists()
    return {"status": "passed" if all(checks.values()) else "failed", "checks": checks,
            "failed_checks": [name for name, passed in checks.items() if not passed], "manual_browser_verified": False}


@transaction.atomic
def run_live_access_preflight(window, actor):
    _manage(actor)
    window = LocalAccessWindow.objects.select_for_update(of=("self",)).select_related("profile", "cloudflare_access_evidence").get(pk=window.pk)
    if window.status not in {"draft", "scheduled", "preflight_failed", "ready_to_open"}:
        raise ValidationError("Run preflight before opening; historical window evidence is not rewritten.")
    payload = live_preflight_payload(window)
    run = LocalAccessWindowPreflightRun.objects.create(
        run_reference=law.law_reference("FPF-LIVE-PREFLIGHT"), window=window, profile=window.profile,
        status=payload["status"], critical_failures=len(payload["failed_checks"]), checks_json={"live_pilot": payload},
        command_output="Machine checks only. No tunnel or browser validation performed.", created_by=actor)
    _event(window, actor, "founder pilot preflight recorded", payload)
    return run


def require_pilot_ready(window):
    latest = window.preflight_runs.first()
    if not latest or "live_pilot" not in latest.checks_json or latest.status != "passed" or latest.created_at < timezone.now() - timedelta(minutes=30):
        raise ValidationError("A passing M32 preflight within 30 minutes is required; no accepted-risk bypass.")
    payload = live_preflight_payload(window)
    if payload["status"] != "passed":
        raise ValidationError("Non-waivable pilot blockers: " + ", ".join(payload["failed_checks"]))


@transaction.atomic
def record_live_access_check(run, actor, code, passed, confirmed_by_operator=False):
    _manage(actor)
    run = LiveAccessVerificationRun.objects.select_for_update().select_related("window").get(pk=run.pk)
    window = LocalAccessWindow.objects.select_for_update().get(pk=run.window_id)
    if not confirmed_by_operator or code not in CHECKS or run.status != "pending":
        raise ValidationError("A pending run, known check and explicit operator confirmation are required.")
    phase, attestation = CHECKS[code]
    allowed = {"pre": {"scheduled", "draft", "preflight_failed", "ready_to_open"}, "live": {"open"}, "shutdown": {"open", "closing"}}
    # Operators may shut down first and report a failure later, never a late pass.
    late_failure = (phase == "live" and passed is False and window.status in {"closing", "closed"}
                    and window.actual_opened_at is not None)
    if window.status not in allowed[phase] and not late_failure:
        raise ValidationError("This check cannot be recorded in the current window phase.")
    if phase != "shutdown" and run.checks.filter(code=code).exists():
        raise ValidationError("Check evidence is immutable. A failed attempt requires a new pilot, not overwritten evidence.")
    if code == "external_unreachable" and not _passed(window, ["tunnel_stopped"]):
        raise ValidationError("Record the manual tunnel stop before verifying external unreachability.")
    check = LiveAccessVerificationCheck.objects.create(run=run, code=code, passed=passed,
        attestation=attestation, recorded_by=actor)
    if window.status == "open" and (code == "tunnel_stopped" or not passed):
        window.status = "closing"
        window.save(update_fields=["status", "updated_at"])
    _event(window, actor, "operator live check recorded", {
        "code": code, "passed": passed, "reported_after_open_phase": late_failure,
    })
    return check


def require_pilot_closure(window):
    if not _passed(window, ["tunnel_stopped", "external_unreachable", "incidents_reviewed"]):
        raise ValidationError("Manual shutdown, external unreachability and incident review are non-waivable.")
    if not verified_backup(window, "post_window"):
        raise ValidationError("A verified post-shutdown backup is required; no accepted-risk bypass.")
    if window.incidents.exclude(status="resolved").exists():
        raise ValidationError("Resolve recorded pilot incidents before closing/signoff.")


@transaction.atomic
def begin_pilot_shutdown(window, actor):
    _manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    _pilot(window)
    if window.status != "open":
        raise ValidationError("Only an open pilot can begin shutdown.")
    window.status = "closing"
    window.save(update_fields=["status", "updated_at"])
    _event(window, actor, "founder pilot closing; operator must stop tunnel manually")
    return window


@transaction.atomic
def complete_live_access_verification(run, actor, *, failed_check=None, confirmed_by_operator=False):
    _manage(actor)
    run = LiveAccessVerificationRun.objects.select_for_update().select_related("window").get(pk=run.pk)
    if run.status != "pending":
        raise ValidationError("Verification already completed.")
    if run.window.status not in {"closed", "finalised"}:
        raise ValidationError("Close the window with shutdown evidence before completing verification.")
    require_pilot_closure(run.window)
    if failed_check is not None:
        if failed_check not in CHECKS or CHECKS[failed_check][0] != "live":
            raise ValidationError("Select the observed failed live check; unreached checks must remain unrecorded.")
        record_live_access_check(run, actor, failed_check, False, confirmed_by_operator)
    results = dict(run.checks.order_by("recorded_at", "pk").values_list("code", "passed"))
    any_failed = run.checks.filter(passed=False).exists()
    if not any_failed and set(results) != set(CHECKS):
        raise ValidationError("All manual browser checks must be recorded; pending is not passed.")
    run.status = "passed" if not any_failed and set(results) == set(CHECKS) and all(results.values()) else "failed"
    run.completed_at = timezone.now()
    run.completion_snapshot = {"checks": results, "operator_recorded": True, "window_closed": True,
                               "pending_checks": [code for code in CHECKS if code not in results]}
    run.save(update_fields=["status", "completed_at", "completion_snapshot"])
    _event(run.window, actor, "live verification completed", {"status": run.status})
    return run


def pilot_archive_files(window):
    _pilot(window)
    run = LiveAccessVerificationRun.objects.filter(window=window).first()
    # An explicit allowlist: never include old free-text logs, uploaded files or raw backups.
    manifest = {"archive_type": "founder_live_pilot", "window": window.window_reference,
        "verification": run.reference if run else None, "status": run.status if run else "pending",
        "generated_at": timezone.now().isoformat(), "contains_secrets": False,
        "raw_files_included": False, "external_users_allowed": False}
    payload = {"window": {"reference": window.window_reference, "status": window.status,
        "opened_at": window.actual_opened_at, "closed_at": window.actual_closed_at},
        "checks": list(run.checks.values("code", "passed", "attestation", "recorded_at")) if run else [],
        "completion": run.completion_snapshot if run else {},
        "backups": list(window.backup_evidence.values("phase", "status")),
        "preflight": list(window.preflight_runs.values("run_reference", "status", "critical_failures", "created_at"))}
    files = {"README.txt": "Founder-only pilot. Manual operator attestations, not independent Cloudflare verification. No secrets or raw files. Pending/failed checks are not a pilot pass. Signoff is recorded separately after finalisation.\n",
             "manifest.json": json.dumps(manifest, default=str, indent=2),
             "verification.json": json.dumps(payload, default=str, indent=2)}
    return files, manifest


def require_pilot_archive(window):
    run = LiveAccessVerificationRun.objects.filter(window=window).first()
    archive = window.evidence_archives.filter(status="generated").first()
    if not run or not run.completed_at or not archive or archive.generated_at < run.completed_at:
        raise ValidationError("Generate a current protected archive after completing verification.")
    if not archive.archive_file or not archive.archive_file.storage.exists(archive.archive_file.name):
        raise ValidationError("Protected archive is unavailable.")
    with archive.archive_file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != archive.checksum:
            raise ValidationError("Archive checksum mismatch.")
    return archive


@transaction.atomic
def create_founder_pilot_signoff(run, actor, confirmed_by_operator=False):
    _manage(actor)
    run = LiveAccessVerificationRun.objects.select_for_update().select_related("window").get(pk=run.pk)
    if not confirmed_by_operator or run.status != "passed" or run.window.status != "finalised":
        raise ValidationError("Operator confirmation, passed verification and finalised window are required.")
    require_pilot_closure(run.window)
    archive = require_pilot_archive(run.window)
    existing = FounderPilotSignoff.objects.filter(run=run).first()
    if existing:
        return existing
    signoff = FounderPilotSignoff.objects.create(reference=law.law_reference("FPF-PILOT-SIGNOFF"),
        run=run, archive=archive, signed_by=actor,
        summary={"verification": run.reference, "archive_checksum": archive.checksum,
                 "manual_operator_signoff": True, "additional_users_enabled": False})
    _event(run.window, actor, "founder pilot signed off", signoff.summary)
    return signoff
