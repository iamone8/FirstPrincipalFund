"""M33 manual, read-only pilot evidence. No tunnel control or financial posting."""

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

from accounts.models import MemberProfile, SecurityPolicySetting
from accounts.security import user_has_enabled_2fa
from . import live_access as live
from . import local_access_windows as law
from .models import (
    CloudflareAccessEvidence, LocalAccessWindow, LocalAccessWindowPreflightRun,
    LocalHostingProfile, ThreeUserAccessReview, ThreeUserPilotCheck,
    ThreeUserPilotParticipant, ThreeUserPilotRun, ThreeUserPilotSignoff,
)

DESIGNATIONS = ("founder", "user_a", "user_b")
MEMBER_ROLES = {"Founder Member", "Read-Only Member"}
PREFLIGHT_AGE = timedelta(minutes=30)
ACCESS_AGE = timedelta(hours=24)
DASHBOARD_ASSETS = (
    "fund/css/dashboard-v2.css", "fund/js/dashboard-v2.js",
    "nobleui/vendors/apexcharts/apexcharts.min.js",
)
SHARED_CHECKS = {
    "access_policy": ("pre", "Exactly the three designated identities are included in Cloudflare Access; no wildcard or bypass."),
    "emergency_plan": ("pre", "Operator can manually stop cloudflared and test fresh external unreachability; no alternate ingress."),
    "access_frontdoor": ("live", "Cloudflare Access appeared before Django in a clean external browser."),
    "unapproved_denied": ("live", "An identity outside the exact three-person Cloudflare allowlist was denied."),
    "https": ("live", "The external browser used the exact HTTPS portal hostname."),
    "no_alternate_ingress": ("live", "No alternate public ingress was discovered during the operator review."),
    "static_assets": ("live", "Login and authenticated CSS, JS, logo, favicon and video loaded."),
    "no_proxy_errors": ("live", "No unexpected proxy or application errors were observed."),
    "dashboard_v2": ("live", "The accepted Dashboard V2 was visibly active."),
    "tunnel_stopped": ("shutdown", "Operator manually stopped Cloudflare Tunnel/the cloudflared Windows service."),
    "external_unreachable": ("shutdown", "A fresh external request did not reach Django; no cached or FPF closed-window page was used as proof."),
    "incidents_reviewed": ("shutdown", "Operator reviewed all pilot incidents after manual tunnel shutdown."),
}
USER_CHECKS = {
    "cloudflare_otp": "This participant completed their own Cloudflare One-Time PIN before Django.",
    "styled_login": "This participant received the styled Django login page.",
    "invalid_password": "This participant's invalid password was rejected.",
    "password_csrf": "This participant's own correct password passed CSRF and advanced to TOTP.",
    "totp_challenge": "This participant received a separate Django TOTP challenge.",
    "invalid_totp": "This participant's invalid TOTP was rejected.",
    "valid_totp": "This participant's own valid TOTP reached the dashboard.",
    "identity_role": "The authenticated application identity and role matched this designation.",
    "dashboard_v2": "This participant received the accepted Dashboard V2.",
    "portfolio_scope": "Portfolio Value used only this role's authorized fund NAV or own closed member value.",
    "profit_scope": "Total Profits used only authorized published data; Not published was accepted when none existed.",
    "participant_disclosure": "Participant disclosure, including HTML/source/JSON, matched existing financial-view permissions.",
    "contribution_scope": "Investment amounts, monthly sparkline, JSON and View all target used the authorized contribution scope only.",
    "insights": "Insights contained only permitted records and links.",
    "search": "Global search did not reveal unauthorized member or internal records.",
    "own_documents": "Own permitted statements/documents loaded, or their genuine empty state was confirmed.",
    "protected_download": "Authorized existing downloads worked and unauthorized requests were denied; no file was generated externally.",
    "contribution_write_denied": "A non-destructive crafted contribution mutation request was denied externally.",
    "ledger_write_denied": "A non-destructive crafted ledger/financial mutation request was denied externally.",
    "governance_write_denied": "A non-destructive crafted governance mutation request was denied externally.",
    "member_admin_write_denied": "A non-destructive crafted member-administration mutation request was denied externally.",
    "read_only_ui": "Read-only status was visible and the dashboard did not offer Record contribution.",
    "logout": "Logout invalidated this participant's Django session.",
}
ISOLATION_CHECKS = {
    "other_profile_denied": "Altered account/profile IDs and query parameters did not expose the other pilot member.",
    "other_contributions_denied": "Altered ledger/history/schedule IDs did not expose the other pilot member's contributions.",
    "other_statement_denied": "The other pilot member's statement IDs and direct URLs were denied.",
    "other_document_denied": "The other pilot member's protected document/download URLs were denied.",
    "other_dashboard_hidden": "The other pilot member's holding and contribution data were absent from dashboard HTML, source and JSON.",
    "other_search_hidden": "Search terms for the other pilot member's private records returned no unauthorized results.",
    "admin_denied": "Founder/admin operational routes were denied to this ordinary member.",
    "other_modules_denied": "Other-member withdrawal, distribution, loan and member-specific investment routes respected object permissions.",
}


def is_three_user_pilot(window):
    return hasattr(window, "three_user_pilot")


def required_checks():
    rows = [("shared", code, phase, text) for code, (phase, text) in SHARED_CHECKS.items()]
    for scope in DESIGNATIONS:
        rows.extend((scope, code, "live", text) for code, text in USER_CHECKS.items())
        if scope != "founder":
            rows.extend((scope, code, "live", text) for code, text in ISOLATION_CHECKS.items())
    return rows


def _manage(actor):
    live._manage(actor)


def _run(window):
    if window.founder_pilot or not is_three_user_pilot(window):
        raise ValidationError("Use a dedicated M33 window; M31/M32 evidence is not changed.")
    return window.three_user_pilot


def _event(window, actor, action, state=None):
    live._event(window, actor, "M33 " + action, state)


def _totp_ready(user):
    return bool(user_has_enabled_2fa(user) and user.two_factor.confirmed_at)


def _identity_errors(users):
    errors = []
    if set(users) != set(DESIGNATIONS) or len(users) != 3:
        return ["Exactly Founder, User A and User B are required."]
    if len({user.pk for user in users.values()}) != 3:
        errors.append("Three separate application accounts are required.")
    emails = [user.email.strip().lower() for user in users.values()]
    if len(set(emails)) != 3 or not all(emails):
        errors.append("Three unique email identities are required.")
    for designation, user in users.items():
        profile = getattr(user, "profile", None)
        role = profile.role.name if profile and profile.role else ""
        if not user.is_active or not profile or profile.status != MemberProfile.Status.ACTIVE:
            errors.append(f"{designation}: active user and active member profile are required.")
        if not user.has_usable_password():
            errors.append(f"{designation}: a separately prepared password is required.")
        if designation == "founder":
            if user.email.strip().lower() != live.FOUNDER_EMAIL or role != "Founder Admin" or not user.is_staff or not user.is_superuser:
                errors.append("Founder must be the existing legitimate M32 Founder Admin.")
        elif role not in MEMBER_ROLES or user.is_superuser or user.is_staff:
            errors.append(f"{designation}: an ordinary Founder Member or Read-Only Member without staff/superuser rights is required for isolation testing.")
    # Equality catches copied credential records; separate-password use also requires operator attestation.
    if len({user.password for user in users.values()}) != 3:
        errors.append("Copied/shared password records are prohibited.")
    return errors


def participant_readiness(run):
    rows = list(run.participants.select_related("user__profile__role", "user__two_factor", "allowance"))
    users = {row.designation: row.user for row in rows}
    errors = _identity_errors(users)
    if len(rows) != 3 or run.window.allowed_users.count() != 3:
        errors.append("The exact application allowlist must contain three users.")
    for row in rows:
        profile = getattr(row.user, "profile", None)
        allowance = row.allowance
        if (row.inclusion_status != "approved" or allowance.window_id != run.window_id
                or allowance.user_id != row.user_id or allowance.member_id != getattr(profile, "pk", None)
                or allowance.status != "approved" or not allowance.can_access_member_portal
                or allowance.can_submit_requests or not allowance.approved_by_id or not allowance.approved_at
                or row.email_at_creation != row.user.email.strip().lower()
                or allowance.email.strip().lower() != row.email_at_creation
                or not profile or profile.role.name != row.role_at_creation):
            errors.append(f"{row.designation}: inclusion, identity or role no longer matches the approved participant.")
        if not _totp_ready(row.user):
            errors.append(f"{row.designation}: confirmed enabled TOTP is required.")
    secrets = [row.user.two_factor.secret.strip().upper() for row in rows if _totp_ready(row.user)]
    if len(secrets) != 3 or len(set(secrets)) != 3:
        errors.append("Three separately enrolled TOTP devices are required.")
    return {"passed": not errors, "errors": errors}


@transaction.atomic
def create_three_user_pilot(actor, users, *, profile=None, planned_start_at=None, planned_end_at=None):
    _manage(actor)
    errors = _identity_errors(users)
    if errors:
        raise ValidationError(errors)
    profile = profile or law.get_active_local_hosting_profile()
    if not profile or not profile.is_active or profile.hostname != live.HOSTNAME:
        raise ValidationError("An active portal hosting profile is required.")
    list(LocalHostingProfile.objects.filter(hostname=live.HOSTNAME).order_by("pk").select_for_update())
    if LocalAccessWindow.objects.filter(status__in=["open", "closing"]).exists():
        raise ValidationError("Another access window is open or closing.")
    if LocalAccessWindow.objects.filter(founder_pilot=True).exclude(status__in=["finalised", "cancelled"]).exists():
        raise ValidationError("Finish the existing Founder pilot before preparing M33.")
    if ThreeUserPilotRun.objects.exclude(window__status__in=["finalised", "cancelled"]).exists():
        raise ValidationError("Finish or cancel the existing M33 pilot before creating a fresh one.")
    start = planned_start_at or timezone.now()
    end = planned_end_at or start + timedelta(hours=2)
    if timezone.is_naive(start) or timezone.is_naive(end) or end <= start or end <= timezone.now():
        raise ValidationError("Supply an aware, valid planned period ending in the future.")
    window = law.create_local_access_window(actor, profile, {
        "title": "Three-user read-only live pilot", "mode": "read_only",
        "planned_start_at": start, "planned_end_at": end,
    })
    allowances = {scope: law.add_allowed_user(actor, window, user=user, data={"can_download_statements": True})
                  for scope, user in users.items()}
    run = ThreeUserPilotRun.objects.create(reference=law.law_reference("FPF-M33"), window=window, created_by=actor)
    for scope, user in users.items():
        ThreeUserPilotParticipant.objects.create(run=run, user=user, allowance=allowances[scope], designation=scope,
            role_at_creation=user.profile.role.name, email_at_creation=user.email.strip().lower(),
            active_at_creation=user.is_active, totp_confirmed_at_creation=_totp_ready(user))
    _event(window, actor, "pilot created; not approved or opened", {"run": run.reference, "user_count": 3})
    return run


def _access_snapshot(evidence):
    return {name: getattr(evidence, name) for name in (
        "profile_id", "application_name", "application_domain", "approved_user_count",
        "exact_email_allowlist_confirmed", "wildcard_email_rule_confirmed_absent",
        "otp_required_confirmed", "access_method", "session_duration", "verified_by_id", "status",
    )} | {"verified_at": evidence.verified_at.isoformat() if evidence.verified_at else None}


def access_ready(run):
    review = run.access_reviews.select_related("evidence").first()
    if not review:
        return False
    evidence, now = review.evidence, timezone.now()
    participants = dict(run.participants.values_list("designation", "pk"))
    return bool(
        len(participants) == 3 and review.founder_id == participants.get("founder")
        and review.user_a_id == participants.get("user_a") and review.user_b_id == participants.get("user_b")
        and review.no_bypass_confirmed and review.separate_credentials_confirmed
        and now - ACCESS_AGE <= review.verified_at <= now < review.expires_at
        and review.expires_at >= run.window.planned_end_at
        and evidence.pk == run.window.cloudflare_access_evidence_id
        and evidence.profile_id == run.window.profile_id
        and evidence.application_domain == live.HOSTNAME
        and evidence.application_name == law.DEFAULT_ACCESS_APP
        and evidence.status == "verified" and evidence.approved_user_count == 3
        and evidence.exact_email_allowlist_confirmed and evidence.wildcard_email_rule_confirmed_absent
        and evidence.otp_required_confirmed and evidence.access_method.strip().upper() == "OTP"
        and evidence.session_duration.strip() and evidence.verified_by_id
        and evidence.verified_at and now - ACCESS_AGE <= evidence.verified_at <= now
        and review.evidence_snapshot == _access_snapshot(evidence)
    )


@transaction.atomic
def record_access_review(run, actor, evidence, *, confirmed_by_operator=False, no_bypass=False, separate_credentials=False):
    _manage(actor)
    run = ThreeUserPilotRun.objects.select_for_update().select_related("window").get(pk=run.pk)
    if run.status != "pending" or run.window.status not in {"draft", "scheduled", "preflight_failed"}:
        raise ValidationError("Review Access evidence before pilot approval.")
    if not all((confirmed_by_operator, no_bypass, separate_credentials)):
        raise ValidationError("Explicit exact-three-user, no-bypass and separate-credential attestations are required.")
    participants = {row.designation: row for row in run.participants.all()}
    if set(participants) != set(DESIGNATIONS):
        raise ValidationError("The three participants must exist first.")
    run.window.cloudflare_access_evidence = evidence
    run.window.save(update_fields=["cloudflare_access_evidence", "updated_at"])
    review = ThreeUserAccessReview.objects.create(run=run, evidence=evidence,
        founder=participants["founder"], user_a=participants["user_a"], user_b=participants["user_b"],
        no_bypass_confirmed=True, separate_credentials_confirmed=True, verified_by=actor,
        expires_at=timezone.now() + ACCESS_AGE, evidence_snapshot=_access_snapshot(evidence))
    if not access_ready(run):
        raise ValidationError("Current verified exact-three-user OTP Access evidence with documented session duration is required.")
    _event(run.window, actor, "exact Access allowlist reviewed", {"review_id": review.pk, "evidence_id": evidence.pk})
    return review


def check_results(run):
    return {(row.scope, row.code): row.result for row in run.checks.order_by("recorded_at", "pk")}


def _passed(run, codes):
    results = check_results(run)
    return all(results.get(("shared", code)) == "passed" for code in codes)


def verified_backup(window, phase, record_id=None):
    earliest = max(window.created_at, (window.actual_opened_at or timezone.now()) - ACCESS_AGE)
    if phase == "post_window":
        stop = _run(window).checks.filter(scope="shared", code="tunnel_stopped", result="passed").order_by("-recorded_at").first()
        if not stop:
            return False
        earliest = stop.recorded_at
    now = timezone.now()
    for evidence in window.backup_evidence.filter(phase=phase, status="verified").select_related("backup_record"):
        record = evidence.backup_record
        if record_id is not None and evidence.backup_record_id != record_id:
            continue
        if (not record or record.status not in {"verified", "restored_tested"} or record.backup_type not in {"database", "full"}
                or not record.completed_at or not earliest <= record.completed_at <= now
                or not record.verified_at or not record.completed_at <= record.verified_at <= now
                or not record.checksum_sha256):
            continue
        path = (Path(record.storage_location) / record.filename).resolve()
        if Path(settings.BACKUP_ROOT).resolve() not in path.parents or not path.is_file():
            continue
        try:
            with path.open("rb") as stream:
                checksum = hashlib.file_digest(stream, "sha256").hexdigest()
            if checksum == record.checksum_sha256 and path.stat().st_size == record.file_size_bytes:
                return True
        except OSError:
            continue
    return False


@transaction.atomic
def record_backup(run, actor, record, phase):
    _manage(actor)
    run = ThreeUserPilotRun.objects.select_for_update().select_related("window").get(pk=run.pk)
    allowed = {"pre_window": {"draft", "scheduled", "preflight_failed", "ready_to_open"}, "post_window": {"open", "closing"}}
    if run.status != "pending" or run.window.status not in allowed.get(phase, set()):
        raise ValidationError("Backup phase does not match the pilot lifecycle.")
    evidence = law.create_backup_evidence(actor, run.window, phase, {"backup_record": record, "status": "verified",
        "backup_file_reference": record.backup_reference, "checksum": record.checksum_sha256, "size_bytes": record.file_size_bytes})
    if not verified_backup(run.window, phase, record.pk):
        raise ValidationError("A current verified database/full backup with matching protected checksum is required.")
    _event(run.window, actor, "verified backup linked", {"phase": phase, "backup_id": record.pk})
    return evidence


def dashboard_static_ready():
    root = Path(settings.STATIC_ROOT)
    return live.static_readiness() and all((root / asset).is_file() and (root / asset).stat().st_size for asset in DASHBOARD_ASSETS)


def preflight_payload(window):
    run = _run(window)
    now = timezone.now()
    checks = {key: item["status"] == "passed" for key, item in law.local_online_settings_check_payload()["checks"].items()}
    checks.update({
        "exact_hostname": window.profile.is_active and window.profile.hostname == live.HOSTNAME == settings.LOCAL_ACCESS_WINDOW_HOSTNAME,
        "exact_tunnel_and_app": window.profile.tunnel_name == settings.LOCAL_ACCESS_WINDOW_TUNNEL_NAME == law.DEFAULT_TUNNEL_NAME
            and window.profile.access_application_name == settings.LOCAL_ACCESS_WINDOW_ACCESS_APP_NAME == law.DEFAULT_ACCESS_APP,
        "dashboard_v2_enabled": bool(settings.FEATURE_MINIMAL_DASHBOARD_V2),
        "dashboard_static_ready": dashboard_static_ready(),
        "protected_media_available": Path(settings.PROTECTED_MEDIA_ROOT).is_dir(),
        "backup_root_available": Path(settings.BACKUP_ROOT).is_dir(),
        "security_policy_prepared": SecurityPolicySetting.objects.exists(),
        "read_only_mode": run.read_only and window.mode == "read_only" and not window.external_users_allowed_during_window,
        "exact_three_users": participant_readiness(run)["passed"],
        "current_cloudflare_access": access_ready(run),
        "operator_policy_and_shutdown_plan": _passed(run, ["access_policy", "emergency_plan"]),
        "emergency_checklist": window.emergency_shutdown_required and window.checklist_items.filter(title__icontains="Emergency shutdown", required=True).exists(),
        "scheduled_period": window.planned_start_at < window.planned_end_at and window.planned_end_at > now,
        "no_conflicting_window": not LocalAccessWindow.objects.exclude(pk=window.pk).filter(status__in=["open", "closing"]).exists()
            and not LocalAccessWindow.objects.exclude(pk=window.pk).filter(status__in=["scheduled", "ready_to_open"],
                planned_start_at__lt=window.planned_end_at, planned_end_at__gt=window.planned_start_at).exists(),
        "pre_window_backup": window.pre_window_backup_required and window.post_window_backup_required and verified_backup(window, "pre_window"),
        "no_failed_observations": run.status == "pending" and not run.checks.filter(result="failed").exists(),
        "no_critical_incidents": not window.incidents.filter(severity="critical").exclude(status="resolved").exists(),
    })
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            checks["database"] = cursor.fetchone() == (1,)
        executor = MigrationExecutor(connection)
        checks["migrations_applied"] = not executor.migration_plan(executor.loader.graph.leaf_nodes())
    except Exception:
        checks["database"] = checks["migrations_applied"] = False
    return {"status": "passed" if all(checks.values()) else "failed", "checks": checks,
        "failed_checks": [key for key, passed in checks.items() if not passed],
        "participant_errors": participant_readiness(run)["errors"], "manual_browser_verified": False}


@transaction.atomic
def run_preflight(window, actor):
    _manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    if window.status not in {"draft", "scheduled", "preflight_failed", "ready_to_open"}:
        raise ValidationError("Run M33 preflight before opening.")
    payload = preflight_payload(window)
    result = LocalAccessWindowPreflightRun.objects.create(run_reference=law.law_reference("FPF-M33-PRE"),
        window=window, profile=window.profile, status=payload["status"], critical_failures=len(payload["failed_checks"]),
        checks_json={"three_user_pilot": payload}, command_output="Machine checks only; no manual observation marked passed.", created_by=actor)
    _event(window, actor, "preflight recorded", payload)
    return result


def require_ready(window):
    run = _run(window)
    latest = window.preflight_runs.first()
    if (not latest or latest.status != "passed" or "three_user_pilot" not in latest.checks_json
            or not timezone.now() - PREFLIGHT_AGE <= latest.created_at <= timezone.now()):
        raise ValidationError("A passing M33 preflight within 30 minutes is required; no risk bypass.")
    payload = preflight_payload(window)
    if run.status != "pending" or payload["status"] != "passed":
        raise ValidationError("Non-waivable M33 blockers: " + ", ".join(payload["failed_checks"]))


@transaction.atomic
def record_check(run, actor, scope, code, result, confirmed_by_operator=False):
    _manage(actor)
    run = ThreeUserPilotRun.objects.select_for_update().select_related("window").get(pk=run.pk)
    window = LocalAccessWindow.objects.select_for_update().get(pk=run.window_id)
    catalogue = {(scope, code): (phase, text) for scope, code, phase, text in required_checks()}
    if not confirmed_by_operator or (scope, code) not in catalogue or result not in {"passed", "failed"} or run.status != "pending":
        raise ValidationError("A pending M33 run, known check, actual result and explicit operator confirmation are required.")
    phase, text = catalogue[(scope, code)]
    allowed = {"pre": {"draft", "scheduled", "preflight_failed", "ready_to_open"}, "live": {"open"}, "shutdown": {"open", "closing"}}
    late_failure = phase == "live" and result == "failed" and window.status in {"closing", "closed"} and window.actual_opened_at
    if window.status not in allowed[phase] and not late_failure:
        raise ValidationError("Observation does not match the window lifecycle; late passes are prohibited.")
    previous = run.checks.filter(scope=scope, code=code).order_by("-attempt").first()
    if previous and (phase != "shutdown" or previous.result == "passed"):
        raise ValidationError("Observation is immutable. Retry live testing using a fresh pilot.")
    if code in {"external_unreachable", "incidents_reviewed"} and not _passed(run, ["tunnel_stopped"]):
        raise ValidationError("Record manual tunnel stop first.")
    participant = run.participants.get(designation=scope) if scope != "shared" else None
    check = ThreeUserPilotCheck.objects.create(run=run, participant=participant, scope=scope, code=code,
        attempt=previous.attempt + 1 if previous else 1, result=result, attestation=text, recorded_by=actor)
    if window.status == "open" and (result == "failed" or code == "tunnel_stopped"):
        window.status = "closing"
        window.save(update_fields=["status", "updated_at"])
    _event(window, actor, "operator observation recorded", {"scope": scope, "code": code, "result": result, "late_failure": bool(late_failure)})
    return check


@transaction.atomic
def begin_shutdown(window, actor):
    _manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    _run(window)
    if window.status != "open":
        raise ValidationError("Only an open M33 window can begin shutdown.")
    window.status = "closing"
    window.save(update_fields=["status", "updated_at"])
    _event(window, actor, "closing; operator must stop cloudflared manually")
    return window


def require_closure(window):
    run = _run(window)
    if not window.actual_opened_at or not _passed(run, ["tunnel_stopped", "external_unreachable", "incidents_reviewed"]):
        raise ValidationError("Manual tunnel stop, fresh external unreachability and incident review are mandatory.")
    if not verified_backup(window, "post_window"):
        raise ValidationError("A verified post-shutdown backup is mandatory.")
    if window.incidents.exclude(status="resolved").exists():
        raise ValidationError("Resolve recorded incidents before closing/signoff.")


@transaction.atomic
def complete_verification(run, actor, *, failed_scope=None, failed_check=None, confirmed_by_operator=False):
    _manage(actor)
    run = ThreeUserPilotRun.objects.select_for_update().select_related("window").get(pk=run.pk)
    if run.status != "pending" or run.window.status != "closed":
        raise ValidationError("Close the pending M33 window before completing verification.")
    require_closure(run.window)
    if failed_check is not None:
        phase = next((phase for scope, code, phase, _ in required_checks() if (scope, code) == (failed_scope, failed_check)), None)
        if phase != "live":
            raise ValidationError("Select the actual observed failed live check, not an unreached check.")
        record_check(run, actor, failed_scope, failed_check, "failed", confirmed_by_operator)
    results = check_results(run)
    any_failed = run.checks.filter(result="failed").exists()
    missing = [(scope, code, text) for scope, code, _, text in required_checks() if (scope, code) not in results]
    if not any_failed and (missing or any(result != "passed" for result in results.values())):
        raise ValidationError("Every mandatory shared and per-user check must pass; pending is not passed.")
    if any_failed:
        participants = {row.designation: row for row in run.participants.all()}
        for scope, code, text in missing:
            ThreeUserPilotCheck.objects.create(run=run, participant=participants.get(scope), scope=scope,
                code=code, result="not_performed", attestation=text, recorded_by=actor)
    run.status = "failed" if any_failed else "passed"
    run.completed_at = timezone.now()
    run.completion_snapshot = {"status": run.status, "manual_operator_recorded": True,
        "dashboard_v2_required": True, "external_read_only_required": True,
        "not_performed": [{"scope": scope, "code": code} for scope, code, _ in missing],
        "results": [{"scope": scope, "code": code, "result": result} for (scope, code), result in check_results(run).items()]}
    run.save(update_fields=["status", "completed_at", "completion_snapshot"])
    _event(run.window, actor, "verification completed", {"status": run.status})
    return run


def archive_files(window):
    run = _run(window)
    manifest = {"archive_type": "three_user_read_only_pilot", "window": window.window_reference,
        "run": run.reference, "status": run.status, "generated_at": timezone.now().isoformat(),
        "contains_secrets": False, "raw_files_included": False, "global_external_users_enabled": False}
    payload = {"window": {"reference": window.window_reference, "status": window.status,
        "opened_at": window.actual_opened_at, "closed_at": window.actual_closed_at},
        "participants": list(run.participants.values("id", "user_id", "designation", "role_at_creation",
            "active_at_creation", "totp_confirmed_at_creation", "inclusion_status")),
        "checks": list(run.checks.values("scope", "participant_id", "code", "attempt", "result", "recorded_at")),
        "access_reviews": list(run.access_reviews.values("id", "evidence_id", "founder_id", "user_a_id", "user_b_id", "no_bypass_confirmed", "separate_credentials_confirmed", "verified_at", "expires_at")),
        "preflights": list(window.preflight_runs.values("run_reference", "status", "critical_failures", "created_at")),
        "required_controls": {"dashboard_v2": True, "read_only": True},
        "backups": list(window.backup_evidence.values("backup_record_id", "phase", "status")),
        "completion": run.completion_snapshot}
    files = {"README.txt": "M33 internal operational acceptance only. Manual observations are not independent Cloudflare proof. No emails, credentials, raw media, statements or backups. Signoff follows finalisation.\n",
        "manifest.json": json.dumps(manifest, default=str, indent=2), "verification.json": json.dumps(payload, default=str, indent=2)}
    return files, manifest


def require_archive(window):
    run = _run(window)
    archive = window.evidence_archives.filter(status="generated").first()
    if not run.completed_at or not archive or archive.generated_at < run.completed_at:
        raise ValidationError("Generate a new protected archive after completing M33 verification.")
    if not archive.archive_file or not archive.archive_file.storage.exists(archive.archive_file.name):
        raise ValidationError("Protected M33 archive is unavailable.")
    path = Path(archive.archive_file.path).resolve()
    protected = Path(settings.MEDIA_ROOT).resolve() / "protected" / "local_access_windows"
    if protected not in path.parents:
        raise ValidationError("M33 archive is outside protected storage.")
    with archive.archive_file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != archive.checksum:
            raise ValidationError("M33 archive checksum mismatch.")
    return archive


@transaction.atomic
def create_signoff(run, actor, confirmed_by_operator=False):
    _manage(actor)
    run = ThreeUserPilotRun.objects.select_for_update().select_related("window").get(pk=run.pk)
    if not confirmed_by_operator or run.status != "passed" or run.window.status != "finalised":
        raise ValidationError("Passed verification, finalised window and explicit operator confirmation are required.")
    required = {(scope, code) for scope, code, _, _ in required_checks()}
    results = check_results(run)
    if (set(results) != required or not all(value == "passed" for value in results.values())
            or run.checks.filter(result="failed").exists() or run.participants.count() != 3
            or set(run.participants.values_list("designation", flat=True)) != set(DESIGNATIONS)
            or run.participants.exclude(inclusion_status="approved").exists()):
        raise ValidationError("Every mandatory observation and exactly three approved participants are required.")
    require_closure(run.window)
    archive = require_archive(run.window)
    existing = ThreeUserPilotSignoff.objects.filter(run=run).first()
    if existing:
        return existing
    signoff = ThreeUserPilotSignoff.objects.create(reference=law.law_reference("FPF-M33-SIGNOFF"),
        run=run, archive=archive, signed_by=actor, summary={"run": run.reference, "archive_checksum": archive.checksum,
            "manual_operator_signoff": True, "read_only": True, "user_count": 3, "deploys_or_opens_access": False})
    _event(run.window, actor, "pilot signed off", signoff.summary)
    return signoff
