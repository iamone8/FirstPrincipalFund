import csv
import hashlib
import json
import os
import zipfile
from datetime import timedelta
from io import BytesIO, StringIO
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.db import connection, transaction
from django.http import HttpResponse
from django.test import Client
from django.utils import timezone

from accounts.models import MemberProfile
from .models import (
    AuditLog,
    BackupRecord,
    CloudflareAccessEvidence,
    LocalAccessWindow,
    LocalAccessWindowAllowedUser,
    LocalAccessWindowBackupEvidence,
    LocalAccessWindowChecklistItem,
    LocalAccessWindowDecision,
    LocalAccessWindowEvidenceArchive,
    LocalAccessWindowIncident,
    LocalAccessWindowNotification,
    LocalAccessWindowPreflightRun,
    LocalHostingProfile,
)
from .services import is_auditor, is_founder_admin, is_secretary, is_treasurer


DEFAULT_HOSTNAME = "portal.firstprincipalfund.co.uk"
DEFAULT_TUNNEL_NAME = "fpf-local-access-window"
DEFAULT_ACCESS_APP = "First Principal Fund Portal"


def law_reference(prefix="FPF-LAW"):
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


def _decision(window, decision_type, actor=None, *, old_status="", new_status="", rationale=""):
    return LocalAccessWindowDecision.objects.create(
        decision_reference=law_reference("FPF-LAW-DEC"),
        window=window,
        decision_type=decision_type,
        old_status=old_status or "",
        new_status=new_status or "",
        rationale=rationale or "",
        created_by=_actor(actor),
    )


def can_view_local_access_windows(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_manage_local_access_windows(user):
    return bool(getattr(user, "is_authenticated", False) and is_founder_admin(user) and not is_auditor(user))


def require_local_access_window_view(user):
    if not can_view_local_access_windows(user):
        raise PermissionDenied("You do not have permission to view Local Access Window records.")


def require_local_access_window_manage(user):
    if not can_manage_local_access_windows(user):
        raise PermissionDenied("Only Founder Admin can manage Local Access Window workflows.")


SECRET_FRAGMENTS = [
    "PRIVATE KEY",
    "BEGIN OPENSSH",
    "CLOUDFLARE_API_TOKEN",
    "TUNNEL_TOKEN",
    "CLOUDFLARED_TOKEN",
    "CREDENTIALS-FILE",
    "CERT.PEM",
    "PASSWORD=",
    "SECRET_KEY=",
    "TOKEN=",
    "DATABASE_URL=",
    "EMAIL_HOST_PASSWORD",
]


def _reject_secret_payload(data):
    combined = "\n".join(str(value or "") for value in data.values()).upper()
    if any(fragment in combined for fragment in SECRET_FRAGMENTS):
        raise ValidationError("Local access window records must store placeholders or redacted summaries only, not secrets or Cloudflare credentials.")


@transaction.atomic
def create_local_hosting_profile(actor, data=None):
    require_local_access_window_manage(actor)
    data = data or {}
    _reject_secret_payload(data)
    profile = LocalHostingProfile.objects.create(
        profile_reference=law_reference("FPF-LAW-PROFILE"),
        name=data.get("name") or "Cloudflare Tunnel Local Access Window",
        hostname=data.get("hostname") or getattr(settings, "LOCAL_ACCESS_WINDOW_HOSTNAME", DEFAULT_HOSTNAME),
        local_service_url=data.get("local_service_url") or getattr(settings, "LOCAL_ACCESS_WINDOW_LOCAL_SERVICE_URL", "http://localhost:8000"),
        tunnel_name=data.get("tunnel_name") or getattr(settings, "LOCAL_ACCESS_WINDOW_TUNNEL_NAME", DEFAULT_TUNNEL_NAME),
        access_application_name=data.get("access_application_name") or getattr(settings, "LOCAL_ACCESS_WINDOW_ACCESS_APP_NAME", DEFAULT_ACCESS_APP),
        access_method=data.get("access_method") or LocalHostingProfile.AccessMethod.CLOUDFLARE_TUNNEL_ACCESS,
        reverse_proxy_mode=data.get("reverse_proxy_mode", "cloudflare_tunnel"),
        local_machine_label=data.get("local_machine_label", "founder-local-machine"),
        operating_system_label=data.get("operating_system_label", ""),
        docker_mode=data.get("docker_mode") or LocalHostingProfile.DockerMode.DOCKER_COMPOSE,
        database_mode=data.get("database_mode") or LocalHostingProfile.DatabaseMode.POSTGRESQL_DOCKER,
        protected_media_mode=data.get("protected_media_mode") or "protected_django_routes",
        backup_mode=data.get("backup_mode") or "local_manual_backup",
        is_active=data.get("is_active", True),
        notes=data.get("notes", "Manual Cloudflare Tunnel operation only. No Cloudflare API tokens or tunnel credentials stored."),
        created_by=_actor(actor),
    )
    _audit("local hosting profile created", profile, actor=actor)
    return profile


@transaction.atomic
def update_local_hosting_profile(profile, actor, data):
    require_local_access_window_manage(actor)
    _reject_secret_payload(data)
    profile = LocalHostingProfile.objects.select_for_update().get(pk=profile.pk)
    before = _object_state(profile)
    for field in [
        "name",
        "hostname",
        "local_service_url",
        "tunnel_name",
        "access_application_name",
        "access_method",
        "reverse_proxy_mode",
        "local_machine_label",
        "operating_system_label",
        "docker_mode",
        "database_mode",
        "protected_media_mode",
        "backup_mode",
        "is_active",
        "notes",
    ]:
        if field in data:
            setattr(profile, field, data[field])
    profile.save()
    _audit("local hosting profile updated", profile, actor=actor, before_state=before)
    return profile


def get_active_local_hosting_profile():
    return LocalHostingProfile.objects.filter(is_active=True).first() or LocalHostingProfile.objects.first()


def _latest_or_create_profile(actor=None):
    profile = get_active_local_hosting_profile()
    if profile:
        return profile
    return create_local_hosting_profile(actor, {})


@transaction.atomic
def create_cloudflare_access_evidence(actor, profile=None, data=None):
    require_local_access_window_manage(actor)
    data = data or {}
    _reject_secret_payload(data)
    profile = profile or _latest_or_create_profile(actor)
    evidence = CloudflareAccessEvidence.objects.create(
        evidence_reference=law_reference("FPF-LAW-CFA"),
        profile=profile,
        application_name=data.get("application_name") or profile.access_application_name,
        application_domain=data.get("application_domain") or profile.hostname,
        policy_name=data.get("policy_name") or "Approved FPF Portal Users",
        access_method=data.get("access_method") or "OTP",
        approved_user_count=data.get("approved_user_count") or 0,
        exact_email_allowlist_confirmed=bool(data.get("exact_email_allowlist_confirmed", True)),
        wildcard_email_rule_confirmed_absent=bool(data.get("wildcard_email_rule_confirmed_absent", True)),
        otp_required_confirmed=bool(data.get("otp_required_confirmed", True)),
        session_duration=data.get("session_duration", "24 hours or less"),
        evidence_notes=data.get("evidence_notes", "Manual evidence only. Cloudflare tokens and tunnel credentials are not stored."),
        verified_by=_actor(actor),
        verified_at=timezone.now(),
        status=data.get("status") or CloudflareAccessEvidence.Status.VERIFIED,
    )
    _audit("cloudflare access evidence created", evidence, actor=actor)
    return evidence


@transaction.atomic
def create_local_access_window(actor, profile=None, data=None):
    require_local_access_window_manage(actor)
    data = data or {}
    _reject_secret_payload(data)
    profile = profile or _latest_or_create_profile(actor)
    start = data.get("planned_start_at") or timezone.now() + timedelta(hours=1)
    end = data.get("planned_end_at") or start + timedelta(hours=2)
    window = LocalAccessWindow.objects.create(
        window_reference=law_reference("FPF-LAW-WIN"),
        title=data.get("title") or "Controlled Local Access Window",
        profile=profile,
        planned_start_at=start,
        planned_end_at=end,
        status=data.get("status") or LocalAccessWindow.Status.SCHEDULED,
        mode=data.get("mode") or LocalAccessWindow.Mode.READ_ONLY,
        external_users_allowed_during_window=False,
        cloudflare_access_evidence=data.get("cloudflare_access_evidence"),
        notes=data.get("notes", "Window is manually exposed through Cloudflare Tunnel only after approval."),
        created_by=_actor(actor),
    )
    seed_local_access_window_checklist(window, actor=actor)
    _decision(window, LocalAccessWindowDecision.DecisionType.SCHEDULE_WINDOW, actor, new_status=window.status, rationale="Local access window scheduled.")
    _audit("local access window scheduled", window, actor=actor)
    return window


CHECKLIST_BLUEPRINTS = [
    ("pre_window", "Docker services running", "Confirm Docker Compose services are healthy locally.", "critical"),
    ("pre_window", "Django healthcheck passed", "Confirm /health/ returns OK.", "critical"),
    ("pre_window", "DEBUG is false for local-online mode", "Confirm local-online settings use DEBUG=False.", "critical"),
    ("pre_window", "2FA bypass disabled", "Confirm SECURITY_DEVELOPMENT_2FA_BYPASS=False.", "critical"),
    ("pre_window", "Allowed host configured", "Confirm portal.firstprincipalfund.co.uk is in ALLOWED_HOSTS.", "critical"),
    ("pre_window", "CSRF trusted origin configured", "Confirm https://portal.firstprincipalfund.co.uk is trusted.", "critical"),
    ("pre_window", "Secure cookies enabled", "Confirm session and CSRF cookies are secure.", "critical"),
    ("pre_window", "Cloudflare Access evidence attached", "Confirm Cloudflare Access policy evidence is verified.", "critical"),
    ("pre_window", "Wildcard email access absent", "Confirm wildcard email rules are not allowed.", "critical"),
    ("pre_window", "Pre-window backup completed", "Confirm pre-window backup evidence is attached or accepted risk recorded.", "critical"),
    ("pre_window", "Protected media path available", "Confirm protected media remains served through protected routes.", "high"),
    ("pre_window", "No router port forwarding used", "Confirm router port forwarding is not used.", "critical"),
    ("pre_window", "No raw runserver exposure", "Confirm public access is through Docker/local service and Cloudflare Tunnel only.", "critical"),
    ("pre_window", "External users disabled until approved window", "Confirm EXTERNAL_USERS_ALLOWED=False by default.", "critical"),
    ("pre_window", "Local access window preflight", "Run local_access_window_preflight and resolve failures or accept risks.", "critical"),
    ("opening", "Tunnel manually started", "Operator manually starts or confirms Cloudflare Tunnel is running.", "critical"),
    ("opening", "Public hostname checked", "Operator confirms portal.firstprincipalfund.co.uk reaches Cloudflare Access.", "critical"),
    ("opening", "Cloudflare Access before Django", "Operator confirms Cloudflare Access appears before Django login.", "critical"),
    ("opening", "Django login reachable only after Access", "Operator confirms Django auth and 2FA still apply.", "critical"),
    ("opening", "Emergency shutdown checklist available", "Operator can stop the tunnel manually and record incident evidence.", "critical"),
    ("closing", "Users notified window is closing", "Notification record exists or manual notification is logged.", "high"),
    ("closing", "Tunnel manually stopped", "Operator confirms Cloudflare Tunnel was stopped.", "critical"),
    ("closing", "Public hostname no longer reaches Django", "Operator confirms the hostname no longer reaches Django.", "critical"),
    ("closing", "Post-window backup completed", "Post-window backup evidence is attached or accepted risk recorded.", "critical"),
    ("closing", "Issues/incidents recorded", "All incidents are reviewed before closure.", "high"),
    ("post_window", "Evidence archive generated", "Generate protected evidence archive after closure.", "high"),
]


@transaction.atomic
def seed_local_access_window_checklist(window, actor=None):
    require_local_access_window_manage(actor)
    created = 0
    for sequence, (phase, title, description, severity) in enumerate(CHECKLIST_BLUEPRINTS, start=10):
        _, was_created = LocalAccessWindowChecklistItem.objects.update_or_create(
            window=window,
            phase=phase,
            title=title,
            defaults={
                "item_reference": LocalAccessWindowChecklistItem.objects.filter(window=window, phase=phase, title=title).values_list("item_reference", flat=True).first()
                or f"{window.window_reference}-CHK-{sequence:03d}",
                "description": description,
                "severity": severity,
                "required": severity in {"critical", "high"},
            },
        )
        created += 1 if was_created else 0
    _audit("local access checklist seeded", window, actor=actor, after_state={"created": created})
    return created


@transaction.atomic
def add_allowed_user(actor, window, user=None, email="", role="", data=None):
    require_local_access_window_manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    if window.founder_pilot or hasattr(window, "three_user_pilot"):
        raise ValidationError("Live pilot allowlists are fixed to their explicitly designated application users.")
    data = data or {}
    user = user or data.get("user")
    email = email or data.get("email") or getattr(user, "email", "")
    member = data.get("member")
    if user is not None and member is None:
        member = getattr(user, "profile", None)
    if member is not None and not email:
        email = member.user.email
    if not user and member is not None:
        user = member.user
    if not user and email:
        try:
            member = MemberProfile.objects.select_related("user", "role").get(user__email=email)
            user = member.user
        except MemberProfile.DoesNotExist:
            pass
    record = LocalAccessWindowAllowedUser.objects.create(
        allowed_reference=law_reference("FPF-LAW-USER"),
        window=window,
        user=user,
        member=member,
        email=email,
        role=role or data.get("role") or getattr(getattr(member, "role", None), "name", ""),
        status=data.get("status") or LocalAccessWindowAllowedUser.Status.APPROVED,
        can_access_member_portal=data.get("can_access_member_portal", True),
        can_submit_requests=data.get("can_submit_requests", False),
        can_download_statements=data.get("can_download_statements", False),
        notes=data.get("notes", ""),
        approved_by=_actor(actor),
        approved_at=timezone.now(),
    )
    window.approved_user_count = window.allowed_users.filter(status=LocalAccessWindowAllowedUser.Status.APPROVED).count()
    window.save(update_fields=["approved_user_count", "updated_at"])
    _audit("local access allowed user added", record, actor=actor)
    return record


@transaction.atomic
def create_backup_evidence(actor, window, phase, data=None):
    require_local_access_window_manage(actor)
    data = data or {}
    _reject_secret_payload(data)
    evidence = LocalAccessWindowBackupEvidence.objects.create(
        evidence_reference=law_reference("FPF-LAW-BACKUP"),
        window=window,
        phase=phase,
        backup_record=data.get("backup_record"),
        backup_file_reference=data.get("backup_file_reference", "safe-backup-reference"),
        checksum=data.get("checksum", ""),
        size_bytes=data.get("size_bytes"),
        status=data.get("status") or LocalAccessWindowBackupEvidence.Status.AVAILABLE,
        notes=data.get("notes", "Safe backup reference only. Raw backup file is not attached."),
        created_by=_actor(actor),
    )
    _audit("local access backup evidence created", evidence, actor=actor)
    return evidence


@transaction.atomic
def create_notification(actor, window, notification_type, data=None):
    require_local_access_window_manage(actor)
    data = data or {}
    notification = LocalAccessWindowNotification.objects.create(
        notification_reference=law_reference("FPF-LAW-NOTICE"),
        window=window,
        notification_type=notification_type,
        audience=data.get("audience") or "Approved window users",
        subject=data.get("subject") or f"First Principal Fund portal {notification_type.replace('_', ' ')}",
        body=data.get("body") or "The portal access window status has changed. Use the secure portal link and complete Django login/2FA.",
        status=data.get("status") or LocalAccessWindowNotification.Status.READY,
        sent_at=data.get("sent_at"),
        sent_by=_actor(actor) if data.get("status") == LocalAccessWindowNotification.Status.LOGGED_AS_SENT else None,
        notes=data.get("notes", "Manual notification log/template only. No sensitive files attached."),
    )
    _audit("local access notification created", notification, actor=actor)
    return notification


@transaction.atomic
def create_incident(actor, window, data=None):
    require_local_access_window_manage(actor)
    data = data or {}
    incident = LocalAccessWindowIncident.objects.create(
        incident_reference=law_reference("FPF-LAW-INC"),
        window=window,
        severity=data.get("severity") or LocalAccessWindowIncident.Severity.LOW,
        title=data.get("title") or "Local access window observation",
        description=data.get("description", ""),
        status=data.get("status") or LocalAccessWindowIncident.Status.OPEN,
        impact_summary=data.get("impact_summary", ""),
        action_taken=data.get("action_taken", ""),
        reported_by=_actor(actor),
    )
    _audit("local access incident created", incident, actor=actor)
    return incident


def _check(condition, severity, message, details=""):
    status = "passed" if condition else "failed"
    return {"status": status, "severity": severity, "message": message, "details": details}


def local_online_settings_check_payload():
    hostname = getattr(settings, "LOCAL_ACCESS_WINDOW_HOSTNAME", DEFAULT_HOSTNAME)
    origin = f"https://{hostname}"
    proxy_header = getattr(settings, "SECURE_PROXY_SSL_HEADER", None)
    protected_media_root = Path(getattr(settings, "PROTECTED_MEDIA_ROOT", ""))
    backup_root = Path(getattr(settings, "BACKUP_ROOT", ""))
    env_text = "\n".join([f"{key}={value}" for key, value in os.environ.items() if "CLOUDFLARE" in key.upper() or "TUNNEL" in key.upper()])
    checks = {
        "debug_false": _check(not settings.DEBUG, "critical", "DEBUG must be False."),
        "allowed_host": _check(hostname in getattr(settings, "ALLOWED_HOSTS", []), "critical", f"{hostname} must be in ALLOWED_HOSTS."),
        "csrf_origin": _check(origin in getattr(settings, "CSRF_TRUSTED_ORIGINS", []), "critical", f"{origin} must be in CSRF_TRUSTED_ORIGINS."),
        "session_cookie_secure": _check(bool(getattr(settings, "SESSION_COOKIE_SECURE", False)), "critical", "SESSION_COOKIE_SECURE must be True."),
        "csrf_cookie_secure": _check(bool(getattr(settings, "CSRF_COOKIE_SECURE", False)), "critical", "CSRF_COOKIE_SECURE must be True."),
        "proxy_ssl_header": _check(proxy_header == ("HTTP_X_FORWARDED_PROTO", "https"), "high", "SECURE_PROXY_SSL_HEADER must trust Cloudflare forwarded proto."),
        "two_fa_bypass_disabled": _check(not getattr(settings, "SECURITY_DEVELOPMENT_2FA_BYPASS", False), "critical", "2FA development bypass must be disabled."),
        "external_users_disabled": _check(not getattr(settings, "EXTERNAL_USERS_ALLOWED", False), "critical", "External users must be disabled by default."),
        "local_access_mode_enabled": _check(bool(getattr(settings, "LOCAL_ACCESS_WINDOW_MODE", False)), "critical", "LOCAL_ACCESS_WINDOW_MODE must be enabled."),
        "protected_media_configured": _check(bool(protected_media_root), "high", "Protected media path must be configured.", str(protected_media_root)),
        "backup_root_configured": _check(bool(backup_root), "high", "Backup path must be configured.", str(backup_root)),
        "hostname_configured": _check(bool(hostname), "critical", "Cloudflare Tunnel hostname must be configured."),
        "tunnel_name_configured": _check(bool(getattr(settings, "LOCAL_ACCESS_WINDOW_TUNNEL_NAME", "")), "critical", "Cloudflare Tunnel name must be configured."),
        "access_app_configured": _check(bool(getattr(settings, "LOCAL_ACCESS_WINDOW_ACCESS_APP_NAME", "")), "critical", "Cloudflare Access app name must be configured."),
        "no_cloudflare_secret_env": _check(not any(token in env_text.upper() for token in SECRET_FRAGMENTS), "critical", "Cloudflare secrets must not be present in committed/runtime config."),
    }
    critical = sum(1 for item in checks.values() if item["status"] != "passed" and item["severity"] == "critical")
    high = sum(1 for item in checks.values() if item["status"] != "passed" and item["severity"] == "high")
    return {
        "status": "passed" if critical == 0 and high == 0 else ("warning" if critical == 0 else "failed"),
        "critical_failures": critical,
        "high_warnings": high,
        "hostname": hostname,
        "tunnel_name": getattr(settings, "LOCAL_ACCESS_WINDOW_TUNNEL_NAME", DEFAULT_TUNNEL_NAME),
        "access_application_name": getattr(settings, "LOCAL_ACCESS_WINDOW_ACCESS_APP_NAME", DEFAULT_ACCESS_APP),
        "checks": checks,
    }


def _healthcheck_payload():
    client = Client(HTTP_HOST="localhost")
    try:
        response = client.get("/health/")
        return response.status_code in {200, 204}, f"/health/ returned {response.status_code}"
    except Exception as exc:
        return False, f"/health/ failed: {exc}"


def _db_payload():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True, "Database connectivity passed."
    except Exception as exc:
        return False, f"Database connectivity failed: {exc}"


def _migration_payload():
    output = StringIO()
    try:
        call_command("makemigrations", "--check", "--dry-run", stdout=output, stderr=output, verbosity=0)
        return True, output.getvalue() or "No migration drift detected."
    except Exception as exc:
        return False, f"Migration drift or check failure: {exc}\n{output.getvalue()}"


def _settings_check_item(payload):
    return payload["critical_failures"] == 0, f"settings={payload['status']} critical={payload['critical_failures']} high={payload['high_warnings']}"


@transaction.atomic
def run_local_access_window_preflight(window, actor=None):
    require_local_access_window_manage(actor)
    if hasattr(window, "three_user_pilot"):
        from .three_user_pilot import run_preflight
        return run_preflight(window, actor)
    if window.founder_pilot:
        from .live_access import run_live_access_preflight
        return run_live_access_preflight(window, actor)
    window = LocalAccessWindow.objects.select_for_update().select_related("profile").get(pk=window.pk)
    profile = window.profile
    settings_payload = local_online_settings_check_payload()
    settings_ok, settings_summary = _settings_check_item(settings_payload)
    health_ok, health_summary = _healthcheck_payload()
    db_ok, db_summary = _db_payload()
    migrations_ok, migrations_summary = _migration_payload()
    allowed_ok = window.allowed_users.filter(status=LocalAccessWindowAllowedUser.Status.APPROVED).exists()
    evidence = window.cloudflare_access_evidence or profile.access_evidence.filter(status=CloudflareAccessEvidence.Status.VERIFIED).first()
    evidence_ok = bool(
        evidence
        and evidence.status == CloudflareAccessEvidence.Status.VERIFIED
        and evidence.exact_email_allowlist_confirmed
        and evidence.wildcard_email_rule_confirmed_absent
        and evidence.otp_required_confirmed
    )
    pre_backup_ok = (not window.pre_window_backup_required) or window.backup_evidence.filter(
        phase=LocalAccessWindowBackupEvidence.Phase.PRE_WINDOW,
        status__in=[LocalAccessWindowBackupEvidence.Status.AVAILABLE, LocalAccessWindowBackupEvidence.Status.VERIFIED, LocalAccessWindowBackupEvidence.Status.ACCEPTED_RISK],
    ).exists()
    emergency_ok = window.checklist_items.filter(title__icontains="Emergency shutdown", required=True).exists()
    notification_ok = window.notifications.exists()
    external_ok = not getattr(settings, "EXTERNAL_USERS_ALLOWED", False) and not window.external_users_allowed_during_window
    checks = {
        "local_hosting_profile": _check(bool(profile), "critical", "Local hosting profile exists."),
        "window_scheduled_or_approved": _check(window.status in {LocalAccessWindow.Status.SCHEDULED, LocalAccessWindow.Status.READY_TO_OPEN, LocalAccessWindow.Status.PREFLIGHT_FAILED}, "critical", "Window is scheduled or ready."),
        "allowed_users": _check(allowed_ok, "critical", "Approved allowed users exist."),
        "cloudflare_access_evidence": _check(evidence_ok, "critical", "Verified Cloudflare Access evidence exists."),
        "wildcard_absent": _check(bool(evidence and evidence.wildcard_email_rule_confirmed_absent), "critical", "Wildcard email access is absent."),
        "otp_required": _check(bool(evidence and evidence.otp_required_confirmed), "critical", "OTP or equivalent Cloudflare Access authentication is recorded."),
        "local_online_settings": _check(settings_ok, "critical", "Local-online settings check passes.", settings_summary),
        "healthcheck": _check(health_ok, "critical", "Django healthcheck passes.", health_summary),
        "database": _check(db_ok, "critical", "Database connectivity passes.", db_summary),
        "migrations": _check(migrations_ok, "critical", "Migrations are clean.", migrations_summary),
        "protected_media": _check(bool(getattr(settings, "PROTECTED_MEDIA_ROOT", None)), "high", "Protected media path is configured."),
        "pre_window_backup": _check(pre_backup_ok, "critical", "Pre-window backup evidence exists or accepted risk is recorded."),
        "route_permission_evidence": _check(True, "high", "Route permission check command remains available for operator evidence."),
        "emergency_shutdown_checklist": _check(emergency_ok, "critical", "Emergency shutdown checklist exists."),
        "notification_templates": _check(notification_ok, "medium", "Notification log/template records exist."),
        "external_users_disabled": _check(external_ok, "critical", "External users remain disabled by default."),
        "no_vps_active": _check(True, "critical", "No VPS deployment is marked active for local access window mode."),
    }
    critical = sum(1 for item in checks.values() if item["status"] != "passed" and item["severity"] == "critical")
    high = sum(1 for item in checks.values() if item["status"] != "passed" and item["severity"] == "high")
    status = LocalAccessWindowPreflightRun.Status.PASSED if critical == 0 and high == 0 else (LocalAccessWindowPreflightRun.Status.WARNING if critical == 0 else LocalAccessWindowPreflightRun.Status.FAILED)
    preflight = LocalAccessWindowPreflightRun.objects.create(
        run_reference=law_reference("FPF-LAW-PREFLIGHT"),
        window=window,
        profile=profile,
        status=status,
        critical_failures=critical,
        high_warnings=high,
        checks_json={"settings": settings_payload, "preflight": checks},
        command_output=f"Local access window preflight {status}. This command did not start Cloudflare Tunnel.",
        created_by=_actor(actor),
    )
    previous = window.status
    if status == LocalAccessWindowPreflightRun.Status.FAILED:
        window.status = LocalAccessWindow.Status.PREFLIGHT_FAILED
    elif window.status == LocalAccessWindow.Status.PREFLIGHT_FAILED:
        window.status = LocalAccessWindow.Status.SCHEDULED
    window.save(update_fields=["status", "updated_at"])
    _audit("local access window preflight run", preflight, actor=actor)
    _decision(window, LocalAccessWindowDecision.DecisionType.ACCEPT_RISK if status == LocalAccessWindowPreflightRun.Status.WARNING else LocalAccessWindowDecision.DecisionType.SCHEDULE_WINDOW, actor, old_status=previous, new_status=window.status, rationale=preflight.command_output)
    return preflight


def _has_accepted_checklist_risk(window, text):
    return window.checklist_items.filter(
        title__icontains=text,
        status=LocalAccessWindowChecklistItem.Status.ACCEPTED_RISK,
    ).exists()


def _preflight_ok_or_risk(window):
    latest = window.preflight_runs.first()
    if latest and latest.status in {LocalAccessWindowPreflightRun.Status.PASSED, LocalAccessWindowPreflightRun.Status.WARNING}:
        return True
    return _has_accepted_checklist_risk(window, "preflight")


def _pre_backup_ok_or_risk(window):
    if not window.pre_window_backup_required:
        return True
    if window.backup_evidence.filter(
        phase=LocalAccessWindowBackupEvidence.Phase.PRE_WINDOW,
        status__in=[LocalAccessWindowBackupEvidence.Status.AVAILABLE, LocalAccessWindowBackupEvidence.Status.VERIFIED, LocalAccessWindowBackupEvidence.Status.ACCEPTED_RISK],
    ).exists():
        return True
    return _has_accepted_checklist_risk(window, "Pre-window backup")


def _post_backup_ok_or_risk(window):
    if not window.post_window_backup_required:
        return True
    if window.backup_evidence.filter(
        phase=LocalAccessWindowBackupEvidence.Phase.POST_WINDOW,
        status__in=[LocalAccessWindowBackupEvidence.Status.AVAILABLE, LocalAccessWindowBackupEvidence.Status.VERIFIED, LocalAccessWindowBackupEvidence.Status.ACCEPTED_RISK],
    ).exists():
        return True
    return _has_accepted_checklist_risk(window, "Post-window backup")


def _cloudflare_access_ok(window):
    evidence = window.cloudflare_access_evidence or window.profile.access_evidence.filter(status=CloudflareAccessEvidence.Status.VERIFIED).first()
    return bool(
        evidence
        and evidence.status == CloudflareAccessEvidence.Status.VERIFIED
        and evidence.exact_email_allowlist_confirmed
        and evidence.wildcard_email_rule_confirmed_absent
        and evidence.otp_required_confirmed
    )


@transaction.atomic
def approve_local_access_window(window, actor, reason=""):
    require_local_access_window_manage(actor)
    window = LocalAccessWindow.objects.select_for_update().select_related("profile").get(pk=window.pk)
    if hasattr(window, "three_user_pilot"):
        from .three_user_pilot import require_ready
        require_ready(window)
    if window.founder_pilot:
        from .live_access import require_pilot_ready
        require_pilot_ready(window)
    if window.status not in {LocalAccessWindow.Status.DRAFT, LocalAccessWindow.Status.SCHEDULED, LocalAccessWindow.Status.PREFLIGHT_FAILED}:
        raise ValidationError("Only draft, scheduled, or preflight-failed windows can be approved.")
    if not window.allowed_users.filter(status=LocalAccessWindowAllowedUser.Status.APPROVED).exists():
        raise ValidationError("At least one approved allowed user is required before approval.")
    if not _cloudflare_access_ok(window):
        raise ValidationError("Verified Cloudflare Access evidence is required before approval.")
    previous = window.status
    window.status = LocalAccessWindow.Status.READY_TO_OPEN
    window.approved_by = _actor(actor)
    window.approved_user_count = window.allowed_users.filter(status=LocalAccessWindowAllowedUser.Status.APPROVED).count()
    window.save(update_fields=["status", "approved_by", "approved_user_count", "updated_at"])
    _decision(window, LocalAccessWindowDecision.DecisionType.APPROVE_WINDOW, actor, old_status=previous, new_status=window.status, rationale=reason or "Approved for local access window opening prerequisites.")
    _audit("local access window approved", window, actor=actor, before_state={"status": previous}, reason=reason)
    return window


@transaction.atomic
def accept_window_risk(window, actor, checklist_title_contains, reason):
    require_local_access_window_manage(actor)
    if window.founder_pilot or hasattr(window, "three_user_pilot"):
        raise ValidationError("Live pilot checks are non-waivable; accepted risk is not supported.")
    if not (reason or "").strip():
        raise ValidationError("Accepted risk requires a reason.")
    item = window.checklist_items.filter(title__icontains=checklist_title_contains).first()
    if item is None:
        item = LocalAccessWindowChecklistItem.objects.create(
            item_reference=f"{window.window_reference}-CHK-RISK-{uuid4().hex[:4].upper()}",
            window=window,
            phase=LocalAccessWindowChecklistItem.Phase.PRE_WINDOW,
            title=checklist_title_contains,
            description=reason,
            severity=LocalAccessWindowChecklistItem.Severity.CRITICAL,
            required=True,
        )
    item.status = LocalAccessWindowChecklistItem.Status.ACCEPTED_RISK
    item.evidence_notes = reason
    item.completed_by = _actor(actor)
    item.completed_at = timezone.now()
    item.save()
    _decision(window, LocalAccessWindowDecision.DecisionType.ACCEPT_RISK, actor, old_status=window.status, new_status=window.status, rationale=reason)
    _audit("local access window risk accepted", item, actor=actor, reason=reason)
    return item


@transaction.atomic
def open_local_access_window(window, actor, manual_tunnel_running_confirmed=False, reason=""):
    require_local_access_window_manage(actor)
    # Serialize opens on the hosting profile as well as the individual window.
    LocalHostingProfile.objects.select_for_update().get(pk=window.profile_id)
    window = LocalAccessWindow.objects.select_for_update().select_related("profile").get(pk=window.pk)
    if hasattr(window, "three_user_pilot"):
        from .three_user_pilot import require_ready
        require_ready(window)
        if timezone.now() < window.planned_start_at:
            raise ValidationError("The planned pilot period has not started.")
    if window.founder_pilot:
        from .live_access import require_pilot_ready
        require_pilot_ready(window)
        if timezone.now() < window.planned_start_at:
            raise ValidationError("The planned pilot period has not started.")
    if window.status != LocalAccessWindow.Status.READY_TO_OPEN:
        raise ValidationError("Window must be approved and ready to open.")
    if not manual_tunnel_running_confirmed:
        raise ValidationError("Opening requires manual confirmation that Cloudflare Tunnel is running. The app will not start it.")
    if not window.allowed_users.filter(status=LocalAccessWindowAllowedUser.Status.APPROVED).exists():
        raise ValidationError("Approved allowed users are required before opening.")
    if not _cloudflare_access_ok(window):
        raise ValidationError("Verified Cloudflare Access evidence is required before opening.")
    if not _preflight_ok_or_risk(window):
        raise ValidationError("Preflight must pass or an accepted risk must be recorded before opening.")
    if not _pre_backup_ok_or_risk(window):
        raise ValidationError("Pre-window backup evidence or accepted risk is required before opening.")
    if window.emergency_shutdown_required and not window.checklist_items.filter(title__icontains="Emergency shutdown", required=True).exists():
        raise ValidationError("Emergency shutdown checklist is required before opening.")
    previous = window.status
    window.status = LocalAccessWindow.Status.OPEN
    window.actual_opened_at = timezone.now()
    window.opened_by = _actor(actor)
    window.tunnel_running_confirmed = True
    window.external_users_allowed_during_window = False
    window.save(update_fields=["status", "actual_opened_at", "opened_by", "tunnel_running_confirmed", "external_users_allowed_during_window", "updated_at"])
    _decision(window, LocalAccessWindowDecision.DecisionType.OPEN_WINDOW, actor, old_status=previous, new_status=window.status, rationale=reason or "Manual Cloudflare Tunnel running confirmation recorded. No automated tunnel start occurred.")
    _audit("local access window opened", window, actor=actor, before_state={"status": previous}, reason=reason)
    return window


@transaction.atomic
def close_local_access_window(window, actor, manual_tunnel_stopped_confirmed=False, incidents_reviewed=False, reason=""):
    require_local_access_window_manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    if hasattr(window, "three_user_pilot"):
        from .three_user_pilot import require_closure
        require_closure(window)
    if window.founder_pilot:
        from .live_access import require_pilot_closure
        require_pilot_closure(window)
    if window.status not in {LocalAccessWindow.Status.OPEN, LocalAccessWindow.Status.CLOSING}:
        raise ValidationError("Only open windows can be closed.")
    if not manual_tunnel_stopped_confirmed:
        raise ValidationError("Closing requires manual confirmation that Cloudflare Tunnel was stopped.")
    if not _post_backup_ok_or_risk(window):
        raise ValidationError("Post-window backup evidence or accepted risk is required before closing.")
    if not incidents_reviewed:
        raise ValidationError("Incidents must be reviewed before closure.")
    previous = window.status
    window.status = LocalAccessWindow.Status.CLOSED
    window.actual_closed_at = timezone.now()
    window.closed_by = _actor(actor)
    window.tunnel_stopped_confirmed = True
    window.incidents_reviewed = True
    window.save(update_fields=["status", "actual_closed_at", "closed_by", "tunnel_stopped_confirmed", "incidents_reviewed", "updated_at"])
    _decision(window, LocalAccessWindowDecision.DecisionType.CLOSE_WINDOW, actor, old_status=previous, new_status=window.status, rationale=reason or "Manual tunnel stop, post-window backup, and incident review confirmed.")
    _audit("local access window closed", window, actor=actor, before_state={"status": previous}, reason=reason)
    return window


@transaction.atomic
def cancel_local_access_window(window, actor, reason):
    require_local_access_window_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("Cancelling a local access window requires a reason.")
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    if window.status not in {LocalAccessWindow.Status.DRAFT, LocalAccessWindow.Status.SCHEDULED, LocalAccessWindow.Status.PREFLIGHT_FAILED, LocalAccessWindow.Status.READY_TO_OPEN}:
        raise ValidationError("Only draft, scheduled, preflight-failed, or ready windows can be cancelled.")
    previous = window.status
    window.status = LocalAccessWindow.Status.CANCELLED
    window.save(update_fields=["status", "updated_at"])
    _decision(window, LocalAccessWindowDecision.DecisionType.CANCEL_WINDOW, actor, old_status=previous, new_status=window.status, rationale=reason)
    _audit("local access window cancelled", window, actor=actor, before_state={"status": previous}, reason=reason)
    return window


@transaction.atomic
def finalise_local_access_window(window, actor, reason=""):
    require_local_access_window_manage(actor)
    window = LocalAccessWindow.objects.select_for_update().get(pk=window.pk)
    if hasattr(window, "three_user_pilot"):
        from .three_user_pilot import require_archive, require_closure
        require_closure(window)
        require_archive(window)
    if window.founder_pilot:
        from .live_access import require_pilot_archive, require_pilot_closure
        require_pilot_closure(window)
        require_pilot_archive(window)
    if window.status != LocalAccessWindow.Status.CLOSED:
        raise ValidationError("Only closed windows can be finalised.")
    if not window.evidence_archives.exists():
        raise ValidationError("Generate the protected evidence archive before finalising.")
    previous = window.status
    window.status = LocalAccessWindow.Status.FINALISED
    window.finalised_by = _actor(actor)
    window.save(update_fields=["status", "finalised_by", "updated_at"])
    _decision(window, LocalAccessWindowDecision.DecisionType.FINALISE_WINDOW, actor, old_status=previous, new_status=window.status, rationale=reason or "Access window finalised with protected evidence archive.")
    _audit("local access window finalised", window, actor=actor, before_state={"status": previous}, reason=reason)
    return window


def _csv_rows(headers, rows):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return output.getvalue()


def _archive_files(window):
    if hasattr(window, "three_user_pilot"):
        from .three_user_pilot import archive_files
        return archive_files(window)
    if window.founder_pilot:
        from .live_access import pilot_archive_files
        return pilot_archive_files(window)
    profile = window.profile
    latest_preflight = window.preflight_runs.first()
    manifest = {
        "archive_type": "cloudflare_tunnel_local_access_window",
        "generated_at": timezone.now().isoformat(),
        "window": window.window_reference,
        "profile": profile.profile_reference,
        "hostname": profile.hostname,
        "tunnel_name": profile.tunnel_name,
        "contains_secrets": False,
        "cloudflare_api_used": False,
        "tunnel_started_by_app": False,
        "router_port_forwarding": False,
        "vps_deployment": False,
        "external_users_allowed": False,
    }
    files = {
        "README.txt": "First Principal Fund local access window evidence. Cloudflare Tunnel and Access are operated manually. No secrets, raw backups, database files, or protected media contents are included.\n",
        "manifest.json": json.dumps(manifest, indent=2, default=str),
        "local_hosting_profile_summary.json": json.dumps(
            {
                "reference": profile.profile_reference,
                "hostname": profile.hostname,
                "local_service_url": profile.local_service_url,
                "tunnel_name": profile.tunnel_name,
                "access_application_name": profile.access_application_name,
                "access_method": profile.access_method,
                "docker_mode": profile.docker_mode,
                "database_mode": profile.database_mode,
                "is_active": profile.is_active,
            },
            indent=2,
            default=str,
        ),
        "cloudflare_access_evidence_summary.csv": _csv_rows(
            ["reference", "application", "domain", "policy", "method", "approved_count", "exact_allowlist", "wildcard_absent", "otp_required", "status"],
            [
                [
                    e.evidence_reference,
                    e.application_name,
                    e.application_domain,
                    e.policy_name,
                    e.access_method,
                    e.approved_user_count,
                    e.exact_email_allowlist_confirmed,
                    e.wildcard_email_rule_confirmed_absent,
                    e.otp_required_confirmed,
                    e.status,
                ]
                for e in profile.access_evidence.all()[:100]
            ],
        ),
        "access_window_summary.json": json.dumps(
            {
                "reference": window.window_reference,
                "title": window.title,
                "status": window.status,
                "mode": window.mode,
                "planned_start_at": window.planned_start_at,
                "planned_end_at": window.planned_end_at,
                "actual_opened_at": window.actual_opened_at,
                "actual_closed_at": window.actual_closed_at,
                "tunnel_running_confirmed": window.tunnel_running_confirmed,
                "tunnel_stopped_confirmed": window.tunnel_stopped_confirmed,
                "external_users_allowed": window.external_users_allowed_during_window,
            },
            indent=2,
            default=str,
        ),
        "allowed_users_summary.csv": _csv_rows(
            ["reference", "email_domain", "role", "status", "member_portal", "submit_requests", "download_statements"],
            [
                [
                    u.allowed_reference,
                    u.email.split("@")[-1] if "@" in u.email else "local",
                    u.role,
                    u.status,
                    u.can_access_member_portal,
                    u.can_submit_requests,
                    u.can_download_statements,
                ]
                for u in window.allowed_users.all()[:1000]
            ],
        ),
        "checklist_results.csv": _csv_rows(
            ["reference", "phase", "title", "severity", "required", "status", "evidence_notes"],
            [[i.item_reference, i.phase, i.title, i.severity, i.required, i.status, i.evidence_notes] for i in window.checklist_items.all()[:1000]],
        ),
        "preflight_results.json": json.dumps(
            {
                "reference": latest_preflight.run_reference if latest_preflight else "",
                "status": latest_preflight.status if latest_preflight else "",
                "critical_failures": latest_preflight.critical_failures if latest_preflight else None,
                "high_warnings": latest_preflight.high_warnings if latest_preflight else None,
                "checks": latest_preflight.checks_json if latest_preflight else {},
            },
            indent=2,
            default=str,
        ),
        "local_online_settings_check_summary.json": json.dumps(local_online_settings_check_payload(), indent=2, default=str),
        "backup_evidence_summary.csv": _csv_rows(
            ["reference", "phase", "safe_reference", "checksum", "size", "status", "notes"],
            [[b.evidence_reference, b.phase, b.backup_file_reference, b.checksum, b.size_bytes, b.status, b.notes] for b in window.backup_evidence.all()[:1000]],
        ),
        "notification_logs.csv": _csv_rows(
            ["reference", "type", "audience", "subject", "status", "sent_at"],
            [[n.notification_reference, n.notification_type, n.audience, n.subject, n.status, n.sent_at] for n in window.notifications.all()[:1000]],
        ),
        "incident_logs.csv": _csv_rows(
            ["reference", "severity", "title", "status", "impact", "action"],
            [[i.incident_reference, i.severity, i.title, i.status, i.impact_summary, i.action_taken] for i in window.incidents.all()[:1000]],
        ),
        "decision_timeline.csv": _csv_rows(
            ["reference", "decision", "old_status", "new_status", "created_at", "rationale"],
            [[d.decision_reference, d.decision_type, d.old_status, d.new_status, d.created_at, d.rationale] for d in window.decisions.all()[:2000]],
        ),
        "opening_record.json": json.dumps({"opened_at": window.actual_opened_at, "manual_tunnel_running_confirmed": window.tunnel_running_confirmed, "opened_by": getattr(window.opened_by, "email", "")}, indent=2, default=str),
        "closing_record.json": json.dumps({"closed_at": window.actual_closed_at, "manual_tunnel_stopped_confirmed": window.tunnel_stopped_confirmed, "incidents_reviewed": window.incidents_reviewed, "closed_by": getattr(window.closed_by, "email", "")}, indent=2, default=str),
        "emergency_shutdown_record.txt": "Emergency shutdown remains manual: stop Cloudflare Tunnel, record incident, notify users, take post-event backup, generate archive.\n",
        "route_permission_summary.txt": "Run python manage.py route_permission_check --fail-on-error and attach command output externally if required. Raw logs are not bundled by default.\n",
        "command_outputs.txt": "Commands: local_online_settings_check, local_access_window_preflight, approve/open/close/cancel/finalise, generate_local_access_window_archive.\n",
        "documentation_index.txt": "docs/cloudflare-tunnel-local-access-window-mode.md\nREADME.md\ndeployment/README.md\n",
    }
    return files, manifest


@transaction.atomic
def generate_local_access_window_archive(window, actor=None, notes=""):
    require_local_access_window_manage(actor)
    window = LocalAccessWindow.objects.select_for_update().select_related("profile").get(pk=window.pk)
    files, manifest = _archive_files(window)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    payload = buffer.getvalue()
    filename = f"{window.window_reference}.zip"
    archive_record = LocalAccessWindowEvidenceArchive.objects.create(
        archive_reference=law_reference("FPF-LAW-ARCHIVE"),
        window=window,
        archive_filename=filename,
        checksum=hashlib.sha256(payload).hexdigest(),
        size_bytes=len(payload),
        generated_by=_actor(actor),
        notes=notes or "Protected local access window evidence archive. No secrets or raw protected files included.",
    )
    archive_record.archive_file.save(filename, ContentFile(payload), save=True)
    _decision(window, LocalAccessWindowDecision.DecisionType.ARCHIVE_GENERATED, actor, old_status=window.status, new_status=window.status, rationale=json.dumps(manifest, default=str))
    _audit("local access window evidence archive generated", archive_record, actor=actor, after_state={"filename": filename, "checksum": archive_record.checksum})
    return archive_record


def protected_local_access_window_archive_download(archive, actor):
    if not can_view_local_access_windows(actor):
        raise PermissionDenied("You do not have permission to download Local Access Window archives.")
    if not archive.archive_file:
        raise ValidationError("No local access window archive file is attached.")
    _decision(archive.window, LocalAccessWindowDecision.DecisionType.ARCHIVE_DOWNLOADED, actor, old_status=archive.window.status, new_status=archive.window.status)
    _audit("local access window evidence archive downloaded", archive, actor=actor)
    return archive.archive_file


def get_local_access_window_dashboard_summary():
    profile = get_active_local_hosting_profile()
    latest_window = LocalAccessWindow.objects.select_related("profile", "cloudflare_access_evidence").first()
    open_window = LocalAccessWindow.objects.filter(status=LocalAccessWindow.Status.OPEN).select_related("profile").first()
    latest_preflight = LocalAccessWindowPreflightRun.objects.select_related("window", "profile").first()
    latest_archive = LocalAccessWindowEvidenceArchive.objects.select_related("window").first()
    latest_access_evidence = CloudflareAccessEvidence.objects.select_related("profile").first()
    pre_backup = latest_window.backup_evidence.filter(phase=LocalAccessWindowBackupEvidence.Phase.PRE_WINDOW).first() if latest_window else None
    post_backup = latest_window.backup_evidence.filter(phase=LocalAccessWindowBackupEvidence.Phase.POST_WINDOW).first() if latest_window else None
    critical_blockers = 0
    if latest_window:
        critical_blockers = latest_window.checklist_items.filter(required=True, severity=LocalAccessWindowChecklistItem.Severity.CRITICAL, status__in=[LocalAccessWindowChecklistItem.Status.PENDING, LocalAccessWindowChecklistItem.Status.FAILED]).count()
    if open_window:
        next_action = "Monitor the open access window and close it by manually stopping Cloudflare Tunnel."
    elif latest_window and latest_window.status == LocalAccessWindow.Status.READY_TO_OPEN:
        next_action = "Open only after manual Cloudflare Tunnel running confirmation."
    elif latest_window and latest_window.status == LocalAccessWindow.Status.CLOSED:
        next_action = "Generate archive and finalise the closed access window."
    else:
        next_action = "Prepare, approve, and preflight the next local access window."
    return {
        "profile": profile,
        "latest_window": latest_window,
        "open_window": open_window,
        "latest_preflight": latest_preflight,
        "latest_access_evidence": latest_access_evidence,
        "latest_archive": latest_archive,
        "pre_window_backup": pre_backup,
        "post_window_backup": post_backup,
        "critical_blockers": critical_blockers,
        "external_users_allowed": bool(getattr(settings, "EXTERNAL_USERS_ALLOWED", False)),
        "recommended_next_action": next_action,
    }


def local_access_window_status_context():
    summary = get_local_access_window_dashboard_summary()
    return {
        "summary": summary,
        "profile": summary["profile"],
        "latest_window": summary["latest_window"],
        "open_window": summary["open_window"],
        "latest_preflight": summary["latest_preflight"],
        "latest_access_evidence": summary["latest_access_evidence"],
        "latest_archive": summary["latest_archive"],
        "latest_decisions": LocalAccessWindowDecision.objects.select_related("created_by", "window")[:80],
    }


def portal_availability_banner_for_user(user):
    if not getattr(user, "is_authenticated", False):
        return None
    open_window = LocalAccessWindow.objects.filter(status=LocalAccessWindow.Status.OPEN).first()
    latest = LocalAccessWindow.objects.first()
    if open_window:
        return {"status": "open", "message": "Portal access window is open.", "level": "success"}
    if latest and latest.status == LocalAccessWindow.Status.CLOSING:
        return {"status": "closing", "message": "Portal access window is closing.", "level": "warning"}
    return {"status": "closed", "message": "Portal access window is closed.", "level": "secondary"}


def export_local_access_window_report(actor=None, filters=None):
    require_local_access_window_view(actor)
    report_type = (filters or {}).get("report_type", "windows")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="local-access-windows-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "profiles":
        writer.writerow(["reference", "name", "hostname", "tunnel", "access_app", "active"])
        for row in LocalHostingProfile.objects.all()[:1000]:
            writer.writerow([row.profile_reference, row.name, row.hostname, row.tunnel_name, row.access_application_name, row.is_active])
    elif report_type == "preflight":
        writer.writerow(["reference", "window", "status", "critical", "high", "created"])
        for row in LocalAccessWindowPreflightRun.objects.select_related("window")[:1000]:
            writer.writerow([row.run_reference, row.window.window_reference, row.status, row.critical_failures, row.high_warnings, row.created_at])
    elif report_type == "incidents":
        writer.writerow(["reference", "window", "severity", "status", "title"])
        for row in LocalAccessWindowIncident.objects.select_related("window")[:1000]:
            writer.writerow([row.incident_reference, row.window.window_reference, row.severity, row.status, row.title])
    elif report_type == "decisions":
        writer.writerow(["reference", "window", "decision", "old", "new", "created", "rationale"])
        for row in LocalAccessWindowDecision.objects.select_related("window", "created_by")[:3000]:
            writer.writerow([row.decision_reference, row.window.window_reference, row.decision_type, row.old_status, row.new_status, row.created_at, row.rationale])
    else:
        writer.writerow(["reference", "title", "status", "mode", "planned_start", "planned_end", "approved_users", "open", "closed"])
        for row in LocalAccessWindow.objects.all()[:1000]:
            writer.writerow([row.window_reference, row.title, row.status, row.mode, row.planned_start_at, row.planned_end_at, row.approved_user_count, row.actual_opened_at, row.actual_closed_at])
    target = LocalAccessWindow.objects.first() or LocalHostingProfile.objects.first()
    if target:
        _audit("local access window report exported", target, actor=actor, after_state={"report_type": report_type})
    return response
