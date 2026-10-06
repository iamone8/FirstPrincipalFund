import csv
import fnmatch
import hashlib
import importlib
import json
import os
import re
import subprocess
import sys
import zipfile
from contextlib import contextmanager
from io import BytesIO, StringIO
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.db import transaction
from django.http import HttpResponse
from django.test import Client
from django.utils import timezone

from .deployment_hardening import run_collectstatic_dry_run
from .models import (
    AuditLog,
    NotificationEventLog,
    NotificationMessage,
    ProductionPreflightCheck,
    ProductionPreflightItem,
    ProductionSimulationRun,
    SimulationEvidenceArchive,
    StagingDeploymentDecision,
    StagingDeploymentDryRun,
    StagingDeploymentStep,
    StagingEnvironmentProfile,
    StagingReleaseArtifact,
)
from .services import (
    is_auditor,
    is_founder_admin,
    is_secretary,
    is_treasurer,
    queue_created_notification,
)


STAGING_STAFF_ROLES = {"Founder Admin", "Treasurer", "Secretary", "Auditor"}
FORBIDDEN_TRACKED_PATTERNS = [
    ".env",
    ".env.production",
    ".env.staging",
    ".sqlite_deps/*",
    ".verify_deps/*",
    ".local_deps/*",
    "db.sqlite3",
    "*.sqlite3",
    "media/*",
    "protected/*",
    "backups/*",
    "exports/*",
    "*.zip",
    "__pycache__/*",
    "*/__pycache__/*",
    ".venv/*",
    "node_modules/*",
]
ALLOWED_ENV_EXAMPLES = {".env.example", ".env.production.example", ".env.staging.example"}
LARGE_FILE_WARNING_BYTES = 50 * 1024 * 1024
LARGE_FILE_CRITICAL_BYTES = 100 * 1024 * 1024
LARGE_FILE_CANDIDATE_EXTENSIONS = {".mp4", ".mov", ".m4v", ".avi", ".zip", ".7z", ".tar", ".gz", ".pdf", ".psd", ".ai"}
CHECK_STATUS_ORDER = {
    StagingDeploymentDryRun.CheckStatus.FAILED: 3,
    StagingDeploymentDryRun.CheckStatus.WARNING: 2,
    StagingDeploymentDryRun.CheckStatus.PASSED: 1,
    StagingDeploymentDryRun.CheckStatus.NOT_CHECKED: 0,
}


def staging_reference(prefix="FPF-STAGE"):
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


def _decision(decision_type, actor=None, *, profile=None, dry_run=None, step=None, artifact=None, previous_status="", new_status="", reason="", notes=""):
    return StagingDeploymentDecision.objects.create(
        staging_profile=profile,
        dry_run=dry_run,
        step=step,
        artifact=artifact,
        decision_type=decision_type,
        actor=_actor(actor),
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
                event_reference=staging_reference("FPF-NOTIF-EVT"),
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


def can_view_staging_deployment(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_manage_staging_deployment(user):
    return bool(getattr(user, "is_authenticated", False) and is_founder_admin(user) and not is_auditor(user))


def require_staging_deployment_view(user):
    if not can_view_staging_deployment(user):
        raise PermissionDenied("You do not have permission to view staging deployment records.")


def require_staging_deployment_manage(user):
    if not can_manage_staging_deployment(user):
        raise PermissionDenied("Only Founder Admin can manage staging deployment dry runs.")


def _run_git(args, timeout=30):
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=settings.BASE_DIR,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except Exception as exc:
        return 127, "", str(exc)


def redact_remote_url(remote):
    if not remote:
        return ""
    return re.sub(r"(https?://)([^/@]+@)", r"\1", remote)


def get_git_source_status():
    repo_code, repo_root, repo_error = _run_git(["rev-parse", "--show-toplevel"])
    branch_code, branch, _ = _run_git(["branch", "--show-current"])
    commit_code, commit, _ = _run_git(["rev-parse", "--short", "HEAD"])
    remote_code, remote, remote_error = _run_git(["remote", "get-url", "origin"])
    modified_code, modified_text, modified_error = _run_git(["ls-files", "--modified", "--deleted", "-z"], timeout=5)
    untracked_code, untracked_text, untracked_error = _run_git(["ls-files", "--others", "--exclude-standard", "-z"], timeout=60)
    tracked_code, tracked_text, tracked_error = _run_git(["ls-files", "-z"])
    tracked_files = [item for item in tracked_text.split("\0") if item] if tracked_code == 0 else []
    modified_files = [item for item in modified_text.split("\0") if item] if modified_code == 0 else []
    untracked_files = [item for item in untracked_text.split("\0") if item] if untracked_code == 0 else []
    summary_parts = []
    if modified_code == 0 and modified_files:
        summary_parts.append(f"{len(modified_files)} tracked file(s) modified/deleted")
    elif modified_code != 0:
        summary_parts.append(f"Tracked modification scan unavailable: {modified_error}")
    if untracked_files:
        summary_parts.append(f"{len(untracked_files)} untracked file(s) not yet committed")
    working_tree_summary = "\n".join(summary_parts) if summary_parts else "clean"
    remote_redacted = redact_remote_url(remote)
    return {
        "is_git_repository": repo_code == 0,
        "repository_root": repo_root if repo_code == 0 else "",
        "repository_error": "" if repo_code == 0 else repo_error,
        "branch": branch if branch_code == 0 else "",
        "commit": commit if commit_code == 0 else "",
        "remote_origin": remote_redacted if remote_code == 0 else "",
        "remote_error": "" if remote_code == 0 else remote_error,
        "remote_is_github": "github.com" in remote_redacted.lower(),
        "working_tree_summary": working_tree_summary,
        "working_tree_dirty": bool(modified_files or untracked_files),
        "modified_files": modified_files,
        "modified_files_available": modified_code == 0,
        "modified_files_error": "" if modified_code == 0 else modified_error,
        "untracked_files": untracked_files,
        "untracked_files_available": untracked_code == 0,
        "untracked_files_error": "" if untracked_code == 0 else untracked_error,
        "tracked_files": tracked_files,
        "tracked_files_available": tracked_code == 0,
        "tracked_files_error": "" if tracked_code == 0 else tracked_error,
    }


def _matches_forbidden(path):
    normal = path.replace("\\", "/").strip("/")
    if normal in ALLOWED_ENV_EXAMPLES:
        return False
    for pattern in FORBIDDEN_TRACKED_PATTERNS:
        if fnmatch.fnmatch(normal, pattern) or normal.startswith(pattern.rstrip("/*") + "/"):
            return True
    return False


def detect_tracked_forbidden_files(tracked_files=None):
    if tracked_files is None:
        tracked_files = get_git_source_status()["tracked_files"]
    return sorted({path for path in tracked_files if _matches_forbidden(path)})


def detect_large_static_files(paths=None, warning_threshold=LARGE_FILE_WARNING_BYTES, critical_threshold=LARGE_FILE_CRITICAL_BYTES):
    candidates = []
    if paths is None:
        tracked = get_git_source_status()["tracked_files"]
        paths = [
            path
            for path in tracked
            if (path.startswith("static/") or path.startswith("static\\"))
            and Path(path.replace("\\", "/")).suffix.lower() in LARGE_FILE_CANDIDATE_EXTENSIONS
        ]
        if "static/videos/login_background.mp4" not in paths:
            paths.append("static/videos/login_background.mp4")
    for item in paths:
        if isinstance(item, tuple):
            rel_path, size = item
        else:
            rel_path = str(item).replace("\\", "/")
            file_path = settings.BASE_DIR / rel_path
            if not file_path.exists() or not file_path.is_file():
                continue
            size = file_path.stat().st_size
        if size >= warning_threshold:
            candidates.append(
                {
                    "path": rel_path,
                    "size_bytes": size,
                    "severity": "critical" if size >= critical_threshold else "warning",
                    "message": "Above GitHub hard limit" if size >= critical_threshold else "Above GitHub normal browser warning threshold",
                }
            )
    return candidates


def validate_git_source_handoff():
    git_status = get_git_source_status()
    tracked_files = git_status.get("tracked_files", [])
    forbidden = detect_tracked_forbidden_files(tracked_files)
    large_file_paths = [
        path
        for path in tracked_files
        if (path.startswith("static/") or path.startswith("static\\"))
        and Path(path.replace("\\", "/")).suffix.lower() in LARGE_FILE_CANDIDATE_EXTENSIONS
    ]
    if "static/videos/login_background.mp4" not in large_file_paths:
        large_file_paths.append("static/videos/login_background.mp4")
    large_files = detect_large_static_files(large_file_paths)
    required_files = [".gitignore", ".dockerignore", ".env.example", ".env.production.example", ".env.staging.example"]
    missing_required = [path for path in required_files if not (settings.BASE_DIR / path).exists()]
    failures = []
    warnings = []
    if not git_status["is_git_repository"]:
        failures.append("Git repository not detected.")
    if not git_status["branch"]:
        warnings.append("Current branch could not be detected.")
    if not git_status["commit"]:
        warnings.append("Current commit could not be detected.")
    if not git_status["remote_origin"]:
        warnings.append("Remote origin is not configured.")
    elif not git_status["remote_is_github"]:
        warnings.append("Remote origin is not a GitHub URL.")
    if forbidden:
        failures.append(f"{len(forbidden)} forbidden tracked path(s) detected.")
    if missing_required:
        failures.append("Missing source-control safety files: " + ", ".join(missing_required))
    if large_files:
        warnings.append(f"{len(large_files)} large static file(s) should be reviewed before GitHub handoff.")
    status = "failed" if failures else "warning" if warnings else "passed"
    return {
        "status": status,
        "branch": git_status["branch"],
        "commit": git_status["commit"],
        "remote_origin": git_status["remote_origin"],
        "remote_is_github": git_status["remote_is_github"],
        "working_tree_summary": git_status["working_tree_summary"],
        "working_tree_dirty": git_status["working_tree_dirty"],
        "forbidden_files": forbidden,
        "large_files": large_files,
        "missing_required_files": missing_required,
        "failures": failures,
        "warnings": warnings,
        "example_env_files_allowed": sorted(ALLOWED_ENV_EXAMPLES),
        "tracked_file_count": len(git_status.get("tracked_files", [])),
    }


def _parse_env_example(path):
    values = {}
    file_path = settings.BASE_DIR / path
    if not file_path.exists():
        return values
    for line in file_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _looks_like_secret(key, value):
    if not value:
        return False
    lower = value.lower()
    if any(token in lower for token in ["replace", "example", "placeholder", "smtp-user", "fpf_user", "/app/", "db:5432"]):
        return False
    if key in {"SECRET_KEY", "EMAIL_HOST_PASSWORD", "POSTGRES_PASSWORD"}:
        return True
    if "PASSWORD" in key or "SECRET" in key or "TOKEN" in key:
        return len(value) > 0
    return False


def check_staging_env_template():
    required = [
        "DJANGO_SETTINGS_MODULE",
        "SECRET_KEY",
        "DATABASE_URL",
        "ALLOWED_HOSTS",
        "CSRF_TRUSTED_ORIGINS",
        "EMAIL_BACKEND",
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
        "SECURITY_DEVELOPMENT_2FA_BYPASS",
    ]
    payload = {}
    failures = []
    warnings = []
    for filename in [".env.staging.example", ".env.production.example"]:
        values = _parse_env_example(filename)
        missing = [name for name in required if not values.get(name)]
        suspicious = [name for name, value in values.items() if _looks_like_secret(name, value)]
        if missing:
            failures.append(f"{filename} missing: {', '.join(missing)}")
        if suspicious:
            failures.append(f"{filename} contains non-placeholder secret-like values: {', '.join(suspicious)}")
        if values.get("DJANGO_SETTINGS_MODULE") != "first_principal_fund.settings_prod":
            failures.append(f"{filename} must document DJANGO_SETTINGS_MODULE=first_principal_fund.settings_prod")
        if values.get("SECURITY_DEVELOPMENT_2FA_BYPASS", "").lower() != "false":
            failures.append(f"{filename} must disable SECURITY_DEVELOPMENT_2FA_BYPASS")
        if "console" in values.get("EMAIL_BACKEND", "").lower():
            warnings.append(f"{filename} uses console email backend; staging should use SMTP sandbox.")
        payload[filename] = {
            "exists": bool(values),
            "documented_keys": sorted(values.keys()),
            "missing": missing,
            "suspicious_secret_keys": suspicious,
        }
    status = "failed" if failures else "warning" if warnings else "passed"
    return {"status": status, "files": payload, "failures": failures, "warnings": warnings}


@contextmanager
def _temporary_env(env):
    original = {key: os.environ.get(key) for key in env}
    os.environ.update(env)
    try:
        yield
    finally:
        for key, value in original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _dummy_prod_env():
    return {
        "SECRET_KEY": "staging-dummy-secret-key-that-is-long-enough-for-validation-2026",
        "DATABASE_URL": "postgresql://fpf_user:replace-db-password@db:5432/first_principal_fund_staging",
        "ALLOWED_HOSTS": "staging.example.com",
        "CSRF_TRUSTED_ORIGINS": "https://staging.example.com",
        "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "EMAIL_HOST": "smtp.example.com",
        "EMAIL_PORT": "587",
        "EMAIL_HOST_USER": "smtp-user",
        "EMAIL_HOST_PASSWORD": "replace-smtp-password",
        "DEFAULT_FROM_EMAIL": "First Principal Fund Staging <no-reply@example.com>",
        "SERVER_EMAIL": "server-errors@example.com",
        "ADMIN_EMAILS": "admin@example.com",
        "STATIC_ROOT": "/app/staticfiles",
        "MEDIA_ROOT": "/app/media",
        "PROTECTED_MEDIA_ROOT": "/app/media/protected",
        "BACKUP_ROOT": "/app/backups",
        "SECURITY_DEVELOPMENT_2FA_BYPASS": "False",
        "SECURE_SSL_REDIRECT": "True",
        "DJANGO_SECURE_PROXY_SSL_HEADER": "True",
    }


def check_prod_settings_with_staging_env():
    module_name = "first_principal_fund.settings_prod"
    try:
        with _temporary_env(_dummy_prod_env()):
            sys.modules.pop(module_name, None)
            module = importlib.import_module(module_name)
        failures = []
        if getattr(module, "DEBUG", True):
            failures.append("DEBUG is not False.")
        if getattr(module, "SECURITY_DEVELOPMENT_2FA_BYPASS", True):
            failures.append("2FA development bypass is not False.")
        if not getattr(module, "SESSION_COOKIE_SECURE", False) or not getattr(module, "CSRF_COOKIE_SECURE", False):
            failures.append("Secure cookies are not enabled.")
        if "console" in getattr(module, "EMAIL_BACKEND", "").lower():
            failures.append("Console email backend is not acceptable for staging/prod.")
        status = "failed" if failures else "passed"
        return {"status": status, "failures": failures, "warnings": [], "actual_result": "settings_prod imported with dummy staging env; values redacted."}
    except Exception as exc:
        return {"status": "failed", "failures": [f"{exc.__class__.__name__}: {exc}"], "warnings": [], "actual_result": "settings_prod import failed with dummy staging env."}


def check_docker_compose_prod_config():
    path = settings.BASE_DIR / "docker-compose.prod.yml"
    if not path.exists():
        return {"status": "failed", "failures": ["docker-compose.prod.yml is missing."], "warnings": [], "actual_result": "Missing production compose file."}
    text = path.read_text(encoding="utf-8", errors="replace")
    failures = []
    warnings = []
    if "gunicorn" not in text:
        failures.append("Web service production command should use gunicorn.")
    if "runserver" in text:
        failures.append("Production compose must not use runserver.")
    if ".env.production" not in text:
        warnings.append("Production compose should use .env.production as env_file.")
    if "healthcheck:" not in text:
        warnings.append("Production compose has no healthcheck.")
    if "restart:" not in text:
        warnings.append("Production compose has no restart policy.")
    if "postgres_data:" not in text and "DATABASE_URL" not in text:
        warnings.append("Database volume or managed DB option is not obvious.")
    if re.search(r"(SECRET_KEY|PASSWORD)\s*[:=]\s*['\"]?[^${\n#]+", text):
        failures.append("Production compose appears to hardcode a secret-like value.")
    status = "failed" if failures else "warning" if warnings else "passed"
    return {"status": status, "failures": failures, "warnings": warnings, "actual_result": "docker-compose.prod.yml reviewed; no build/deploy was performed."}


def check_docker_build_plan():
    dockerfile = settings.BASE_DIR / "Dockerfile"
    dockerignore = settings.BASE_DIR / ".dockerignore"
    failures = []
    warnings = []
    if not dockerfile.exists():
        failures.append("Dockerfile is missing.")
    if not dockerignore.exists():
        failures.append(".dockerignore is missing.")
    else:
        text = dockerignore.read_text(encoding="utf-8", errors="replace")
        for expected in [".env", ".sqlite_deps", ".verify_deps", ".local_deps", "media", "protected", "backups", "exports", "*.zip"]:
            if expected not in text:
                warnings.append(f".dockerignore does not visibly exclude {expected}.")
    status = "failed" if failures else "warning" if warnings else "passed"
    return {"status": status, "failures": failures, "warnings": warnings, "actual_result": "Docker build plan reviewed. Run docker compose -f docker-compose.prod.yml build manually during staging rehearsal."}


def check_collectstatic_plan():
    try:
        output = run_collectstatic_dry_run()
        missing_assets = []
        for rel_path in ["static/images/brand/fpf_logo.png", "static/images/brand/favicon-512.png", "static/videos/login_background.mp4"]:
            if not (settings.BASE_DIR / rel_path).exists():
                missing_assets.append(rel_path)
        status = "failed" if missing_assets else "passed"
        return {"status": status, "failures": [f"Missing static asset: {path}" for path in missing_assets], "warnings": [], "actual_result": output[-4000:] or "collectstatic dry-run completed."}
    except Exception as exc:
        return {"status": "failed", "failures": [str(exc)], "warnings": [], "actual_result": "collectstatic dry-run failed."}


def check_migration_plan():
    output = StringIO()
    try:
        call_command("makemigrations", "--check", "--dry-run", verbosity=0, stdout=output, stderr=output)
        return {"status": "passed", "failures": [], "warnings": [], "actual_result": output.getvalue() or "No model changes without migrations detected."}
    except SystemExit as exc:
        return {"status": "failed", "failures": [f"makemigrations exited {exc}"], "warnings": [], "actual_result": output.getvalue()}
    except Exception as exc:
        return {"status": "failed", "failures": [str(exc)], "warnings": [], "actual_result": output.getvalue() or "Migration plan check failed."}


def check_healthcheck_plan():
    client = Client(raise_request_exception=False, HTTP_HOST="localhost")
    public = client.get("/health/")
    deep = client.get("/health/deep/")
    failures = []
    warnings = []
    if public.status_code != 200:
        failures.append(f"/health/ returned {public.status_code}.")
    if deep.status_code not in {302, 403}:
        warnings.append(f"/health/deep/ returned {deep.status_code}; expected protected route.")
    status = "failed" if failures else "warning" if warnings else "passed"
    return {"status": status, "failures": failures, "warnings": warnings, "actual_result": f"/health/={public.status_code}; /health/deep/={deep.status_code}."}


def check_smtp_sandbox_config():
    env = _parse_env_example(".env.staging.example")
    failures = []
    warnings = []
    if "console" in env.get("EMAIL_BACKEND", "").lower():
        failures.append("Staging example must not use console email backend.")
    for key in ["EMAIL_HOST", "EMAIL_PORT", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD"]:
        if not env.get(key):
            failures.append(f"{key} is missing from .env.staging.example.")
    if env.get("EMAIL_HOST") and "example" not in env.get("EMAIL_HOST", "").lower() and "mailpit" not in env.get("EMAIL_HOST", "").lower():
        warnings.append("SMTP host is not an obvious sandbox placeholder.")
    status = "failed" if failures else "warning" if warnings else "passed"
    return {"status": status, "failures": failures, "warnings": warnings, "actual_result": "SMTP sandbox placeholders validated. No test email was sent."}


def check_protected_media_plan():
    protected_root = Path(getattr(settings, "PROTECTED_MEDIA_ROOT", settings.MEDIA_ROOT / "protected"))
    failures = []
    warnings = []
    if not protected_root:
        failures.append("PROTECTED_MEDIA_ROOT is not configured.")
    if Path(getattr(settings, "STATIC_ROOT", "")) == protected_root:
        failures.append("PROTECTED_MEDIA_ROOT overlaps STATIC_ROOT.")
    protected_routes = [
        "/statements/1/download/",
        "/production-simulation/archives/1/download/",
        "/staging-deployment/artifacts/1/download/",
    ]
    status = "failed" if failures else "warning" if warnings else "passed"
    return {
        "status": status,
        "failures": failures,
        "warnings": warnings,
        "actual_result": f"Protected media root configured as {protected_root}. Protected route-only downloads documented.",
        "protected_routes": protected_routes,
    }


def check_backup_restore_dry_run_plan():
    scripts = [
        "deployment/scripts/backup_database.sh",
        "deployment/scripts/backup_media.sh",
        "deployment/scripts/backup_full.sh",
        "deployment/scripts/restore_database_dry_run.sh",
        "deployment/scripts/verify_backup.sh",
    ]
    missing = [path for path in scripts if not (settings.BASE_DIR / path).exists()]
    text = (settings.BASE_DIR / "deployment/scripts/restore_database_dry_run.sh").read_text(encoding="utf-8", errors="replace") if not missing else ""
    failures = [f"Missing script: {path}" for path in missing]
    warnings = []
    if text and "RESTORE_TEST_DATABASE_URL" not in text:
        warnings.append("Restore dry-run script should require RESTORE_TEST_DATABASE_URL.")
    status = "failed" if failures else "warning" if warnings else "passed"
    return {"status": status, "failures": failures, "warnings": warnings, "actual_result": "Backup/restore scripts reviewed. No restore was executed."}


def check_reverse_proxy_config_examples():
    caddy = settings.BASE_DIR / "deployment/Caddyfile.example"
    nginx = settings.BASE_DIR / "deployment/nginx.conf.example"
    failures = []
    warnings = []
    if not caddy.exists():
        warnings.append("Caddy example is missing.")
    if not nginx.exists():
        warnings.append("Nginx example is missing; Caddy example is sufficient for this dry run if documented.")
    doc = settings.BASE_DIR / "deployment/README.md"
    if not doc.exists() or "SECURE_PROXY_SSL_HEADER" not in doc.read_text(encoding="utf-8", errors="replace"):
        warnings.append("Reverse proxy headers should be documented in deployment/README.md.")
    status = "failed" if failures else "warning" if warnings else "passed"
    return {"status": status, "failures": failures, "warnings": warnings, "actual_result": f"Caddy example={'yes' if caddy.exists() else 'no'}; Nginx example={'yes' if nginx.exists() else 'no'}."}


def check_production_preflight_integration():
    latest = ProductionPreflightCheck.objects.first()
    if latest is None:
        return {"status": "warning", "failures": [], "warnings": ["No production preflight record exists yet."], "actual_result": "Run python manage.py production_preflight before real staging."}
    critical_failed = latest.items.filter(status=ProductionPreflightItem.Status.FAILED, severity=ProductionPreflightItem.Severity.CRITICAL).count()
    status = "failed" if critical_failed else ("warning" if latest.status == ProductionPreflightCheck.Status.PASSED_WITH_WARNINGS else "passed")
    return {"status": status, "failures": [f"{critical_failed} critical preflight item(s) failed."] if critical_failed else [], "warnings": [], "actual_result": f"{latest.check_reference}: {latest.get_status_display()}."}


def check_production_simulation_integration():
    latest = ProductionSimulationRun.objects.first()
    if latest is None:
        return {"status": "warning", "failures": [], "warnings": ["No production simulation run exists yet."], "actual_result": "Run production simulation before real staging."}
    failed_critical = latest.checks.filter(status="failed", severity="critical").count()
    status = "failed" if failed_critical else ("warning" if latest.status == ProductionSimulationRun.Status.PASSED_WITH_WARNINGS else "passed")
    archive = SimulationEvidenceArchive.objects.first()
    return {
        "status": status,
        "failures": [f"{failed_critical} critical simulation check(s) failed."] if failed_critical else [],
        "warnings": [] if archive else ["No production simulation evidence archive exists yet."],
        "actual_result": f"{latest.run_reference}: {latest.get_status_display()}; latest archive={archive.archive_reference if archive else 'none'}.",
    }


def _status_to_check(status):
    if status == "failed":
        return StagingDeploymentDryRun.CheckStatus.FAILED
    if status in {"warning", "passed_with_warnings"}:
        return StagingDeploymentDryRun.CheckStatus.WARNING
    if status == "passed":
        return StagingDeploymentDryRun.CheckStatus.PASSED
    return StagingDeploymentDryRun.CheckStatus.NOT_CHECKED


def _step_status(status):
    if status == "failed":
        return StagingDeploymentStep.Status.FAILED
    if status in {"warning", "passed_with_warnings"}:
        return StagingDeploymentStep.Status.WARNING
    if status == "passed":
        return StagingDeploymentStep.Status.PASSED
    return StagingDeploymentStep.Status.NOT_STARTED


def create_staging_environment_profile(actor, data):
    if not can_manage_staging_deployment(actor):
        raise PermissionDenied("Only Founder Admin can create staging profiles.")
    profile = StagingEnvironmentProfile.objects.create(
        profile_reference=staging_reference("FPF-STAGE-PROFILE"),
        created_by=_actor(actor),
        **data,
    )
    _decision(StagingDeploymentDecision.DecisionType.PROFILE_CREATED, actor, profile=profile, new_status=profile.status)
    _audit("staging environment profile created", profile, actor=actor)
    return profile


def update_staging_environment_profile(profile, actor, data):
    if not can_manage_staging_deployment(actor):
        raise PermissionDenied("Only Founder Admin can update staging profiles.")
    before = _object_state(profile)
    profile = StagingEnvironmentProfile.objects.select_for_update().get(pk=profile.pk)
    for field, value in data.items():
        if hasattr(profile, field):
            setattr(profile, field, value)
    profile.save()
    _decision(StagingDeploymentDecision.DecisionType.PROFILE_UPDATED, actor, profile=profile, new_status=profile.status)
    _audit("staging environment profile updated", profile, actor=actor, before_state=before)
    return profile


def create_staging_deployment_dry_run(actor, profile, data=None):
    if not can_manage_staging_deployment(actor):
        raise PermissionDenied("Only Founder Admin can create staging deployment dry runs.")
    data = data or {}
    source = validate_git_source_handoff()
    dry_run = StagingDeploymentDryRun.objects.create(
        dry_run_reference=staging_reference("FPF-STAGE-RUN"),
        staging_profile=profile,
        title=data.get("title") or "Staging Deployment Dry Run",
        source_branch=source.get("branch", ""),
        source_commit=source.get("commit", ""),
        source_remote_redacted=source.get("remote_origin", ""),
        started_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    seed_staging_deployment_steps(dry_run, actor=actor)
    _decision(StagingDeploymentDecision.DecisionType.DRY_RUN_CREATED, actor, profile=profile, dry_run=dry_run, new_status=dry_run.status)
    _audit("staging deployment dry run created", dry_run, actor=actor)
    return dry_run


DEFAULT_STAGING_STEPS = [
    ("STAGE-GIT-SOURCE", StagingDeploymentStep.Category.GIT_SOURCE, "GitHub source handoff", "python manage.py git_source_handoff_check", "Git repo, GitHub remote, ignore files, and forbidden tracked files are checked.", StagingDeploymentStep.Severity.CRITICAL),
    ("STAGE-ENV-TEMPLATE", StagingDeploymentStep.Category.ENVIRONMENT, "Staging environment template", "python manage.py staging_env_template_check", ".env.staging.example and .env.production.example contain placeholders only.", StagingDeploymentStep.Severity.CRITICAL),
    ("STAGE-PROD-SETTINGS", StagingDeploymentStep.Category.PRODUCTION_SETTINGS, "Production settings import", "DJANGO_SETTINGS_MODULE=first_principal_fund.settings_prod python manage.py check", "Production settings import with safe dummy staging env.", StagingDeploymentStep.Severity.CRITICAL),
    ("STAGE-DOCKER-COMPOSE", StagingDeploymentStep.Category.DOCKER, "Production Docker compose readiness", "docker compose -f docker-compose.prod.yml config", "Production compose is reviewed without deployment.", StagingDeploymentStep.Severity.HIGH),
    ("STAGE-DOCKER-BUILD-PLAN", StagingDeploymentStep.Category.DOCKER, "Docker build plan", "docker compose -f docker-compose.prod.yml build", "Build command is documented and .dockerignore excludes runtime data.", StagingDeploymentStep.Severity.WARNING),
    ("STAGE-COLLECTSTATIC", StagingDeploymentStep.Category.STATIC_FILES, "Collectstatic dry-run", "python manage.py collectstatic --dry-run --noinput", "Static collection can be rehearsed and branding assets exist.", StagingDeploymentStep.Severity.HIGH),
    ("STAGE-MIGRATION-PLAN", StagingDeploymentStep.Category.MIGRATIONS, "Migration plan", "python manage.py makemigrations --check --dry-run", "No model changes are missing migrations.", StagingDeploymentStep.Severity.CRITICAL),
    ("STAGE-HEALTHCHECK", StagingDeploymentStep.Category.HEALTHCHECK, "Healthcheck routes", "python manage.py healthcheck", "/health/ is safe and /health/deep/ remains protected.", StagingDeploymentStep.Severity.HIGH),
    ("STAGE-SMTP-SANDBOX", StagingDeploymentStep.Category.EMAIL, "SMTP sandbox readiness", "python manage.py email_preflight", "SMTP sandbox settings are documented; no email is sent by default.", StagingDeploymentStep.Severity.HIGH),
    ("STAGE-PROTECTED-MEDIA", StagingDeploymentStep.Category.PROTECTED_MEDIA, "Protected media plan", "python manage.py protected_media_check", "Protected downloads remain route-only.", StagingDeploymentStep.Severity.CRITICAL),
    ("STAGE-BACKUP-RESTORE", StagingDeploymentStep.Category.BACKUP_RESTORE, "Backup/restore dry-run plan", "deployment/scripts/restore_database_dry_run.sh", "Restore rehearsal uses disposable database only.", StagingDeploymentStep.Severity.HIGH),
    ("STAGE-REVERSE-PROXY", StagingDeploymentStep.Category.REVERSE_PROXY, "Reverse proxy examples", "", "Caddy/nginx examples and proxy headers are documented.", StagingDeploymentStep.Severity.WARNING),
    ("STAGE-PRODUCTION-PREFLIGHT", StagingDeploymentStep.Category.PRODUCTION_PREFLIGHT, "Production preflight integration", "python manage.py production_preflight", "Latest deployment hardening status is surfaced.", StagingDeploymentStep.Severity.CRITICAL),
    ("STAGE-PRODUCTION-SIMULATION", StagingDeploymentStep.Category.PRODUCTION_SIMULATION, "Production simulation integration", "python manage.py production_simulation_status", "Latest production simulation status is surfaced.", StagingDeploymentStep.Severity.CRITICAL),
]


def seed_staging_deployment_steps(dry_run, actor=None):
    created = 0
    updated = 0
    for index, (reference, category, title, command, expected, severity) in enumerate(DEFAULT_STAGING_STEPS, start=1):
        _, was_created = StagingDeploymentStep.objects.update_or_create(
            dry_run=dry_run,
            step_reference=reference,
            defaults={
                "sequence": index,
                "category": category,
                "title": title,
                "description": expected,
                "command_preview": command,
                "expected_result": expected,
                "severity": severity,
            },
        )
        created += int(was_created)
        updated += int(not was_created)
    _audit("staging deployment steps seeded", dry_run, actor=actor, after_state={"created": created, "updated": updated})
    return {"created": created, "updated": updated}


STEP_CHECKS = {
    "STAGE-GIT-SOURCE": validate_git_source_handoff,
    "STAGE-ENV-TEMPLATE": check_staging_env_template,
    "STAGE-PROD-SETTINGS": check_prod_settings_with_staging_env,
    "STAGE-DOCKER-COMPOSE": check_docker_compose_prod_config,
    "STAGE-DOCKER-BUILD-PLAN": check_docker_build_plan,
    "STAGE-COLLECTSTATIC": check_collectstatic_plan,
    "STAGE-MIGRATION-PLAN": check_migration_plan,
    "STAGE-HEALTHCHECK": check_healthcheck_plan,
    "STAGE-SMTP-SANDBOX": check_smtp_sandbox_config,
    "STAGE-PROTECTED-MEDIA": check_protected_media_plan,
    "STAGE-BACKUP-RESTORE": check_backup_restore_dry_run_plan,
    "STAGE-REVERSE-PROXY": check_reverse_proxy_config_examples,
    "STAGE-PRODUCTION-PREFLIGHT": check_production_preflight_integration,
    "STAGE-PRODUCTION-SIMULATION": check_production_simulation_integration,
}


@transaction.atomic
def run_staging_step(step, actor=None):
    if not can_manage_staging_deployment(actor):
        raise PermissionDenied("Only Founder Admin can run staging deployment steps.")
    step = StagingDeploymentStep.objects.select_for_update().select_related("dry_run").get(pk=step.pk)
    check_func = STEP_CHECKS.get(step.step_reference)
    if check_func is None:
        result = {"status": "not_applicable", "failures": [], "warnings": ["No automated check is defined."], "actual_result": "Manual review step."}
    else:
        result = check_func()
    previous = step.status
    step.status = _step_status(result.get("status"))
    step.actual_result = result.get("actual_result") or json.dumps(result, indent=2, default=str)
    step.remediation_hint = "\n".join(result.get("failures", []) + result.get("warnings", []))
    step.evidence_reference = step.step_reference
    step.checked_by = _actor(actor)
    step.checked_at = timezone.now()
    step.save(update_fields=["status", "actual_result", "remediation_hint", "evidence_reference", "checked_by", "checked_at", "updated_at"])
    decision_type = {
        StagingDeploymentStep.Status.PASSED: StagingDeploymentDecision.DecisionType.STEP_PASSED,
        StagingDeploymentStep.Status.WARNING: StagingDeploymentDecision.DecisionType.STEP_WARNING,
        StagingDeploymentStep.Status.FAILED: StagingDeploymentDecision.DecisionType.STEP_FAILED,
    }.get(step.status)
    if decision_type:
        _decision(decision_type, actor, dry_run=step.dry_run, step=step, previous_status=previous, new_status=step.status, notes=step.actual_result[:2000])
    return step, result


@transaction.atomic
def run_staging_deployment_dry_run(dry_run, actor=None):
    if not can_manage_staging_deployment(actor):
        raise PermissionDenied("Only Founder Admin can run staging deployment dry runs.")
    dry_run = StagingDeploymentDryRun.objects.select_for_update().select_related("staging_profile").get(pk=dry_run.pk)
    previous = dry_run.status
    dry_run.status = StagingDeploymentDryRun.Status.RUNNING
    dry_run.started_by = _actor(actor)
    dry_run.started_at = timezone.now()
    dry_run.completed_at = None
    dry_run.save(update_fields=["status", "started_by", "started_at", "completed_at", "updated_at"])
    _decision(StagingDeploymentDecision.DecisionType.DRY_RUN_STARTED, actor, profile=dry_run.staging_profile, dry_run=dry_run, previous_status=previous, new_status=dry_run.status)

    source = validate_git_source_handoff()
    dry_run.source_branch = source.get("branch", "")
    dry_run.source_commit = source.get("commit", "")
    dry_run.source_remote_redacted = source.get("remote_origin", "")
    if dry_run.steps.count() == 0:
        seed_staging_deployment_steps(dry_run, actor=actor)
    results = {}
    for step in dry_run.steps.order_by("sequence", "id"):
        updated, result = run_staging_step(step, actor=actor)
        results[updated.step_reference] = result

    status_map = {
        "STAGE-GIT-SOURCE": "git_source_status",
        "STAGE-ENV-TEMPLATE": "environment_status",
        "STAGE-PROD-SETTINGS": "production_settings_status",
        "STAGE-DOCKER-COMPOSE": "docker_build_status",
        "STAGE-DOCKER-BUILD-PLAN": "docker_build_status",
        "STAGE-COLLECTSTATIC": "collectstatic_status",
        "STAGE-MIGRATION-PLAN": "migration_plan_status",
        "STAGE-HEALTHCHECK": "healthcheck_status",
        "STAGE-SMTP-SANDBOX": "smtp_sandbox_status",
        "STAGE-PROTECTED-MEDIA": "protected_media_status",
        "STAGE-BACKUP-RESTORE": "backup_restore_drill_status",
        "STAGE-REVERSE-PROXY": "reverse_proxy_status",
        "STAGE-PRODUCTION-PREFLIGHT": "production_preflight_status",
        "STAGE-PRODUCTION-SIMULATION": "simulation_status",
    }
    for reference, field in status_map.items():
        step = dry_run.steps.filter(step_reference=reference).first()
        if step:
            setattr(dry_run, field, _status_to_check(step.status))
    return complete_staging_deployment_dry_run(dry_run, actor=actor)


def _summarise_dry_run(dry_run):
    failed = dry_run.steps.filter(status=StagingDeploymentStep.Status.FAILED).count()
    warnings = dry_run.steps.filter(status=StagingDeploymentStep.Status.WARNING).count()
    critical_failed = dry_run.steps.filter(status=StagingDeploymentStep.Status.FAILED, severity=StagingDeploymentStep.Severity.CRITICAL).count()
    return failed, warnings, critical_failed


@transaction.atomic
def complete_staging_deployment_dry_run(dry_run, actor=None):
    dry_run = StagingDeploymentDryRun.objects.select_for_update().get(pk=dry_run.pk)
    previous = dry_run.status
    failed, warnings, critical_failed = _summarise_dry_run(dry_run)
    if critical_failed or failed:
        dry_run.status = StagingDeploymentDryRun.Status.FAILED
    elif warnings:
        dry_run.status = StagingDeploymentDryRun.Status.PASSED_WITH_WARNINGS
    else:
        dry_run.status = StagingDeploymentDryRun.Status.PASSED
    dry_run.completed_at = timezone.now()
    dry_run.overall_summary = f"{dry_run.steps.count()} staging checks complete; {failed} failed, {warnings} warning(s), {critical_failed} critical blocker(s)."
    dry_run.warning_summary = "\n".join(dry_run.steps.filter(status=StagingDeploymentStep.Status.WARNING).values_list("title", flat=True)[:20])
    dry_run.failure_summary = "\n".join(dry_run.steps.filter(status=StagingDeploymentStep.Status.FAILED).values_list("title", flat=True)[:20])
    dry_run.save()
    if dry_run.status == StagingDeploymentDryRun.Status.FAILED:
        _decision(StagingDeploymentDecision.DecisionType.DRY_RUN_FAILED, actor, profile=dry_run.staging_profile, dry_run=dry_run, previous_status=previous, new_status=dry_run.status, notes=dry_run.failure_summary)
        _safe_notification("staging_dry_run_failed", actor=actor, related_object=dry_run, context={"dry_run_reference": dry_run.dry_run_reference, "failed": failed})
    else:
        _decision(StagingDeploymentDecision.DecisionType.DRY_RUN_PASSED, actor, profile=dry_run.staging_profile, dry_run=dry_run, previous_status=previous, new_status=dry_run.status, notes=dry_run.warning_summary)
        _safe_notification("staging_dry_run_passed", actor=actor, related_object=dry_run, context={"dry_run_reference": dry_run.dry_run_reference})
    _audit("staging deployment dry run completed", dry_run, actor=actor, after_state={"failed": failed, "warnings": warnings, "critical_failed": critical_failed})
    return dry_run


@transaction.atomic
def fail_staging_deployment_dry_run(dry_run, actor, reason):
    if not can_manage_staging_deployment(actor):
        raise PermissionDenied("Only Founder Admin can fail staging dry runs.")
    if not reason.strip():
        raise ValidationError("A failure reason is required.")
    dry_run = StagingDeploymentDryRun.objects.select_for_update().get(pk=dry_run.pk)
    previous = dry_run.status
    dry_run.status = StagingDeploymentDryRun.Status.FAILED
    dry_run.failure_summary = reason
    dry_run.completed_at = timezone.now()
    dry_run.save(update_fields=["status", "failure_summary", "completed_at", "updated_at"])
    _decision(StagingDeploymentDecision.DecisionType.DRY_RUN_FAILED, actor, profile=dry_run.staging_profile, dry_run=dry_run, previous_status=previous, new_status=dry_run.status, reason=reason)
    _audit("staging deployment dry run failed manually", dry_run, actor=actor, reason=reason)
    return dry_run


@transaction.atomic
def cancel_staging_deployment_dry_run(dry_run, actor, reason=""):
    if not can_manage_staging_deployment(actor):
        raise PermissionDenied("Only Founder Admin can cancel staging dry runs.")
    dry_run = StagingDeploymentDryRun.objects.select_for_update().get(pk=dry_run.pk)
    previous = dry_run.status
    dry_run.status = StagingDeploymentDryRun.Status.CANCELLED
    dry_run.completed_at = timezone.now()
    dry_run.notes = "\n".join(filter(None, [dry_run.notes, reason]))
    dry_run.save(update_fields=["status", "completed_at", "notes", "updated_at"])
    _decision(StagingDeploymentDecision.DecisionType.DRY_RUN_CANCELLED, actor, profile=dry_run.staging_profile, dry_run=dry_run, previous_status=previous, new_status=dry_run.status, reason=reason)
    _audit("staging deployment dry run cancelled", dry_run, actor=actor, reason=reason)
    return dry_run


def _csv_rows(headers, rows):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue()


def _archive_files_for_dry_run(dry_run):
    git_status = validate_git_source_handoff()
    env_check = check_staging_env_template()
    prod_settings = check_prod_settings_with_staging_env()
    docker_report = check_docker_compose_prod_config()
    collectstatic_report = check_collectstatic_plan()
    migration_report = check_migration_plan()
    health_report = check_healthcheck_plan()
    smtp_report = check_smtp_sandbox_config()
    media_report = check_protected_media_plan()
    backup_report = check_backup_restore_dry_run_plan()
    proxy_report = check_reverse_proxy_config_examples()
    preflight_report = check_production_preflight_integration()
    simulation_report = check_production_simulation_integration()
    manifest = {
        "archive_type": "staging_deployment_evidence",
        "dry_run_reference": dry_run.dry_run_reference,
        "generated_at": timezone.now().isoformat(),
        "exclusions": [".env", ".env.production", ".env.staging", "databases", "protected media contents", "backups", "exports", "member-sensitive data"],
    }
    files = {
        "README.txt": (
            "First Principal Fund staging deployment dry-run evidence archive.\n"
            "This archive is readiness evidence only. It does not deploy the application and excludes secrets, databases, protected media, backups, exports, and member-sensitive data by default.\n"
        ),
        "manifest.json": json.dumps(manifest, indent=2, default=str),
        "git_source_status.json": json.dumps(git_status, indent=2, default=str),
        "forbidden_files_report.csv": _csv_rows(["path"], [[path] for path in git_status.get("forbidden_files", [])]),
        "large_files_report.csv": _csv_rows(["path", "size_bytes", "severity", "message"], [[row["path"], row["size_bytes"], row["severity"], row["message"]] for row in git_status.get("large_files", [])]),
        "env_template_check.json": json.dumps(env_check, indent=2, default=str),
        "production_settings_check.json": json.dumps(prod_settings, indent=2, default=str),
        "docker_compose_report.json": json.dumps(docker_report, indent=2, default=str),
        "collectstatic_report.txt": collectstatic_report.get("actual_result", ""),
        "migration_plan_report.txt": migration_report.get("actual_result", ""),
        "healthcheck_report.json": json.dumps(health_report, indent=2, default=str),
        "smtp_sandbox_report.json": json.dumps(smtp_report, indent=2, default=str),
        "protected_media_report.json": json.dumps(media_report, indent=2, default=str),
        "backup_restore_drill_report.txt": backup_report.get("actual_result", ""),
        "reverse_proxy_report.txt": proxy_report.get("actual_result", ""),
        "production_preflight_summary.csv": _csv_rows(
            ["reference", "environment", "status", "summary", "warnings", "failures"],
            [[check.check_reference, check.environment_name, check.status, check.overall_summary, check.warning_summary, check.failure_summary] for check in ProductionPreflightCheck.objects.all()[:1000]],
        ),
        "production_simulation_summary.csv": _csv_rows(
            ["reference", "title", "status", "summary", "warnings", "failures"],
            [[run.run_reference, run.title, run.status, run.overall_summary, run.warning_summary, run.failure_summary] for run in ProductionSimulationRun.objects.all()[:1000]],
        ),
        "staging_dry_run_steps.csv": _csv_rows(
            ["reference", "category", "title", "status", "severity", "actual", "remediation"],
            [[step.step_reference, step.category, step.title, step.status, step.severity, step.actual_result, step.remediation_hint] for step in dry_run.steps.all()],
        ),
        "staging_dry_run_summary.json": json.dumps(
            {
                "reference": dry_run.dry_run_reference,
                "status": dry_run.status,
                "source_branch": dry_run.source_branch,
                "source_commit": dry_run.source_commit,
                "source_remote_redacted": dry_run.source_remote_redacted,
                "overall_summary": dry_run.overall_summary,
                "warning_summary": dry_run.warning_summary,
                "failure_summary": dry_run.failure_summary,
            },
            indent=2,
            default=str,
        ),
        "command_outputs.txt": (
            "Recommended staging rehearsal commands:\n"
            "python manage.py git_source_handoff_check\n"
            "python manage.py staging_env_template_check\n"
            "python manage.py staging_deployment_dry_run --profile \"Local Staging Dry Run\" --generate-archive\n"
            "python manage.py production_preflight\n"
            "python manage.py production_simulation_status\n"
            "python manage.py test\n"
        ),
        "docs_index.txt": (
            "docs/staging-deployment-dry-run.md\n"
            "docs/production-deployment-hardening.md\n"
            "docs/production-simulation-and-local-pilot-signoff.md\n"
            "deployment/README.md\n"
        ),
    }
    return files, manifest


@transaction.atomic
def generate_staging_release_artifact(dry_run, actor=None):
    return generate_staging_evidence_archive(dry_run, actor=actor)


@transaction.atomic
def generate_staging_evidence_archive(dry_run, actor=None):
    if not can_manage_staging_deployment(actor):
        raise PermissionDenied("Only Founder Admin can generate staging evidence archives.")
    dry_run = StagingDeploymentDryRun.objects.select_for_update().select_related("staging_profile").get(pk=dry_run.pk)
    artifact = StagingReleaseArtifact.objects.create(
        artifact_reference=staging_reference("FPF-STAGE-ART"),
        dry_run=dry_run,
        title=f"Staging evidence archive for {dry_run.dry_run_reference}",
        artifact_type=StagingReleaseArtifact.ArtifactType.STAGING_EVIDENCE_ARCHIVE,
        status=StagingReleaseArtifact.Status.GENERATING,
        generated_by=_actor(actor),
    )
    try:
        buffer = BytesIO()
        files, manifest = _archive_files_for_dry_run(dry_run)
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for name, content in files.items():
                zip_file.writestr(name, content)
        payload = buffer.getvalue()
        filename = f"{artifact.artifact_reference}.zip"
        artifact.file.save(filename, ContentFile(payload), save=False)
        artifact.filename = filename
        artifact.file_size_bytes = len(payload)
        artifact.checksum_sha256 = hashlib.sha256(payload).hexdigest()
        artifact.status = StagingReleaseArtifact.Status.COMPLETED
        artifact.generated_at = timezone.now()
        artifact.manifest = manifest
        artifact.error_message = ""
        artifact.save()
        dry_run.evidence_archive = artifact
        dry_run.save(update_fields=["evidence_archive", "updated_at"])
        _decision(StagingDeploymentDecision.DecisionType.ARTIFACT_GENERATED, actor, profile=dry_run.staging_profile, dry_run=dry_run, artifact=artifact, new_status=artifact.status)
        _audit("staging evidence archive generated", artifact, actor=actor, after_state={"filename": filename, "checksum": artifact.checksum_sha256})
        _safe_notification("staging_artifact_generated", actor=actor, related_object=artifact, context={"artifact_reference": artifact.artifact_reference, "dry_run_reference": dry_run.dry_run_reference})
        return artifact
    except Exception as exc:
        artifact.status = StagingReleaseArtifact.Status.FAILED
        artifact.error_message = str(exc)
        artifact.generated_at = timezone.now()
        artifact.save(update_fields=["status", "error_message", "generated_at", "updated_at"])
        _audit("staging evidence archive failed", artifact, actor=actor, reason=str(exc))
        raise


def protected_staging_artifact_download(artifact, actor, request=None):
    if not can_view_staging_deployment(actor):
        _audit("denied staging artifact download", artifact, actor=actor, request=request)
        raise PermissionDenied("You do not have permission to download staging artifacts.")
    if not artifact.file:
        raise ValidationError("No artifact file is attached.")
    from .pilot_read_only import is_external_read_only
    if artifact.status == StagingReleaseArtifact.Status.COMPLETED and not is_external_read_only():
        previous = artifact.status
        artifact.status = StagingReleaseArtifact.Status.DOWNLOADED
        artifact.downloaded_by = _actor(actor)
        artifact.downloaded_at = timezone.now()
        artifact.save(update_fields=["status", "downloaded_by", "downloaded_at", "updated_at"])
        _decision(StagingDeploymentDecision.DecisionType.ARTIFACT_DOWNLOADED, actor, dry_run=artifact.dry_run, artifact=artifact, previous_status=previous, new_status=artifact.status)
    _audit("staging artifact downloaded", artifact, actor=actor, request=request)
    return artifact.file


def get_staging_deployment_dashboard_summary():
    latest_dry_run = StagingDeploymentDryRun.objects.first()
    latest_artifact = StagingReleaseArtifact.objects.first()
    latest_steps = latest_dry_run.steps.all() if latest_dry_run else StagingDeploymentStep.objects.none()
    git_status = validate_git_source_handoff()
    return {
        "profile_count": StagingEnvironmentProfile.objects.count(),
        "dry_run_count": StagingDeploymentDryRun.objects.count(),
        "latest_profile": StagingEnvironmentProfile.objects.first(),
        "latest_dry_run": latest_dry_run,
        "failed_critical_steps": latest_steps.filter(status=StagingDeploymentStep.Status.FAILED, severity=StagingDeploymentStep.Severity.CRITICAL).count(),
        "failed_steps": latest_steps.filter(status=StagingDeploymentStep.Status.FAILED).count(),
        "warning_steps": latest_steps.filter(status=StagingDeploymentStep.Status.WARNING).count(),
        "git_source_status": git_status,
        "latest_artifact": latest_artifact,
        "latest_preflight": ProductionPreflightCheck.objects.first(),
        "latest_simulation": ProductionSimulationRun.objects.first(),
        "recommended_next_action": "Resolve critical staging dry-run failures." if latest_dry_run and latest_dry_run.status == StagingDeploymentDryRun.Status.FAILED else "Run staging_deployment_dry_run and generate evidence before real staging.",
    }


def staging_deployment_status_context():
    summary = get_staging_deployment_dashboard_summary()
    return {
        "summary": summary,
        "latest_dry_run": summary["latest_dry_run"],
        "latest_steps": summary["latest_dry_run"].steps.select_related("dry_run")[:80] if summary["latest_dry_run"] else StagingDeploymentStep.objects.none(),
        "latest_decisions": StagingDeploymentDecision.objects.select_related("actor", "staging_profile", "dry_run", "step", "artifact")[:80],
    }


def export_staging_deployment_report(actor=None, filters=None):
    if not can_view_staging_deployment(actor):
        raise PermissionDenied("You do not have permission to export staging deployment reports.")
    report_type = (filters or {}).get("report_type", "dry-runs")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="staging-deployment-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "profiles":
        writer.writerow(["reference", "name", "type", "status", "domain", "smtp_status", "reverse_proxy", "created_at"])
        for profile in StagingEnvironmentProfile.objects.all()[:1000]:
            writer.writerow([profile.profile_reference, profile.name, profile.environment_type, profile.status, profile.domain_placeholder, profile.smtp_config_status, profile.reverse_proxy_type, profile.created_at])
    elif report_type == "steps":
        writer.writerow(["dry_run", "reference", "category", "title", "status", "severity", "actual", "remediation"])
        for step in StagingDeploymentStep.objects.select_related("dry_run")[:5000]:
            writer.writerow([step.dry_run.dry_run_reference, step.step_reference, step.category, step.title, step.status, step.severity, step.actual_result, step.remediation_hint])
    elif report_type == "failed-steps":
        writer.writerow(["dry_run", "reference", "category", "title", "status", "severity", "remediation"])
        for step in StagingDeploymentStep.objects.filter(status=StagingDeploymentStep.Status.FAILED).select_related("dry_run")[:5000]:
            writer.writerow([step.dry_run.dry_run_reference, step.step_reference, step.category, step.title, step.status, step.severity, step.remediation_hint])
    elif report_type == "git-source":
        status = validate_git_source_handoff()
        writer.writerow(["metric", "value"])
        for key, value in status.items():
            if key != "tracked_files":
                writer.writerow([key, json.dumps(value, default=str) if isinstance(value, (list, dict)) else value])
    elif report_type == "artifacts":
        writer.writerow(["reference", "dry_run", "type", "status", "filename", "size", "checksum", "generated_at", "downloaded_at"])
        for artifact in StagingReleaseArtifact.objects.select_related("dry_run")[:1000]:
            writer.writerow([artifact.artifact_reference, artifact.dry_run.dry_run_reference if artifact.dry_run else "", artifact.artifact_type, artifact.status, artifact.filename, artifact.file_size_bytes, artifact.checksum_sha256, artifact.generated_at, artifact.downloaded_at])
    elif report_type == "decisions":
        writer.writerow(["date", "type", "actor", "profile", "dry_run", "step", "artifact", "previous", "new", "reason", "notes"])
        for decision in StagingDeploymentDecision.objects.select_related("actor", "staging_profile", "dry_run", "step", "artifact")[:5000]:
            writer.writerow([decision.decision_date, decision.decision_type, decision.actor.email if decision.actor else "", decision.staging_profile.profile_reference if decision.staging_profile else "", decision.dry_run.dry_run_reference if decision.dry_run else "", decision.step.step_reference if decision.step else "", decision.artifact.artifact_reference if decision.artifact else "", decision.previous_status, decision.new_status, decision.reason, decision.notes])
    else:
        writer.writerow(["reference", "profile", "title", "status", "branch", "commit", "started_at", "completed_at", "summary", "warnings", "failures"])
        for dry_run in StagingDeploymentDryRun.objects.select_related("staging_profile")[:1000]:
            writer.writerow([dry_run.dry_run_reference, dry_run.staging_profile.name, dry_run.title, dry_run.status, dry_run.source_branch, dry_run.source_commit, dry_run.started_at, dry_run.completed_at, dry_run.overall_summary, dry_run.warning_summary, dry_run.failure_summary])
    target = StagingDeploymentDryRun.objects.first() or StagingEnvironmentProfile.objects.first()
    if target:
        _audit("staging deployment report exported", target, actor=actor, after_state={"report_type": report_type})
    return response
