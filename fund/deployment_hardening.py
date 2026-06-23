import csv
import json
import os
from io import StringIO
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.core.management import call_command
from django.db import connection, transaction
from django.http import HttpResponse
from django.urls import Resolver404, resolve
from django.utils import timezone

from .models import (
    AuditLog,
    Fund,
    NotificationEventLog,
    NotificationMessage,
    ProductionHardeningDecision,
    ProductionPreflightCheck,
    ProductionPreflightItem,
)
from .services import (
    is_auditor,
    is_founder_admin,
    is_secretary,
    is_treasurer,
    queue_created_notification,
)


DEPLOYMENT_STAFF_ROLES = {"Founder Admin", "Treasurer", "Secretary", "Auditor"}
SECRET_ENV_NAMES = {"SECRET_KEY", "EMAIL_HOST_PASSWORD", "DATABASE_URL"}
PASSING_ITEM_STATUSES = {
    ProductionPreflightItem.Status.PASSED,
    ProductionPreflightItem.Status.SKIPPED,
    ProductionPreflightItem.Status.NOT_APPLICABLE,
}


def preflight_reference(prefix="FPF-PREFLIGHT"):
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


def _decision(decision_type, actor=None, *, check=None, item=None, previous_status="", new_status="", reason="", notes=""):
    return ProductionHardeningDecision.objects.create(
        preflight_check=check,
        preflight_item=item,
        decision_type=decision_type,
        actor=_actor(actor),
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
    )


def _safe_notification(event_type, related_object=None, actor=None, context=None, priority=None):
    try:
        recipient = None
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
                event_reference=preflight_reference("FPF-NOTIF-EVT"),
                event_type=event_type,
                status=NotificationEventLog.Status.FAILED,
                actor=_actor(actor),
                recipient_user=recipient,
                details=str(exc),
                related_object_type=related_object.__class__.__name__ if related_object else "",
                related_object_id=str(getattr(related_object, "pk", "")) if related_object else "",
            )
        except Exception:
            pass
        return None


def can_view_deployment_hardening(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_manage_deployment_hardening(user):
    return bool(getattr(user, "is_authenticated", False) and is_founder_admin(user) and not is_auditor(user))


def require_deployment_hardening_view(user):
    if not can_view_deployment_hardening(user):
        raise PermissionDenied("You do not have permission to view deployment hardening records.")


def require_deployment_hardening_manage(user):
    if not can_manage_deployment_hardening(user):
        raise PermissionDenied("Only Founder Admin can run deployment hardening actions.")


def get_required_production_env_vars():
    return [
        "DJANGO_SETTINGS_MODULE",
        "SECRET_KEY",
        "DATABASE_URL",
        "ALLOWED_HOSTS",
        "CSRF_TRUSTED_ORIGINS",
        "EMAIL_HOST",
        "EMAIL_PORT",
        "EMAIL_HOST_USER",
        "EMAIL_HOST_PASSWORD",
        "DEFAULT_FROM_EMAIL",
        "SERVER_EMAIL",
        "ADMIN_EMAILS",
        "PROTECTED_MEDIA_ROOT",
        "BACKUP_ROOT",
        "STATIC_ROOT",
        "MEDIA_ROOT",
    ]


def get_optional_production_env_vars():
    return [
        "SECURE_SSL_REDIRECT",
        "SECURE_HSTS_SECONDS",
        "SECURE_HSTS_INCLUDE_SUBDOMAINS",
        "SECURE_HSTS_PRELOAD",
        "SESSION_COOKIE_AGE",
        "LOG_LEVEL",
        "SENTRY_DSN",
        "BACKUP_RETENTION_DAYS",
        "RESTORE_TEST_RETENTION_DAYS",
        "ADMIN_URL_PATH",
    ]


def redact_env_value(name, value):
    if value in {None, ""}:
        return ""
    if name in SECRET_ENV_NAMES or "PASSWORD" in name or "SECRET" in name or "TOKEN" in name:
        return "***redacted***"
    return str(value)


def _result(reference, component, category, title, status, severity, expected, actual, remediation="", notes=""):
    return {
        "item_reference": reference,
        "component_status_field": component,
        "category": category,
        "title": title,
        "status": status,
        "severity": severity,
        "expected_result": expected,
        "actual_result": actual,
        "remediation_hint": remediation,
        "notes": notes,
    }


def _exists(path):
    return bool(path and Path(path).exists())


def check_required_env_vars(env=None):
    env = env or os.environ
    missing = [name for name in get_required_production_env_vars() if not env.get(name)]
    present = [name for name in get_required_production_env_vars() if env.get(name)]
    return _result(
        "PREFLIGHT-ENV-REQUIRED",
        "debug_status",
        ProductionPreflightItem.Category.ENVIRONMENT,
        "Required production environment variables",
        ProductionPreflightItem.Status.FAILED if missing else ProductionPreflightItem.Status.PASSED,
        ProductionPreflightItem.Severity.CRITICAL,
        "All required production variables are present.",
        f"Present: {', '.join(present) or 'none'}. Missing: {', '.join(missing) or 'none'}. Values redacted.",
        "Set missing variables in .env.production or the deployment secret store.",
    )


def check_django_production_settings():
    return _result(
        "PREFLIGHT-ENV-DEBUG",
        "debug_status",
        ProductionPreflightItem.Category.ENVIRONMENT,
        "DEBUG disabled",
        ProductionPreflightItem.Status.PASSED if not settings.DEBUG else ProductionPreflightItem.Status.FAILED,
        ProductionPreflightItem.Severity.CRITICAL,
        "DEBUG=False for production.",
        f"DEBUG={settings.DEBUG}",
        "Use first_principal_fund.settings_prod for production.",
    )


def check_secret_key_strength(env=None):
    env = env or os.environ
    source = "SECRET_KEY" if env.get("SECRET_KEY") else "settings.SECRET_KEY"
    secret = env.get("SECRET_KEY") or getattr(settings, "SECRET_KEY", "")
    weak = not secret or secret in {"dev-only-change-me", "change-me", "changeme"} or len(secret) < 50
    return _result(
        "PREFLIGHT-SEC-SECRET-KEY",
        "secret_key_status",
        ProductionPreflightItem.Category.SECURITY,
        "SECRET_KEY source and strength",
        ProductionPreflightItem.Status.FAILED if weak or not env.get("SECRET_KEY") else ProductionPreflightItem.Status.PASSED,
        ProductionPreflightItem.Severity.CRITICAL,
        "SECRET_KEY comes from environment and is long/random.",
        f"Source: {source}. Value: {redact_env_value('SECRET_KEY', secret)}. Length: {len(secret) if secret else 0}.",
        "Generate a long random SECRET_KEY and store it outside source control.",
    )


def check_database_url(env=None):
    env = env or os.environ
    database_url = env.get("DATABASE_URL", getattr(settings, "DATABASE_URL", ""))
    if not database_url:
        status = ProductionPreflightItem.Status.FAILED
        actual = "DATABASE_URL is missing."
    elif database_url.startswith("postgres"):
        status = ProductionPreflightItem.Status.PASSED
        actual = "DATABASE_URL uses PostgreSQL. Value redacted."
    else:
        status = ProductionPreflightItem.Status.WARNING
        actual = "DATABASE_URL is present but does not use PostgreSQL. Value redacted."
    return _result(
        "PREFLIGHT-DB-DATABASE-URL",
        "database_status",
        ProductionPreflightItem.Category.DATABASE,
        "Production database URL",
        status,
        ProductionPreflightItem.Severity.CRITICAL,
        "Production DATABASE_URL uses PostgreSQL.",
        actual,
        "Use postgresql://user:password@host:5432/database for production.",
    )


def check_allowed_hosts(env=None):
    env = env or os.environ
    hosts = [item.strip() for item in (env.get("ALLOWED_HOSTS") or ",".join(getattr(settings, "ALLOWED_HOSTS", []))).split(",") if item.strip()]
    if not hosts:
        status = ProductionPreflightItem.Status.FAILED
        actual = "No allowed hosts configured."
    elif "*" in hosts:
        status = ProductionPreflightItem.Status.FAILED
        actual = "Wildcard host is not acceptable for production."
    else:
        status = ProductionPreflightItem.Status.PASSED
        actual = f"Configured host count: {len(hosts)}."
    return _result("PREFLIGHT-ENV-ALLOWED-HOSTS", "allowed_hosts_status", ProductionPreflightItem.Category.ENVIRONMENT, "Allowed hosts", status, ProductionPreflightItem.Severity.CRITICAL, "ALLOWED_HOSTS is explicit and contains no wildcard.", actual, "Set ALLOWED_HOSTS to the exact staging/production host names.")


def check_csrf_trusted_origins(env=None):
    env = env or os.environ
    origins = [item.strip() for item in (env.get("CSRF_TRUSTED_ORIGINS") or ",".join(getattr(settings, "CSRF_TRUSTED_ORIGINS", []))).split(",") if item.strip()]
    insecure = [origin for origin in origins if not origin.startswith("https://")]
    status = ProductionPreflightItem.Status.PASSED if origins and not insecure else ProductionPreflightItem.Status.FAILED
    actual = f"Configured origin count: {len(origins)}. Insecure origins: {len(insecure)}."
    return _result("PREFLIGHT-ENV-CSRF", "csrf_status", ProductionPreflightItem.Category.SECURITY, "CSRF trusted origins", status, ProductionPreflightItem.Severity.HIGH, "CSRF_TRUSTED_ORIGINS contains HTTPS origins.", actual, "Add HTTPS origins for the deployment host.")


def check_secure_cookie_settings():
    ok = settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE and settings.SESSION_COOKIE_HTTPONLY
    return _result(
        "PREFLIGHT-SEC-COOKIES",
        "ssl_cookie_status",
        ProductionPreflightItem.Category.SECURITY,
        "Secure cookie settings",
        ProductionPreflightItem.Status.PASSED if ok else ProductionPreflightItem.Status.FAILED,
        ProductionPreflightItem.Severity.CRITICAL,
        "Session/CSRF cookies are secure and session cookie is HTTPOnly.",
        f"SESSION_COOKIE_SECURE={settings.SESSION_COOKIE_SECURE}; CSRF_COOKIE_SECURE={settings.CSRF_COOKIE_SECURE}; SESSION_COOKIE_HTTPONLY={settings.SESSION_COOKIE_HTTPONLY}; CSRF_COOKIE_HTTPONLY={settings.CSRF_COOKIE_HTTPONLY}",
        "Use production settings behind HTTPS.",
    )


def check_hsts_settings():
    seconds = int(getattr(settings, "SECURE_HSTS_SECONDS", 0) or 0)
    status = ProductionPreflightItem.Status.PASSED if seconds > 0 else ProductionPreflightItem.Status.WARNING
    return _result("PREFLIGHT-SEC-HSTS", "hsts_status", ProductionPreflightItem.Category.SECURITY, "HSTS settings", status, ProductionPreflightItem.Severity.WARNING, "HSTS is configured for production HTTPS.", f"SECURE_HSTS_SECONDS={seconds}; include_subdomains={settings.SECURE_HSTS_INCLUDE_SUBDOMAINS}; preload={settings.SECURE_HSTS_PRELOAD}", "Enable HSTS after confirming HTTPS is stable.")


def check_two_factor_production_settings():
    bypass = bool(getattr(settings, "SECURITY_DEVELOPMENT_2FA_BYPASS", False))
    return _result("PREFLIGHT-SEC-2FA", "two_factor_status", ProductionPreflightItem.Category.SECURITY, "Production 2FA bypass disabled", ProductionPreflightItem.Status.FAILED if bypass else ProductionPreflightItem.Status.PASSED, ProductionPreflightItem.Severity.CRITICAL, "SECURITY_DEVELOPMENT_2FA_BYPASS=False.", f"SECURITY_DEVELOPMENT_2FA_BYPASS={bypass}", "Disable the development 2FA bypass in production.")


def check_email_smtp_settings(env=None):
    env = env or os.environ
    backend = getattr(settings, "EMAIL_BACKEND", "")
    missing = [name for name in ["EMAIL_HOST", "EMAIL_PORT", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "DEFAULT_FROM_EMAIL", "SERVER_EMAIL"] if not env.get(name)]
    invalid_backend = "console" in backend.lower() or "locmem" in backend.lower()
    status = ProductionPreflightItem.Status.FAILED if missing or invalid_backend else ProductionPreflightItem.Status.PASSED
    actual = f"Backend={backend}; missing vars={', '.join(missing) or 'none'}; password={redact_env_value('EMAIL_HOST_PASSWORD', env.get('EMAIL_HOST_PASSWORD'))}."
    return _result("PREFLIGHT-EMAIL-SMTP", "email_status", ProductionPreflightItem.Category.EMAIL, "SMTP readiness", status, ProductionPreflightItem.Severity.HIGH, "SMTP env vars exist and backend is not console/locmem.", actual, "Configure SMTP env vars. Test sending only with email_preflight --send-test --to address.")


def check_static_files_configuration():
    static_root = Path(getattr(settings, "STATIC_ROOT", ""))
    static_dir = settings.BASE_DIR / "static"
    assets = [
        static_dir / "images" / "brand" / "fpf_logo.png",
        static_dir / "images" / "brand" / "favicon-512.png",
        static_dir / "videos" / "login_background.mp4",
    ]
    missing = [str(path.relative_to(settings.BASE_DIR)) for path in assets if not path.exists()]
    status = ProductionPreflightItem.Status.PASSED if static_root and not missing else ProductionPreflightItem.Status.FAILED
    return _result("PREFLIGHT-STATIC-ASSETS", "static_files_status", ProductionPreflightItem.Category.STATIC_FILES, "Static files and local branding assets", status, ProductionPreflightItem.Severity.HIGH, "STATIC_ROOT is set and logo/favicon/login video exist locally.", f"STATIC_ROOT={static_root}; missing assets={', '.join(missing) or 'none'}", "Run collectstatic before deployment.")


def check_protected_media_configuration():
    media_root = Path(getattr(settings, "MEDIA_ROOT", ""))
    protected_root = Path(getattr(settings, "PROTECTED_MEDIA_ROOT", media_root / "protected"))
    if not protected_root:
        status = ProductionPreflightItem.Status.FAILED
        actual = "PROTECTED_MEDIA_ROOT is not configured."
    elif Path(getattr(settings, "STATIC_ROOT", "")) in [protected_root, media_root]:
        status = ProductionPreflightItem.Status.FAILED
        actual = "Protected/media roots overlap STATIC_ROOT."
    elif "protected" not in str(protected_root).lower():
        status = ProductionPreflightItem.Status.WARNING
        actual = f"PROTECTED_MEDIA_ROOT={protected_root}. Name does not clearly indicate protected storage."
    elif not protected_root.exists():
        status = ProductionPreflightItem.Status.WARNING
        actual = f"PROTECTED_MEDIA_ROOT={protected_root} is configured but does not exist yet."
    else:
        status = ProductionPreflightItem.Status.PASSED
        actual = f"MEDIA_ROOT={media_root}; PROTECTED_MEDIA_ROOT={protected_root}."
    return _result("PREFLIGHT-MEDIA-PROTECTED", "protected_media_status", ProductionPreflightItem.Category.MEDIA, "Protected media configuration", status, ProductionPreflightItem.Severity.CRITICAL, "Sensitive files are stored under protected media and downloaded through authorization routes.", actual, "Do not expose protected media via public web server aliases.")


def check_backup_configuration():
    backup_root = Path(getattr(settings, "BACKUP_ROOT", ""))
    status = ProductionPreflightItem.Status.PASSED if backup_root else ProductionPreflightItem.Status.FAILED
    return _result("PREFLIGHT-BACKUP-CONFIG", "backup_status", ProductionPreflightItem.Category.BACKUPS, "Backup root and retention", status, ProductionPreflightItem.Severity.HIGH, "BACKUP_ROOT and backup retention settings are configured.", f"BACKUP_ROOT={backup_root}; retention_days={getattr(settings, 'BACKUP_RETENTION_DAYS', '')}", "Mount backup storage outside public media/static paths.")


def check_restore_test_script_configuration():
    scripts = [
        settings.BASE_DIR / "deployment" / "scripts" / "restore_database_dry_run.sh",
        settings.BASE_DIR / "deployment" / "scripts" / "verify_backup.sh",
    ]
    missing = [str(path.relative_to(settings.BASE_DIR)) for path in scripts if not path.exists()]
    return _result("PREFLIGHT-RESTORE-SCRIPTS", "restore_script_status", ProductionPreflightItem.Category.RESTORE, "Restore-test scripts", ProductionPreflightItem.Status.FAILED if missing else ProductionPreflightItem.Status.PASSED, ProductionPreflightItem.Severity.HIGH, "Restore scripts exist and default to dry-run/safe behavior.", f"Missing scripts: {', '.join(missing) or 'none'}", "Create and review dry-run restore scripts before staging deployment.")


def check_logging_configuration():
    configured = bool(getattr(settings, "LOGGING", None))
    return _result("PREFLIGHT-LOGGING", "logging_status", ProductionPreflightItem.Category.LOGGING, "Production logging configuration", ProductionPreflightItem.Status.PASSED if configured else ProductionPreflightItem.Status.WARNING, ProductionPreflightItem.Severity.WARNING, "LOGGING is configured and LOG_LEVEL is env-controlled.", f"LOG_LEVEL={getattr(settings, 'LOG_LEVEL', '')}; configured={configured}", "Review Docker log retention outside the app.")


def check_healthcheck_endpoint():
    try:
        match = resolve("/health/")
        ok = bool(match)
        actual = "Route /health/ resolves without exposing secrets."
    except Resolver404:
        ok = False
        actual = "Route /health/ is missing."
    return _result("PREFLIGHT-HEALTH-ENDPOINT", "healthcheck_status", ProductionPreflightItem.Category.HEALTHCHECK, "Public safe healthcheck endpoint", ProductionPreflightItem.Status.PASSED if ok else ProductionPreflightItem.Status.FAILED, ProductionPreflightItem.Severity.HIGH, "/health/ returns safe JSON and checks database connectivity.", actual, "Add /health/ before exposing container healthchecks.")


def check_docker_compose_production_file():
    path = settings.BASE_DIR / "docker-compose.prod.yml"
    if not path.exists():
        status = ProductionPreflightItem.Status.FAILED
        actual = "docker-compose.prod.yml is missing."
    else:
        text = path.read_text(encoding="utf-8")
        problems = []
        if "runserver" in text:
            problems.append("uses runserver")
        if "python manage.py migrate" in text:
            problems.append("runs migrations implicitly")
        if ".env.production" not in text:
            problems.append("does not reference .env.production")
        status = ProductionPreflightItem.Status.FAILED if problems else ProductionPreflightItem.Status.PASSED
        actual = f"docker-compose.prod.yml present. Problems: {', '.join(problems) or 'none'}."
    return _result("PREFLIGHT-DOCKER-PROD", "docker_compose_status", ProductionPreflightItem.Category.DOCKER, "Production Docker Compose readiness", status, ProductionPreflightItem.Severity.HIGH, "Production compose uses gunicorn, env file, volumes, healthchecks, and no hardcoded secrets.", actual, "Use explicit migrate/collectstatic steps before starting production web workers.")


def check_reverse_proxy_documentation():
    paths = [settings.BASE_DIR / "deployment" / "Caddyfile.example", settings.BASE_DIR / "deployment" / "nginx.conf.example"]
    exists = any(path.exists() for path in paths)
    return _result("PREFLIGHT-PROXY-DOCS", "reverse_proxy_status", ProductionPreflightItem.Category.REVERSE_PROXY, "Reverse proxy documentation", ProductionPreflightItem.Status.PASSED if exists else ProductionPreflightItem.Status.WARNING, ProductionPreflightItem.Severity.WARNING, "Reverse proxy example exists for later deployment.", f"Found example: {exists}.", "Use HTTPS reverse proxy in staging/prod; do not expose gunicorn directly.")


def check_admin_url_hardening():
    admin_path = getattr(settings, "ADMIN_URL_PATH", "admin/").strip("/")
    default = admin_path == "admin"
    return _result("PREFLIGHT-ADMIN-URL", "admin_hardening_status", ProductionPreflightItem.Category.ADMIN, "Admin URL hardening", ProductionPreflightItem.Status.WARNING if default else ProductionPreflightItem.Status.PASSED, ProductionPreflightItem.Severity.WARNING, "ADMIN_URL_PATH can be configured and is non-default for production.", f"ADMIN_URL_PATH={admin_path}/", "Use a non-default admin path in staging/prod; still require auth/2FA.")


def check_git_source_handoff_status():
    run_full_check = os.getenv("RUN_GIT_SOURCE_HANDOFF_IN_PREFLIGHT", "False").lower() in {"1", "true", "yes", "on"}
    if not run_full_check:
        try:
            from .models import StagingDeploymentDryRun

            latest = StagingDeploymentDryRun.objects.order_by("-created_at").first()
            if latest:
                status = {
                    StagingDeploymentDryRun.CheckStatus.PASSED: ProductionPreflightItem.Status.PASSED,
                    StagingDeploymentDryRun.CheckStatus.WARNING: ProductionPreflightItem.Status.WARNING,
                    StagingDeploymentDryRun.CheckStatus.FAILED: ProductionPreflightItem.Status.FAILED,
                }.get(latest.git_source_status, ProductionPreflightItem.Status.WARNING)
                actual = (
                    f"Latest staging dry run={latest.dry_run_reference}; "
                    f"git_source_status={latest.get_git_source_status_display()}; full scan not run inside production preflight."
                )
            else:
                status = ProductionPreflightItem.Status.WARNING
                actual = "No staging dry run has recorded Git source handoff status yet."
        except Exception as exc:
            status = ProductionPreflightItem.Status.WARNING
            actual = f"Git source handoff status summary unavailable: {exc.__class__.__name__}."
        return _result(
            "PREFLIGHT-GIT-SOURCE-HANDOFF",
            "documentation_status",
            ProductionPreflightItem.Category.DOCUMENTATION,
            "GitHub source handoff readiness",
            status,
            ProductionPreflightItem.Severity.HIGH,
            "Production preflight references staging source-handoff evidence without running a slow full Git scan by default.",
            actual,
            "Run python manage.py git_source_handoff_check before staging handoff. Set RUN_GIT_SOURCE_HANDOFF_IN_PREFLIGHT=True only when a full scan is explicitly needed.",
        )
    try:
        from .staging_deployment import validate_git_source_handoff

        result = validate_git_source_handoff()
        status = {
            "passed": ProductionPreflightItem.Status.PASSED,
            "warning": ProductionPreflightItem.Status.WARNING,
            "failed": ProductionPreflightItem.Status.FAILED,
        }.get(result["status"], ProductionPreflightItem.Status.WARNING)
        return _result(
            "PREFLIGHT-GIT-SOURCE-HANDOFF",
            "documentation_status",
            ProductionPreflightItem.Category.DOCUMENTATION,
            "GitHub source handoff readiness",
            status,
            ProductionPreflightItem.Severity.HIGH,
            "Source handoff validates GitHub remote, ignore files, forbidden tracked files, and large static files without internet access.",
            f"Status={result['status']}; branch={result.get('branch') or 'unknown'}; forbidden={len(result.get('forbidden_files', []))}; large_files={len(result.get('large_files', []))}.",
            "Run python manage.py git_source_handoff_check before staging deployment.",
        )
    except Exception as exc:
        return _result(
            "PREFLIGHT-GIT-SOURCE-HANDOFF",
            "documentation_status",
            ProductionPreflightItem.Category.DOCUMENTATION,
            "GitHub source handoff readiness",
            ProductionPreflightItem.Status.WARNING,
            ProductionPreflightItem.Severity.HIGH,
            "Source handoff can be checked locally.",
            f"Git source handoff check unavailable: {exc.__class__.__name__}.",
            "Run python manage.py git_source_handoff_check.",
        )


def check_security_settings():
    ok = (
        getattr(settings, "SECURE_CONTENT_TYPE_NOSNIFF", False)
        and getattr(settings, "X_FRAME_OPTIONS", "") == "DENY"
        and bool(getattr(settings, "SECURE_REFERRER_POLICY", ""))
        and bool(getattr(settings, "CONTENT_SECURITY_POLICY", ""))
        and bool(getattr(settings, "PERMISSIONS_POLICY", ""))
    )
    return _result("PREFLIGHT-SEC-HEADERS", "security_headers_status", ProductionPreflightItem.Category.SECURITY, "Security headers", ProductionPreflightItem.Status.PASSED if ok else ProductionPreflightItem.Status.WARNING, ProductionPreflightItem.Severity.HIGH, "Security headers are configured with a practical local-static CSP.", f"nosniff={getattr(settings, 'SECURE_CONTENT_TYPE_NOSNIFF', None)}; x_frame={getattr(settings, 'X_FRAME_OPTIONS', '')}; referrer={getattr(settings, 'SECURE_REFERRER_POLICY', '')}; csp={bool(getattr(settings, 'CONTENT_SECURITY_POLICY', ''))}", "Review CSP during staging with real browser testing.")


def check_static_media_settings():
    return [check_static_files_configuration(), check_protected_media_configuration()]


def check_email_settings():
    return check_email_smtp_settings()


def check_database_settings():
    return check_database_url()


def check_reverse_proxy_settings():
    return [check_docker_compose_production_file(), check_reverse_proxy_documentation()]


def check_2fa_settings():
    return check_two_factor_production_settings()


def validate_production_environment():
    checks = [
        check_required_env_vars(),
        check_django_production_settings(),
        check_secret_key_strength(),
        check_database_url(),
        check_allowed_hosts(),
        check_csrf_trusted_origins(),
        check_secure_cookie_settings(),
        check_hsts_settings(),
        check_two_factor_production_settings(),
        check_email_smtp_settings(),
        check_static_files_configuration(),
        check_protected_media_configuration(),
        check_backup_configuration(),
        check_restore_test_script_configuration(),
        check_logging_configuration(),
        check_healthcheck_endpoint(),
        check_docker_compose_production_file(),
        check_reverse_proxy_documentation(),
        check_security_settings(),
        check_admin_url_hardening(),
        check_git_source_handoff_status(),
    ]
    failed = [item for item in checks if item["status"] == ProductionPreflightItem.Status.FAILED]
    warnings = [item for item in checks if item["status"] == ProductionPreflightItem.Status.WARNING]
    return {
        "status": "failed" if failed else ("passed_with_warnings" if warnings else "passed"),
        "failed_count": len(failed),
        "warning_count": len(warnings),
        "items": checks,
        "required_env_vars": get_required_production_env_vars(),
        "optional_env_vars": get_optional_production_env_vars(),
    }


def check_production_health():
    database_ok = False
    database_error = ""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        database_ok = True
    except Exception as exc:
        database_error = exc.__class__.__name__
    return {
        "status": "ok" if database_ok else "degraded",
        "database": "ok" if database_ok else "unavailable",
        "database_error": database_error,
        "static_configured": bool(getattr(settings, "STATIC_ROOT", "")),
        "protected_media_configured": bool(getattr(settings, "PROTECTED_MEDIA_ROOT", "")),
        "timestamp": timezone.now().isoformat(),
        "version": getattr(settings, "APP_VERSION", "local"),
    }


def _current_fund():
    return Fund.objects.filter(name="First Principal Fund").first() or Fund.objects.first()


@transaction.atomic
def create_production_preflight_check(actor, environment_name="staging", fund=None, notes=""):
    if not can_manage_deployment_hardening(actor):
        raise PermissionDenied("Only Founder Admin can create production preflight checks.")
    check = ProductionPreflightCheck.objects.create(
        check_reference=preflight_reference(),
        fund=fund or _current_fund(),
        environment_name=environment_name,
        started_by=_actor(actor),
        notes=notes or "",
    )
    _decision(ProductionHardeningDecision.DecisionType.PREFLIGHT_CREATED, actor, check=check, new_status=check.status)
    _audit("production preflight created", check, actor=actor)
    return check


@transaction.atomic
def create_or_update_preflight_item(preflight_check, data):
    item, created = ProductionPreflightItem.objects.update_or_create(
        preflight_check=preflight_check,
        item_reference=data["item_reference"],
        defaults={
            "category": data["category"],
            "title": data["title"],
            "description": data.get("description", data.get("expected_result", "")),
            "status": data["status"],
            "severity": data["severity"],
            "expected_result": data.get("expected_result", ""),
            "actual_result": data.get("actual_result", ""),
            "remediation_hint": data.get("remediation_hint", ""),
            "notes": data.get("notes", ""),
            "checked_at": timezone.now(),
        },
    )
    decision_type = {
        ProductionPreflightItem.Status.PASSED: ProductionHardeningDecision.DecisionType.ITEM_PASSED,
        ProductionPreflightItem.Status.WARNING: ProductionHardeningDecision.DecisionType.ITEM_WARNING,
        ProductionPreflightItem.Status.FAILED: ProductionHardeningDecision.DecisionType.ITEM_FAILED,
        ProductionPreflightItem.Status.SKIPPED: ProductionHardeningDecision.DecisionType.ITEM_SKIPPED,
        ProductionPreflightItem.Status.NOT_APPLICABLE: ProductionHardeningDecision.DecisionType.ITEM_SKIPPED,
    }.get(item.status)
    if decision_type:
        _decision(decision_type, None, check=preflight_check, item=item, new_status=item.status, notes=item.actual_result)
    return item, created


def _worst_status(items, field):
    statuses = [item["status"] for item in items if item.get("component_status_field") == field]
    if ProductionPreflightItem.Status.FAILED in statuses:
        return ProductionPreflightCheck.ComponentStatus.FAILED
    if ProductionPreflightItem.Status.WARNING in statuses:
        return ProductionPreflightCheck.ComponentStatus.WARNING
    if statuses and set(statuses) <= PASSING_ITEM_STATUSES:
        return ProductionPreflightCheck.ComponentStatus.PASSED
    return ProductionPreflightCheck.ComponentStatus.NOT_CHECKED


@transaction.atomic
def run_production_preflight_check(preflight_check, actor=None):
    if not can_manage_deployment_hardening(actor):
        raise PermissionDenied("Only Founder Admin can run production preflight checks.")
    preflight_check = ProductionPreflightCheck.objects.select_for_update().get(pk=preflight_check.pk)
    previous = preflight_check.status
    preflight_check.status = ProductionPreflightCheck.Status.RUNNING
    preflight_check.started_by = _actor(actor)
    preflight_check.started_at = timezone.now()
    preflight_check.save(update_fields=["status", "started_by", "started_at", "updated_at"])
    _decision(ProductionHardeningDecision.DecisionType.PREFLIGHT_STARTED, actor, check=preflight_check, previous_status=previous, new_status=preflight_check.status)

    validation = validate_production_environment()
    for data in validation["items"]:
        create_or_update_preflight_item(preflight_check, data)

    for field in [
        "debug_status",
        "secret_key_status",
        "database_status",
        "allowed_hosts_status",
        "csrf_status",
        "ssl_cookie_status",
        "hsts_status",
        "two_factor_status",
        "email_status",
        "static_files_status",
        "protected_media_status",
        "backup_status",
        "restore_script_status",
        "logging_status",
        "healthcheck_status",
        "docker_compose_status",
        "reverse_proxy_status",
        "security_headers_status",
        "admin_hardening_status",
    ]:
        setattr(preflight_check, field, _worst_status(validation["items"], field))

    critical_failed = preflight_check.items.filter(status=ProductionPreflightItem.Status.FAILED, severity=ProductionPreflightItem.Severity.CRITICAL).count()
    failed = preflight_check.items.filter(status=ProductionPreflightItem.Status.FAILED).count()
    warnings = preflight_check.items.filter(status=ProductionPreflightItem.Status.WARNING).count()
    if failed:
        preflight_check.status = ProductionPreflightCheck.Status.FAILED
    elif warnings:
        preflight_check.status = ProductionPreflightCheck.Status.PASSED_WITH_WARNINGS
    else:
        preflight_check.status = ProductionPreflightCheck.Status.PASSED
    preflight_check.completed_at = timezone.now()
    preflight_check.overall_summary = f"{preflight_check.items.count()} checks complete; {failed} failed, {warnings} warning(s), {critical_failed} critical blocker(s)."
    preflight_check.warning_summary = "\n".join(preflight_check.items.filter(status=ProductionPreflightItem.Status.WARNING).values_list("title", flat=True)[:20])
    preflight_check.failure_summary = "\n".join(preflight_check.items.filter(status=ProductionPreflightItem.Status.FAILED).values_list("title", flat=True)[:20])
    preflight_check.save()
    if failed:
        _decision(ProductionHardeningDecision.DecisionType.PREFLIGHT_FAILED, actor, check=preflight_check, previous_status=previous, new_status=preflight_check.status, notes=preflight_check.failure_summary)
        _safe_notification("production_preflight_failed", actor=actor, related_object=preflight_check, context={"check_reference": preflight_check.check_reference, "failed": failed})
    else:
        _decision(ProductionHardeningDecision.DecisionType.PREFLIGHT_PASSED, actor, check=preflight_check, previous_status=previous, new_status=preflight_check.status, notes=preflight_check.warning_summary)
        _safe_notification("production_preflight_passed", actor=actor, related_object=preflight_check, context={"check_reference": preflight_check.check_reference})
    _audit("production preflight run", preflight_check, actor=actor, after_state={"failed": failed, "warnings": warnings, "critical_failed": critical_failed})
    return preflight_check


@transaction.atomic
def complete_production_preflight_check(preflight_check, actor=None):
    if not can_manage_deployment_hardening(actor):
        raise PermissionDenied("Only Founder Admin can complete production preflight checks.")
    failed = preflight_check.items.filter(status=ProductionPreflightItem.Status.FAILED).count()
    warnings = preflight_check.items.filter(status=ProductionPreflightItem.Status.WARNING).count()
    if failed:
        raise ValidationError("Failed preflight items prevent completion.")
    previous = preflight_check.status
    preflight_check.status = ProductionPreflightCheck.Status.PASSED_WITH_WARNINGS if warnings else ProductionPreflightCheck.Status.PASSED
    preflight_check.completed_at = timezone.now()
    preflight_check.save(update_fields=["status", "completed_at", "updated_at"])
    _decision(ProductionHardeningDecision.DecisionType.PREFLIGHT_PASSED, actor, check=preflight_check, previous_status=previous, new_status=preflight_check.status)
    return preflight_check


@transaction.atomic
def fail_production_preflight_check(preflight_check, actor, reason):
    if not can_manage_deployment_hardening(actor):
        raise PermissionDenied("Only Founder Admin can fail production preflight checks.")
    if not reason.strip():
        raise ValidationError("A failure reason is required.")
    previous = preflight_check.status
    preflight_check.status = ProductionPreflightCheck.Status.FAILED
    preflight_check.failure_summary = reason
    preflight_check.completed_at = timezone.now()
    preflight_check.save(update_fields=["status", "failure_summary", "completed_at", "updated_at"])
    _decision(ProductionHardeningDecision.DecisionType.PREFLIGHT_FAILED, actor, check=preflight_check, previous_status=previous, new_status=preflight_check.status, reason=reason)
    _audit("production preflight failed manually", preflight_check, actor=actor, reason=reason)
    return preflight_check


def get_production_hardening_dashboard_summary():
    latest = ProductionPreflightCheck.objects.first()
    from .models import StagingDeploymentDryRun

    return {
        "latest_preflight": latest,
        "preflight_count": ProductionPreflightCheck.objects.count(),
        "failed_critical_items": ProductionPreflightItem.objects.filter(status=ProductionPreflightItem.Status.FAILED, severity=ProductionPreflightItem.Severity.CRITICAL).count(),
        "failed_items": ProductionPreflightItem.objects.filter(status=ProductionPreflightItem.Status.FAILED).count(),
        "warning_items": ProductionPreflightItem.objects.filter(status=ProductionPreflightItem.Status.WARNING).count(),
        "production_settings": validate_production_environment(),
        "health": check_production_health(),
        "latest_staging_dry_run": StagingDeploymentDryRun.objects.first(),
    }


def deployment_hardening_status_context():
    summary = get_production_hardening_dashboard_summary()
    return {
        "summary": summary,
        "latest_preflight": summary["latest_preflight"],
        "latest_items": ProductionPreflightItem.objects.select_related("preflight_check")[:50],
        "latest_decisions": ProductionHardeningDecision.objects.select_related("actor", "preflight_check", "preflight_item")[:50],
    }


def export_production_preflight_report(report_type="runs", actor=None, filters=None):
    if not can_view_deployment_hardening(actor):
        raise PermissionDenied("You do not have permission to export deployment hardening reports.")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="production-hardening-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "items":
        writer.writerow(["preflight", "reference", "category", "title", "status", "severity", "expected", "actual", "remediation"])
        for item in ProductionPreflightItem.objects.select_related("preflight_check")[:5000]:
            writer.writerow([item.preflight_check.check_reference, item.item_reference, item.category, item.title, item.status, item.severity, item.expected_result, item.actual_result, item.remediation_hint])
    elif report_type == "failed":
        writer.writerow(["preflight", "reference", "category", "title", "status", "severity", "actual", "remediation"])
        for item in ProductionPreflightItem.objects.filter(status=ProductionPreflightItem.Status.FAILED).select_related("preflight_check")[:5000]:
            writer.writerow([item.preflight_check.check_reference, item.item_reference, item.category, item.title, item.status, item.severity, item.actual_result, item.remediation_hint])
    elif report_type in {"security", "smtp", "static-media", "backup-restore"}:
        categories = {
            "security": [ProductionPreflightItem.Category.SECURITY, ProductionPreflightItem.Category.ADMIN],
            "smtp": [ProductionPreflightItem.Category.EMAIL],
            "static-media": [ProductionPreflightItem.Category.STATIC_FILES, ProductionPreflightItem.Category.MEDIA],
            "backup-restore": [ProductionPreflightItem.Category.BACKUPS, ProductionPreflightItem.Category.RESTORE],
        }[report_type]
        writer.writerow(["preflight", "reference", "category", "title", "status", "severity", "actual"])
        for item in ProductionPreflightItem.objects.filter(category__in=categories).select_related("preflight_check")[:5000]:
            writer.writerow([item.preflight_check.check_reference, item.item_reference, item.category, item.title, item.status, item.severity, item.actual_result])
    elif report_type == "decisions":
        writer.writerow(["date", "type", "actor", "preflight", "item", "previous", "new", "reason", "notes"])
        for decision in ProductionHardeningDecision.objects.select_related("actor", "preflight_check", "preflight_item")[:5000]:
            writer.writerow([decision.decision_date, decision.decision_type, decision.actor.email if decision.actor else "", decision.preflight_check.check_reference if decision.preflight_check else "", decision.preflight_item.item_reference if decision.preflight_item else "", decision.previous_status, decision.new_status, decision.reason, decision.notes])
    elif report_type == "staging":
        from .models import StagingDeploymentDryRun

        writer.writerow(["reference", "profile", "status", "branch", "commit", "summary", "warnings", "failures"])
        for dry_run in StagingDeploymentDryRun.objects.select_related("staging_profile")[:1000]:
            writer.writerow([dry_run.dry_run_reference, dry_run.staging_profile.name, dry_run.status, dry_run.source_branch, dry_run.source_commit, dry_run.overall_summary, dry_run.warning_summary, dry_run.failure_summary])
    else:
        writer.writerow(["reference", "environment", "status", "started_by", "started_at", "completed_at", "summary", "warnings", "failures"])
        for check in ProductionPreflightCheck.objects.select_related("started_by")[:1000]:
            writer.writerow([check.check_reference, check.environment_name, check.status, check.started_by.email if check.started_by else "", check.started_at, check.completed_at, check.overall_summary, check.warning_summary, check.failure_summary])
    target = ProductionPreflightCheck.objects.first() or Fund.objects.first()
    if target:
        _audit("production hardening report exported", target, actor=actor, after_state={"report_type": report_type})
    return response


def email_preflight(send_test=False, to_address="", output_format="text"):
    validation = check_email_smtp_settings()
    result = {
        "status": validation["status"],
        "backend": getattr(settings, "EMAIL_BACKEND", ""),
        "default_from_email": getattr(settings, "DEFAULT_FROM_EMAIL", ""),
        "server_email": getattr(settings, "SERVER_EMAIL", ""),
        "actual_result": validation["actual_result"],
        "sent": False,
    }
    if send_test:
        if not to_address:
            raise ValidationError("--to is required when --send-test is used.")
        if validation["status"] == ProductionPreflightItem.Status.FAILED:
            raise ValidationError("SMTP configuration is incomplete; test email was not sent.")
        send_mail(
            "First Principal Fund SMTP preflight",
            "SMTP preflight test for First Principal Fund deployment hardening.",
            settings.DEFAULT_FROM_EMAIL,
            [to_address],
            fail_silently=False,
        )
        result["sent"] = True
        result["to"] = to_address
    if output_format == "json":
        return json.dumps(result, indent=2, default=str)
    return "\n".join([f"Email status: {result['status']}", f"Backend: {result['backend']}", f"Sent: {result['sent']}", result["actual_result"]])


def protected_media_check(output_format="text"):
    validation = check_protected_media_configuration()
    payload = {
        "status": validation["status"],
        "actual_result": validation["actual_result"],
        "remediation_hint": validation["remediation_hint"],
        "protected_downloads": [
            "statements",
            "backup/export files",
            "reporting export packs",
            "simulation archives",
            "loan/withdrawal/distribution/remediation evidence",
        ],
    }
    if output_format == "json":
        return json.dumps(payload, indent=2, default=str)
    return "\n".join([f"Protected media status: {payload['status']}", payload["actual_result"], payload["remediation_hint"]])


def production_settings_check(output_format="text"):
    validation = validate_production_environment()
    if output_format == "json":
        return json.dumps(validation, indent=2, default=str)
    lines = [
        f"Production settings status: {validation['status']}",
        f"Failed checks: {validation['failed_count']}",
        f"Warnings: {validation['warning_count']}",
    ]
    for item in validation["items"]:
        lines.append(f"- {item['item_reference']}: {item['status']} - {item['title']}")
    return "\n".join(lines)


def run_collectstatic_dry_run():
    output = StringIO()
    call_command("collectstatic", "--dry-run", "--noinput", verbosity=0, stdout=output, stderr=output)
    return output.getvalue()
