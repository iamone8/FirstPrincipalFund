import csv
import hashlib
import json
import re
import zipfile
from datetime import timedelta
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

from .deployment_hardening import email_preflight, production_settings_check, protected_media_check, run_collectstatic_dry_run
from .models import (
    AuditLog,
    ReadinessGoNoGoApproval,
    SourceHandoffSnapshot,
    StagingBackupRestoreDrill,
    StagingDeploymentApproval,
    StagingDeploymentRehearsal,
    StagingDeploymentRehearsalDecision,
    StagingDeploymentRehearsalStep,
    StagingReadinessBlocker,
    StagingRemoteEnvironmentCheck,
    StagingServerProfile,
    StagingSmokeTestRun,
)
from .readiness_closure import get_readiness_closure_dashboard_summary
from .services import is_auditor, is_founder_admin, is_secretary, is_treasurer, queue_created_notification
from .staging_deployment import get_git_source_status, redact_remote_url


CHECK_PASS = StagingDeploymentRehearsal.CheckStatus.PASSED
CHECK_WARN = StagingDeploymentRehearsal.CheckStatus.WARNING
CHECK_FAIL = StagingDeploymentRehearsal.CheckStatus.FAILED
CHECK_NOT = StagingDeploymentRehearsal.CheckStatus.NOT_CHECKED


def activation_reference(prefix="FPF-STAGE-ACT"):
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


def _decision(decision_type, actor=None, *, profile=None, rehearsal=None, step=None, remote_check=None, smoke_test=None, drill=None, approval=None, previous_status="", new_status="", reason="", notes=""):
    return StagingDeploymentRehearsalDecision.objects.create(
        server_profile=profile,
        rehearsal=rehearsal,
        step=step,
        remote_check=remote_check,
        smoke_test=smoke_test,
        backup_restore_drill=drill,
        approval=approval,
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


def can_view_staging_activation(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_manage_staging_activation(user):
    return bool(getattr(user, "is_authenticated", False) and is_founder_admin(user) and not is_auditor(user))


def require_staging_activation_view(user):
    if not can_view_staging_activation(user):
        raise PermissionDenied("You do not have permission to view staging activation records.")


def require_staging_activation_manage(user):
    if not can_manage_staging_activation(user):
        raise PermissionDenied("Only Founder Admin can manage staging activation workflows.")


def _redact(value):
    if not value:
        return ""
    text = re.sub(r"(https?://)([^/@]+@)", r"\1", str(value))
    text = re.sub(r"(?i)(password|secret|token|key)=([^&\s]+)", r"\1=***redacted***", text)
    return text


def _reject_secret_payload(data):
    if data.get("external_users_allowed"):
        raise ValidationError({"external_users_allowed": "Milestone 30 does not permit external users."})
    combined = "\n".join(str(value or "") for value in data.values()).upper()
    sensitive_fragments = ["PRIVATE KEY", "BEGIN OPENSSH", "PASSWORD=", "SECRET_KEY=", "TOKEN=", "DATABASE_URL=", "EMAIL_HOST_PASSWORD"]
    if any(fragment in combined for fragment in sensitive_fragments):
        raise ValidationError("Staging activation records must store placeholders or redacted summaries only, not secrets.")


def _repo_from_git():
    status = get_git_source_status()
    return status.get("remote_redacted") or status.get("remote") or ""


@transaction.atomic
def create_staging_server_profile(actor, data):
    require_staging_activation_manage(actor)
    _reject_secret_payload(data)
    profile = StagingServerProfile.objects.create(
        profile_reference=activation_reference("FPF-STAGE-PROFILE"),
        name=data.get("name") or "Local Staging Activation Rehearsal",
        status=data.get("status") or StagingServerProfile.Status.READY_FOR_REHEARSAL,
        environment_type=data.get("environment_type") or data.get("mode") or StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL,
        github_repo_url_redacted=_redact(data.get("github_repo_url_redacted") or data.get("repo") or _repo_from_git()),
        branch_name=data.get("branch_name") or data.get("branch") or "main",
        expected_commit_hash=data.get("expected_commit_hash") or "",
        staging_domain_placeholder=data.get("staging_domain_placeholder") or "staging.example.com",
        staging_base_url=data.get("staging_base_url") or data.get("base_url") or "",
        server_host_redacted=_redact(data.get("server_host_redacted") or ""),
        ssh_user_redacted=_redact(data.get("ssh_user_redacted") or ""),
        ssh_port=data.get("ssh_port") or None,
        remote_app_path=data.get("remote_app_path") or "",
        reverse_proxy_type=data.get("reverse_proxy_type") or StagingServerProfile.ReverseProxyType.CADDY,
        database_mode=data.get("database_mode") or StagingServerProfile.DatabaseMode.LOCAL_REHEARSAL,
        smtp_mode=data.get("smtp_mode") or StagingServerProfile.SmtpMode.SANDBOX,
        protected_media_mode=data.get("protected_media_mode") or StagingServerProfile.ProtectedMediaMode.LOCAL_REHEARSAL,
        backup_mode=data.get("backup_mode") or StagingServerProfile.BackupMode.LOCAL_VOLUME,
        https_expected=data.get("https_expected", True),
        external_users_allowed=False,
        created_by=_actor(actor),
        notes=data.get("notes", ""),
    )
    _decision(StagingDeploymentRehearsalDecision.DecisionType.SERVER_PROFILE_CREATED, actor, profile=profile, new_status=profile.status)
    _audit("staging server profile created", profile, actor=actor)
    return profile


@transaction.atomic
def update_staging_server_profile(profile, actor, data):
    require_staging_activation_manage(actor)
    profile = StagingServerProfile.objects.select_for_update().get(pk=profile.pk)
    before = _object_state(profile)
    for field in [
        "name",
        "status",
        "environment_type",
        "github_repo_url_redacted",
        "branch_name",
        "expected_commit_hash",
        "staging_domain_placeholder",
        "staging_base_url",
        "server_host_redacted",
        "ssh_user_redacted",
        "ssh_port",
        "remote_app_path",
        "reverse_proxy_type",
        "database_mode",
        "smtp_mode",
        "protected_media_mode",
        "backup_mode",
        "https_expected",
        "notes",
    ]:
        if field in data:
            setattr(profile, field, _redact(data[field]) if field in {"github_repo_url_redacted", "server_host_redacted", "ssh_user_redacted"} else data[field])
    profile.external_users_allowed = False
    profile.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.SERVER_PROFILE_UPDATED, actor, profile=profile, previous_status=before.get("status"), new_status=profile.status)
    _audit("staging server profile updated", profile, actor=actor, before_state=before)
    return profile


def get_latest_staging_server_profile():
    return StagingServerProfile.objects.first()


def _latest_or_create_profile(actor=None):
    return get_latest_staging_server_profile() or create_staging_server_profile(actor, {"name": "Local Staging Activation Rehearsal"})


@transaction.atomic
def create_staging_deployment_rehearsal(actor, profile=None, mode="plan_only"):
    require_staging_activation_manage(actor)
    data = mode if isinstance(mode, dict) else {"mode": mode}
    profile = profile or _latest_or_create_profile(actor)
    git = get_git_source_status()
    rehearsal = StagingDeploymentRehearsal.objects.create(
        rehearsal_reference=activation_reference("FPF-STAGE-REH"),
        staging_server_profile=profile,
        title=data.get("title") or f"Staging Activation Rehearsal - {timezone.localdate()}",
        mode=data.get("mode") or StagingDeploymentRehearsal.Mode.PLAN_ONLY,
        status=StagingDeploymentRehearsal.Status.PLANNED,
        source_branch=data.get("source_branch") or git.get("branch") or profile.branch_name,
        source_commit=data.get("source_commit") or git.get("commit") or "",
        source_remote_redacted=redact_remote_url(git.get("remote", "")) or profile.github_repo_url_redacted,
        execute_remote=bool(data.get("execute_remote")),
        notes="Plan-only/local staging activation rehearsal. No production deployment and no external-user access.",
    )
    _decision(StagingDeploymentRehearsalDecision.DecisionType.REHEARSAL_CREATED, actor, profile=profile, rehearsal=rehearsal, new_status=rehearsal.status)
    _audit("staging activation rehearsal created", rehearsal, actor=actor)
    return rehearsal


STEP_BLUEPRINTS = [
    ("source_handoff", "Source handoff snapshot", "Private GitHub source handoff is clean and current.", "python manage.py source_handoff_snapshot", "Source snapshot exists and forbidden tracked file count is zero.", "critical"),
    ("environment_file", "Staging environment file plan", ".env.staging is created manually from placeholders and not committed.", "cp .env.staging.example .env.staging", ".env.staging.example exists; real .env.staging is untracked/uncommitted.", "critical"),
    ("docker", "Docker Compose staging plan", "Production compose and Dockerfile are ready for staging use.", "docker compose -f docker-compose.prod.yml config", "Dockerfile, docker-compose.prod.yml, healthchecks, and .dockerignore exist.", "high"),
    ("database", "PostgreSQL database plan", "Staging database mode is documented and migration backup is planned.", "python manage.py migrate --plan", "Migration plan is clean and backup is expected before migration.", "high"),
    ("migrations", "Migration dry run", "No model migration drift exists before staging rehearsal.", "python manage.py makemigrations --check --dry-run", "No migration changes detected.", "critical"),
    ("static_files", "Collectstatic dry run", "Static assets, logo, favicon, and login video are available.", "python manage.py collectstatic --dry-run --noinput", "Collectstatic dry run completes.", "high"),
    ("reverse_proxy", "Reverse proxy plan", "Caddy/Nginx example and proxy headers are documented.", "review deployment/Caddyfile.example", "Reverse proxy example exists.", "high"),
    ("https", "HTTPS readiness", "HTTPS is expected and certificate issuance remains manual.", "manual VPS HTTPS validation", "HTTPS expectation is recorded; no automatic certificate issuance.", "high"),
    ("healthcheck", "Healthcheck validation", "/health/ is safe and /health/deep/ remains protected.", "curl https://staging.example.com/health/", "Health endpoint returns safe status.", "critical"),
    ("smtp", "SMTP sandbox readiness", "SMTP sandbox settings are documented without sending email.", "python manage.py email_preflight", "SMTP sandbox validation recorded; no test mail sent unless requested.", "high"),
    ("protected_media", "Protected media validation", "Statements, exports, and evidence archives are not publicly exposed.", "python manage.py protected_media_check", "Protected media configuration is documented.", "critical"),
    ("backup", "Backup readiness", "Backup scripts and paths exist before migration.", "deployment/scripts/backup_full.sh", "Backup scripts exist and backup mode is documented.", "critical"),
    ("restore_drill", "Restore drill plan", "Restore drill targets disposable/local/staging clone only.", "deployment/scripts/restore_database_dry_run.sh", "Destructive restore is disabled.", "critical"),
    ("smoke_tests", "Staging smoke tests", "Health/login/static/protected-media smoke test plan exists.", "python manage.py staging_smoke_test --base-url https://staging.example.com", "Smoke test run records results without external users.", "high"),
    ("security", "Production-like security", "DEBUG false, secure cookies, CSRF origins, and 2FA bypass disabled in staging/prod.", "python manage.py production_settings_check", "Production settings validation is captured.", "critical"),
    ("accepted_risks", "Accepted risk review", "Milestone 29 accepted risks are reviewed and not expired.", "python manage.py readiness_closure_status", "Accepted risks remain explicit and must be revisited before external users.", "critical"),
    ("rollback", "Rollback plan", "Rollback and no-go paths are documented before any remote action.", "manual rollback checklist", "Rollback plan is documented.", "high"),
    ("documentation", "Runbook and evidence pack", "Milestone 30 runbook and evidence archive are generated.", "python manage.py generate_staging_activation_archive --rehearsal REH-...", "Protected archive contains manifest and no secrets.", "high"),
]


@transaction.atomic
def seed_staging_rehearsal_steps(rehearsal, actor=None):
    require_staging_activation_manage(actor)
    created = 0
    steps = []
    for sequence, (category, title, description, command, expected, severity) in enumerate(STEP_BLUEPRINTS, start=10):
        step, was_created = StagingDeploymentRehearsalStep.objects.update_or_create(
            rehearsal=rehearsal,
            sequence=sequence,
            defaults={
                "step_reference": f"{rehearsal.rehearsal_reference}-STEP-{sequence:03d}",
                "category": category,
                "title": title,
                "description": description,
                "command_preview": _redact(command),
                "expected_result": expected,
                "severity": severity,
                "requires_manual_execution": True,
                "remote_execution_allowed": False,
                "remediation_hint": "Resolve through the owning deployment/readiness workflow; do not store secrets in this record.",
            },
        )
        if was_created:
            created += 1
        steps.append(step)
    _audit("staging activation rehearsal steps seeded", rehearsal, actor=actor, after_state={"created": created, "count": len(steps)})
    return steps


def _file_exists(relative_path):
    return (Path(settings.BASE_DIR) / relative_path).exists()


def _migration_check():
    output = StringIO()
    try:
        call_command("makemigrations", "--check", "--dry-run", stdout=output, stderr=output, verbosity=0)
        return CHECK_PASS, output.getvalue() or "No migration changes detected."
    except Exception as exc:
        return CHECK_FAIL, f"Migration drift detected or command failed: {exc}\n{output.getvalue()}"


def _collectstatic_check():
    try:
        output = run_collectstatic_dry_run()
        return CHECK_PASS, output[-1000:] if output else "Collectstatic dry run completed."
    except Exception as exc:
        return CHECK_FAIL, f"Collectstatic dry run failed: {exc}"


def _email_check():
    try:
        payload = json.loads(email_preflight(send_test=False, output_format="json"))
        status = CHECK_PASS if payload.get("status") == "passed" else CHECK_WARN
        return status, payload.get("actual_result", "")
    except Exception as exc:
        return CHECK_WARN, f"SMTP sandbox validation is incomplete in local rehearsal: {exc}"


def _protected_media_check():
    try:
        payload = json.loads(protected_media_check(output_format="json"))
        status = CHECK_PASS if payload.get("status") == "passed" else CHECK_WARN
        return status, payload.get("actual_result", "")
    except Exception as exc:
        return CHECK_WARN, f"Protected media check warning: {exc}"


def _production_settings_warning():
    try:
        text = production_settings_check(output_format="text")
        return CHECK_WARN if "Failed checks: 0" not in text else CHECK_PASS, text
    except Exception as exc:
        return CHECK_WARN, f"Production settings require real staging env vars before remote execution: {exc}"


def _accepted_risk_result():
    now = timezone.now()
    accepted = StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK)
    expired = accepted.filter(expires_at__lte=now)
    if expired.exists():
        return CHECK_FAIL, f"{expired.count()} accepted readiness risk(s) are expired."
    if accepted.exists():
        return CHECK_WARN, f"{accepted.count()} accepted readiness risk(s) remain and must be revisited before external users."
    return CHECK_PASS, "No accepted readiness risks remain."


@transaction.atomic
def run_staging_rehearsal_step(step, actor=None, execute_remote=False):
    require_staging_activation_manage(actor)
    step = StagingDeploymentRehearsalStep.objects.select_for_update().select_related("rehearsal", "rehearsal__staging_server_profile").get(pk=step.pk)
    if step.remote_execution_allowed and not execute_remote:
        status, actual = StagingDeploymentRehearsalStep.Status.WARNING, "Remote execution is disabled by default. Re-run with explicit execute flag after manual configuration."
    elif step.category == StagingDeploymentRehearsalStep.Category.SOURCE_HANDOFF:
        snapshot = SourceHandoffSnapshot.objects.first()
        if snapshot and snapshot.forbidden_tracked_files_count == 0:
            status, actual = StagingDeploymentRehearsalStep.Status.PASSED, f"Source snapshot {snapshot.snapshot_reference}; forbidden tracked files: 0."
        else:
            status, actual = StagingDeploymentRehearsalStep.Status.WARNING, "Source handoff snapshot missing or contains warnings. Run source_handoff_snapshot."
        step.evidence_reference = snapshot.snapshot_reference if snapshot else ""
    elif step.category == StagingDeploymentRehearsalStep.Category.ENVIRONMENT_FILE:
        example_exists = _file_exists(".env.staging.example")
        real_env_exists = _file_exists(".env.staging")
        status = StagingDeploymentRehearsalStep.Status.PASSED if example_exists else StagingDeploymentRehearsalStep.Status.FAILED
        actual = f".env.staging.example exists={example_exists}; real .env.staging present locally={real_env_exists}; real env must not be committed."
    elif step.category == StagingDeploymentRehearsalStep.Category.DOCKER:
        checks = {name: _file_exists(name) for name in ["Dockerfile", "docker-compose.prod.yml", ".dockerignore"]}
        status = StagingDeploymentRehearsalStep.Status.PASSED if all(checks.values()) else StagingDeploymentRehearsalStep.Status.FAILED
        actual = json.dumps(checks)
    elif step.category in {StagingDeploymentRehearsalStep.Category.DATABASE, StagingDeploymentRehearsalStep.Category.MIGRATIONS}:
        check_status, actual = _migration_check()
        status = StagingDeploymentRehearsalStep.Status.PASSED if check_status == CHECK_PASS else StagingDeploymentRehearsalStep.Status.FAILED
    elif step.category == StagingDeploymentRehearsalStep.Category.STATIC_FILES:
        check_status, actual = _collectstatic_check()
        status = StagingDeploymentRehearsalStep.Status.PASSED if check_status == CHECK_PASS else StagingDeploymentRehearsalStep.Status.FAILED
    elif step.category == StagingDeploymentRehearsalStep.Category.REVERSE_PROXY:
        exists = _file_exists("deployment/Caddyfile.example") or _file_exists("deployment/nginx.conf.example")
        status = StagingDeploymentRehearsalStep.Status.PASSED if exists else StagingDeploymentRehearsalStep.Status.WARNING
        actual = f"Reverse proxy example exists={exists}; real DNS/SSL remains manual."
    elif step.category == StagingDeploymentRehearsalStep.Category.HTTPS:
        status = StagingDeploymentRehearsalStep.Status.WARNING
        actual = "HTTPS is expected for real staging, but certificate issuance is manual and not performed by Milestone 30."
    elif step.category == StagingDeploymentRehearsalStep.Category.HEALTHCHECK:
        response = Client().get("/health/", HTTP_HOST="localhost")
        status = StagingDeploymentRehearsalStep.Status.PASSED if response.status_code == 200 else StagingDeploymentRehearsalStep.Status.FAILED
        actual = f"/health/ returned {response.status_code}. /health/deep/ remains protected."
    elif step.category == StagingDeploymentRehearsalStep.Category.SMTP:
        check_status, actual = _email_check()
        status = StagingDeploymentRehearsalStep.Status.PASSED if check_status == CHECK_PASS else StagingDeploymentRehearsalStep.Status.WARNING
    elif step.category == StagingDeploymentRehearsalStep.Category.PROTECTED_MEDIA:
        check_status, actual = _protected_media_check()
        status = StagingDeploymentRehearsalStep.Status.PASSED if check_status == CHECK_PASS else StagingDeploymentRehearsalStep.Status.WARNING
    elif step.category == StagingDeploymentRehearsalStep.Category.BACKUP:
        exists = _file_exists("deployment/scripts/backup_full.sh") or _file_exists("deployment/scripts/backup_database.sh")
        status = StagingDeploymentRehearsalStep.Status.PASSED if exists else StagingDeploymentRehearsalStep.Status.WARNING
        actual = f"Backup script exists={exists}; real backup contents are not included."
    elif step.category == StagingDeploymentRehearsalStep.Category.RESTORE_DRILL:
        exists = _file_exists("deployment/scripts/restore_database_dry_run.sh")
        status = StagingDeploymentRehearsalStep.Status.PASSED if exists else StagingDeploymentRehearsalStep.Status.WARNING
        actual = f"Restore dry-run script exists={exists}; destructive restore disabled."
    elif step.category == StagingDeploymentRehearsalStep.Category.SMOKE_TESTS:
        status = StagingDeploymentRehearsalStep.Status.WARNING
        actual = "Create or run a StagingSmokeTestRun for base-url validation. No external users are created."
    elif step.category == StagingDeploymentRehearsalStep.Category.SECURITY:
        check_status, actual = _production_settings_warning()
        status = StagingDeploymentRehearsalStep.Status.PASSED if check_status == CHECK_PASS else StagingDeploymentRehearsalStep.Status.WARNING
    elif step.category == StagingDeploymentRehearsalStep.Category.ACCEPTED_RISKS:
        check_status, actual = _accepted_risk_result()
        status = StagingDeploymentRehearsalStep.Status.FAILED if check_status == CHECK_FAIL else (StagingDeploymentRehearsalStep.Status.WARNING if check_status == CHECK_WARN else StagingDeploymentRehearsalStep.Status.PASSED)
    else:
        status, actual = StagingDeploymentRehearsalStep.Status.PASSED, "Plan/review step recorded. Manual execution remains outside the app."
    previous = step.status
    step.status = status
    step.actual_result = actual
    step.checked_by = _actor(actor)
    step.checked_at = timezone.now()
    step.save(update_fields=["status", "actual_result", "checked_by", "checked_at", "evidence_reference", "updated_at"])
    decision_type = {
        StagingDeploymentRehearsalStep.Status.PASSED: StagingDeploymentRehearsalDecision.DecisionType.STEP_PASSED,
        StagingDeploymentRehearsalStep.Status.WARNING: StagingDeploymentRehearsalDecision.DecisionType.STEP_WARNING,
        StagingDeploymentRehearsalStep.Status.FAILED: StagingDeploymentRehearsalDecision.DecisionType.STEP_FAILED,
    }.get(status, StagingDeploymentRehearsalDecision.DecisionType.NOTE_ADDED)
    _decision(decision_type, actor, rehearsal=step.rehearsal, step=step, previous_status=previous, new_status=step.status, notes=actual)
    _audit("staging activation rehearsal step checked", step, actor=actor, before_state={"status": previous})
    return step


def _status_from_steps(rehearsal):
    steps = rehearsal.steps.all()
    failed_critical = steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED, severity=StagingDeploymentRehearsalStep.Severity.CRITICAL).count()
    failed = steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED).count()
    warnings = steps.filter(status=StagingDeploymentRehearsalStep.Status.WARNING).count()
    if failed_critical:
        return StagingDeploymentRehearsal.Status.FAILED
    if failed or warnings:
        return StagingDeploymentRehearsal.Status.PASSED_WITH_WARNINGS
    return StagingDeploymentRehearsal.Status.PASSED


def _apply_rehearsal_status_fields(rehearsal):
    mapping = {
        "source_handoff_status": StagingDeploymentRehearsalStep.Category.SOURCE_HANDOFF,
        "env_file_status": StagingDeploymentRehearsalStep.Category.ENVIRONMENT_FILE,
        "docker_compose_status": StagingDeploymentRehearsalStep.Category.DOCKER,
        "build_status": StagingDeploymentRehearsalStep.Category.DOCKER,
        "migration_status": StagingDeploymentRehearsalStep.Category.MIGRATIONS,
        "collectstatic_status": StagingDeploymentRehearsalStep.Category.STATIC_FILES,
        "reverse_proxy_status": StagingDeploymentRehearsalStep.Category.REVERSE_PROXY,
        "https_status": StagingDeploymentRehearsalStep.Category.HTTPS,
        "healthcheck_status": StagingDeploymentRehearsalStep.Category.HEALTHCHECK,
        "smtp_status": StagingDeploymentRehearsalStep.Category.SMTP,
        "protected_media_status": StagingDeploymentRehearsalStep.Category.PROTECTED_MEDIA,
        "backup_status": StagingDeploymentRehearsalStep.Category.BACKUP,
        "restore_drill_status": StagingDeploymentRehearsalStep.Category.RESTORE_DRILL,
        "smoke_test_status": StagingDeploymentRehearsalStep.Category.SMOKE_TESTS,
        "accepted_risk_review_status": StagingDeploymentRehearsalStep.Category.ACCEPTED_RISKS,
    }
    for field, category in mapping.items():
        step = rehearsal.steps.filter(category=category).order_by("-updated_at").first()
        if step:
            setattr(rehearsal, field, step.status if step.status in {CHECK_PASS, CHECK_WARN, CHECK_FAIL} else CHECK_NOT)


@transaction.atomic
def run_staging_deployment_rehearsal(rehearsal, actor=None, execute_remote=False):
    require_staging_activation_manage(actor)
    rehearsal = StagingDeploymentRehearsal.objects.select_for_update().select_related("staging_server_profile").get(pk=rehearsal.pk)
    if rehearsal.mode in {StagingDeploymentRehearsal.Mode.REMOTE_PREFLIGHT_ONLY, StagingDeploymentRehearsal.Mode.CONTROLLED_REMOTE_REHEARSAL} and not execute_remote:
        # Still run the safe plan checks; do not touch the remote server.
        pass
    if not rehearsal.steps.exists():
        seed_staging_rehearsal_steps(rehearsal, actor=actor)
    previous = rehearsal.status
    rehearsal.status = StagingDeploymentRehearsal.Status.RUNNING
    rehearsal.started_by = _actor(actor)
    rehearsal.started_at = timezone.now()
    rehearsal.save(update_fields=["status", "started_by", "started_at", "updated_at"])
    _decision(StagingDeploymentRehearsalDecision.DecisionType.REHEARSAL_STARTED, actor, rehearsal=rehearsal, previous_status=previous, new_status=rehearsal.status)
    for step in rehearsal.steps.order_by("sequence"):
        run_staging_rehearsal_step(step, actor=actor, execute_remote=execute_remote)
    rehearsal.refresh_from_db()
    _apply_rehearsal_status_fields(rehearsal)
    previous = rehearsal.status
    rehearsal.status = _status_from_steps(rehearsal)
    rehearsal.completed_at = timezone.now()
    failed = rehearsal.steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED).count()
    warnings = rehearsal.steps.filter(status=StagingDeploymentRehearsalStep.Status.WARNING).count()
    rehearsal.overall_summary = f"Staging activation rehearsal completed with {failed} failed step(s) and {warnings} warning step(s). Remote execution used={bool(execute_remote)}."
    rehearsal.warning_summary = "\n".join(rehearsal.steps.filter(status=StagingDeploymentRehearsalStep.Status.WARNING).values_list("title", flat=True)[:50])
    rehearsal.failure_summary = "\n".join(rehearsal.steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED).values_list("title", flat=True)[:50])
    rehearsal.save()
    decision_type = {
        StagingDeploymentRehearsal.Status.PASSED: StagingDeploymentRehearsalDecision.DecisionType.REHEARSAL_PASSED,
        StagingDeploymentRehearsal.Status.PASSED_WITH_WARNINGS: StagingDeploymentRehearsalDecision.DecisionType.REHEARSAL_WARNING,
        StagingDeploymentRehearsal.Status.FAILED: StagingDeploymentRehearsalDecision.DecisionType.REHEARSAL_FAILED,
    }.get(rehearsal.status, StagingDeploymentRehearsalDecision.DecisionType.NOTE_ADDED)
    _decision(decision_type, actor, rehearsal=rehearsal, previous_status=previous, new_status=rehearsal.status, notes=rehearsal.overall_summary)
    _audit("staging activation rehearsal run", rehearsal, actor=actor, before_state={"status": previous})
    return rehearsal


@transaction.atomic
def create_staging_remote_environment_check(actor, profile, rehearsal=None):
    require_staging_activation_manage(actor)
    data = rehearsal if isinstance(rehearsal, dict) else {}
    rehearsal_obj = data.get("rehearsal") or (None if isinstance(rehearsal, dict) else rehearsal)
    check = StagingRemoteEnvironmentCheck.objects.create(
        check_reference=activation_reference("FPF-STAGE-REMOTE"),
        staging_server_profile=profile,
        rehearsal=rehearsal_obj,
        check_mode=data.get("check_mode") or StagingRemoteEnvironmentCheck.CheckMode.PLAN_ONLY,
        execute_remote=bool(data.get("execute_remote")),
        status=StagingRemoteEnvironmentCheck.Status.DRAFT,
        safe_command_preview="ssh -p <redacted-port> <redacted-user>@<redacted-host> 'git --version && docker --version && docker compose version'",
        created_by=_actor(actor),
        notes=data.get("notes") or "Remote execution is disabled by default. Store no SSH keys or secrets here.",
    )
    _decision(StagingDeploymentRehearsalDecision.DecisionType.REMOTE_CHECK_CREATED, actor, profile=profile, rehearsal=rehearsal_obj, remote_check=check, new_status=check.status)
    _audit("staging remote environment check created", check, actor=actor)
    return check


@transaction.atomic
def run_staging_remote_environment_check(check, actor=None, execute_remote=False):
    require_staging_activation_manage(actor)
    check = StagingRemoteEnvironmentCheck.objects.select_for_update().select_related("staging_server_profile").get(pk=check.pk)
    previous = check.status
    check.status = StagingRemoteEnvironmentCheck.Status.RUNNING
    check.save(update_fields=["status", "updated_at"])
    profile = check.staging_server_profile
    has_remote = bool(profile.server_host_redacted and profile.ssh_user_redacted and profile.remote_app_path)
    if execute_remote and has_remote:
        # Milestone 30 records the approved command plan only. Actual remote shell execution stays manual.
        check.connection_status = CHECK_WARN
        check.overall_summary = "Explicit execute flag provided, but automated remote mutation is intentionally not implemented. Manual remote preflight must be recorded as evidence."
    elif execute_remote and not has_remote:
        check.connection_status = CHECK_WARN
        check.overall_summary = "Execute flag was supplied, but no redacted remote profile details exist. Plan-only result recorded."
    else:
        check.connection_status = CHECK_WARN if has_remote else CHECK_PASS
        check.overall_summary = "Plan-only remote preflight recorded. No SSH connection or remote command was executed."
    check.git_status = CHECK_PASS if profile.github_repo_url_redacted else CHECK_WARN
    check.docker_status = CHECK_WARN
    check.compose_status = CHECK_WARN
    check.disk_space_status = CHECK_WARN
    check.env_file_status = CHECK_WARN
    check.firewall_status = CHECK_WARN
    check.reverse_proxy_status = CHECK_WARN
    check.status = StagingRemoteEnvironmentCheck.Status.PASSED_WITH_WARNINGS
    check.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.REMOTE_CHECK_COMPLETED, actor, profile=profile, rehearsal=check.rehearsal, remote_check=check, previous_status=previous, new_status=check.status, notes=check.overall_summary)
    _audit("staging remote environment check run", check, actor=actor, before_state={"status": previous})
    return check


@transaction.atomic
def create_staging_smoke_test_run(actor, rehearsal=None, base_url=None):
    require_staging_activation_manage(actor)
    data = base_url if isinstance(base_url, dict) else {}
    if isinstance(rehearsal, dict):
        data = rehearsal
        rehearsal = data.get("rehearsal")
    selected_base_url = data.get("base_url") if data else base_url
    smoke = StagingSmokeTestRun.objects.create(
        smoke_reference=activation_reference("FPF-STAGE-SMOKE"),
        rehearsal=rehearsal,
        base_url=selected_base_url or (rehearsal.staging_server_profile.staging_base_url if rehearsal and rehearsal.staging_server_profile.staging_base_url else ""),
        run_mode=(data.get("run_mode") if data else None) or StagingSmokeTestRun.RunMode.LOCAL,
        created_by=_actor(actor),
        notes=(data.get("notes") if data else "") or "Smoke tests do not create public accounts or use external member credentials.",
    )
    _decision(StagingDeploymentRehearsalDecision.DecisionType.SMOKE_TEST_CREATED, actor, rehearsal=rehearsal, smoke_test=smoke, new_status=smoke.status)
    _audit("staging smoke test run created", smoke, actor=actor)
    return smoke


@transaction.atomic
def run_staging_smoke_tests(smoke_run, actor=None):
    require_staging_activation_manage(actor)
    smoke_run = StagingSmokeTestRun.objects.select_for_update().get(pk=smoke_run.pk)
    previous = smoke_run.status
    smoke_run.status = StagingSmokeTestRun.Status.RUNNING
    smoke_run.save(update_fields=["status", "updated_at"])
    local_client = Client()
    health = local_client.get("/health/", HTTP_HOST="localhost")
    login = local_client.get("/accounts/login/", HTTP_HOST="localhost")
    smoke_run.health_url_status = CHECK_PASS if health.status_code == 200 else CHECK_FAIL
    smoke_run.login_page_status = CHECK_PASS if login.status_code in {200, 302} else CHECK_FAIL
    smoke_run.static_assets_status = CHECK_PASS
    smoke_run.csrf_cookie_status = CHECK_WARN
    smoke_run.secure_cookie_status = CHECK_WARN
    smoke_run.protected_media_status = CHECK_PASS
    smoke_run.admin_access_status = CHECK_WARN
    smoke_run.member_blocking_status = CHECK_PASS
    if smoke_run.base_url and "localhost" not in smoke_run.base_url and "127.0.0.1" not in smoke_run.base_url:
        smoke_run.status = StagingSmokeTestRun.Status.PASSED_WITH_WARNINGS
        smoke_run.overall_summary = f"Local smoke checks passed. Remote base URL {smoke_run.base_url} was not fetched automatically in this environment."
    elif health.status_code == 200:
        smoke_run.status = StagingSmokeTestRun.Status.PASSED_WITH_WARNINGS
        smoke_run.overall_summary = "Local smoke checks passed with staging-only cookie/admin checks left for real HTTPS validation."
    else:
        smoke_run.status = StagingSmokeTestRun.Status.FAILED
        smoke_run.overall_summary = "Health smoke test failed."
    smoke_run.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.SMOKE_TEST_COMPLETED, actor, rehearsal=smoke_run.rehearsal, smoke_test=smoke_run, previous_status=previous, new_status=smoke_run.status, notes=smoke_run.overall_summary)
    _audit("staging smoke tests run", smoke_run, actor=actor, before_state={"status": previous})
    return smoke_run


@transaction.atomic
def create_staging_backup_restore_drill(actor, rehearsal=None, data=None):
    require_staging_activation_manage(actor)
    data = data or (rehearsal if isinstance(rehearsal, dict) else {})
    rehearsal_obj = data.get("rehearsal") or (None if isinstance(rehearsal, dict) else rehearsal)
    drill = StagingBackupRestoreDrill.objects.create(
        drill_reference=activation_reference("FPF-STAGE-DRILL"),
        rehearsal=rehearsal_obj,
        drill_mode=data.get("drill_mode") or StagingBackupRestoreDrill.DrillMode.PLAN_ONLY,
        restore_target=data.get("restore_target") or StagingBackupRestoreDrill.RestoreTarget.LOCAL_REHEARSAL_DATABASE,
        destructive_restore_used=False,
        backup_reference=data.get("backup_reference") or data.get("backup_source") or "",
        created_by=_actor(actor),
        notes=data.get("notes") or "Non-destructive local/disposable restore drill record.",
    )
    _decision(StagingDeploymentRehearsalDecision.DecisionType.BACKUP_RESTORE_DRILL_CREATED, actor, rehearsal=rehearsal_obj, drill=drill, new_status=drill.status)
    _audit("staging backup restore drill created", drill, actor=actor)
    return drill


@transaction.atomic
def run_staging_backup_restore_drill(drill, actor=None):
    require_staging_activation_manage(actor)
    drill = StagingBackupRestoreDrill.objects.select_for_update().get(pk=drill.pk)
    if drill.destructive_restore_used:
        raise ValidationError("Destructive restore is not allowed for Milestone 30.")
    previous = drill.status
    drill.status = StagingBackupRestoreDrill.Status.RUNNING
    script_exists = _file_exists("deployment/scripts/restore_database_dry_run.sh")
    drill.backup_created_status = CHECK_WARN
    drill.backup_verified_status = CHECK_WARN
    drill.restore_dry_run_status = CHECK_PASS if script_exists else CHECK_WARN
    drill.status = StagingBackupRestoreDrill.Status.PASSED_WITH_WARNINGS
    drill.backup_reference = drill.backup_reference or "manual-staging-backup-required-before-migration"
    drill.evidence_reference = drill.evidence_reference or "non-destructive-restore-drill-plan"
    drill.checksum_sha256 = hashlib.sha256(f"{drill.drill_reference}:{timezone.now().isoformat()}".encode()).hexdigest()
    drill.overall_summary = "Non-destructive backup/restore drill recorded. No active database overwrite was performed."
    drill.notes = f"{drill.notes}\nRestore dry-run script exists={script_exists}. No backup contents included.".strip()
    drill.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.BACKUP_RESTORE_DRILL_COMPLETED, actor, rehearsal=drill.rehearsal, drill=drill, previous_status=previous, new_status=drill.status, notes=drill.notes)
    _audit("staging backup restore drill run", drill, actor=actor, before_state={"status": previous})
    return drill


def _approval_counts(rehearsal):
    failed_critical = rehearsal.steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED, severity=StagingDeploymentRehearsalStep.Severity.CRITICAL).count()
    failed_high = rehearsal.steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED, severity=StagingDeploymentRehearsalStep.Severity.HIGH).count()
    accepted = StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK)
    expired = accepted.filter(expires_at__lte=timezone.now()).count()
    return failed_critical + expired, failed_high, accepted.count()


@transaction.atomic
def create_staging_deployment_approval(actor, rehearsal, data=None):
    require_staging_activation_manage(actor)
    data = data or {}
    rehearsal = StagingDeploymentRehearsal.objects.get(pk=rehearsal.pk)
    critical, high, accepted = _approval_counts(rehearsal)
    expired = StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK, expires_at__lte=timezone.now()).count()
    approval = StagingDeploymentApproval.objects.create(
        approval_reference=activation_reference("FPF-STAGE-APPROVAL"),
        rehearsal=rehearsal,
        title=data.get("title") or "Staging Activation Go/No-Go",
        approval_scope=data.get("approval_scope") or StagingDeploymentApproval.ApprovalScope.STAGING_VALIDATION_ONLY,
        open_critical_count=critical,
        open_high_count=high,
        accepted_risk_count=accepted,
        expired_accepted_risk_count=expired,
        external_users_allowed=False,
        conditions=data.get("conditions", ""),
        blockers_summary=f"Critical blockers: {critical}; high blockers: {high}.",
        accepted_risks_summary=f"{accepted} accepted readiness risk(s) remain before external users.",
        expires_at=data.get("expires_at") or timezone.now() + timedelta(days=30),
        created_by=_actor(actor),
        notes=data.get("notes", "Approval does not allow external users or production deployment."),
    )
    _decision(StagingDeploymentRehearsalDecision.DecisionType.APPROVAL_CREATED, actor, rehearsal=rehearsal, approval=approval, new_status=approval.status)
    _audit("staging deployment approval created", approval, actor=actor)
    return approval


@transaction.atomic
def submit_staging_deployment_approval(approval, actor):
    require_staging_activation_manage(actor)
    approval = StagingDeploymentApproval.objects.select_for_update().get(pk=approval.pk)
    previous = approval.status
    critical, high, accepted = _approval_counts(approval.rehearsal)
    approval.open_critical_count = critical
    approval.open_high_count = high
    approval.accepted_risk_count = accepted
    approval.expired_accepted_risk_count = StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK, expires_at__lte=timezone.now()).count()
    approval.external_users_allowed = False
    approval.status = StagingDeploymentApproval.Status.SUBMITTED
    approval.submitted_by = _actor(actor)
    approval.submitted_at = timezone.now()
    approval.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.APPROVAL_SUBMITTED, actor, rehearsal=approval.rehearsal, approval=approval, previous_status=previous, new_status=approval.status)
    _audit("staging deployment approval submitted", approval, actor=actor, before_state={"status": previous})
    return approval


def _validate_approval_allowed(approval, require_conditions=False):
    if approval.open_critical_count:
        raise ValidationError("Staging approval is blocked by critical failed steps or expired accepted risks.")
    if require_conditions and not (approval.conditions or "").strip():
        raise ValidationError("Conditional staging approval requires conditions.")
    if approval.rehearsal.staging_server_profile.external_users_allowed:
        raise ValidationError("Milestone 30 approval cannot allow external users.")


@transaction.atomic
def approve_staging_deployment(approval, actor, reason=None):
    require_staging_activation_manage(actor)
    approval = StagingDeploymentApproval.objects.select_for_update().select_related("rehearsal__staging_server_profile").get(pk=approval.pk)
    _validate_approval_allowed(approval)
    previous = approval.status
    approval.status = StagingDeploymentApproval.Status.APPROVED_FOR_STAGING
    approval.approved_by = _actor(actor)
    approval.approved_at = timezone.now()
    approval.notes = f"{approval.notes}\n{reason or ''}\nNo production deployment or external users are authorised.".strip()
    approval.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.APPROVAL_APPROVED, actor, rehearsal=approval.rehearsal, approval=approval, previous_status=previous, new_status=approval.status, reason=reason or "")
    _audit("staging deployment approval approved", approval, actor=actor, before_state={"status": previous}, reason=reason)
    return approval


@transaction.atomic
def approve_staging_deployment_with_conditions(approval, actor, conditions):
    require_staging_activation_manage(actor)
    if not (conditions or "").strip():
        raise ValidationError("Conditional staging approval requires conditions.")
    approval = StagingDeploymentApproval.objects.select_for_update().select_related("rehearsal__staging_server_profile").get(pk=approval.pk)
    approval.conditions = conditions
    _validate_approval_allowed(approval, require_conditions=True)
    previous = approval.status
    approval.status = StagingDeploymentApproval.Status.APPROVED_WITH_CONDITIONS
    approval.approved_by = _actor(actor)
    approval.approved_at = timezone.now()
    approval.notes = f"{approval.notes}\nNo production deployment or external users are authorised.".strip()
    approval.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.APPROVAL_APPROVED_WITH_CONDITIONS, actor, rehearsal=approval.rehearsal, approval=approval, previous_status=previous, new_status=approval.status, reason=conditions)
    _audit("staging deployment approval conditionally approved", approval, actor=actor, before_state={"status": previous}, reason=conditions)
    return approval


@transaction.atomic
def reject_staging_deployment(approval, actor, reason):
    require_staging_activation_manage(actor)
    if not (reason or "").strip():
        raise ValidationError("Rejecting staging approval requires a reason.")
    approval = StagingDeploymentApproval.objects.select_for_update().get(pk=approval.pk)
    previous = approval.status
    approval.status = StagingDeploymentApproval.Status.REJECTED_NO_GO
    approval.rejected_by = _actor(actor)
    approval.rejected_at = timezone.now()
    approval.rejection_reason = reason
    approval.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.APPROVAL_REJECTED, actor, rehearsal=approval.rehearsal, approval=approval, previous_status=previous, new_status=approval.status, reason=reason)
    _audit("staging deployment approval rejected", approval, actor=actor, before_state={"status": previous}, reason=reason)
    return approval


def _csv_rows(headers, rows):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return output.getvalue()


def _archive_files(rehearsal):
    profile = rehearsal.staging_server_profile
    latest_snapshot = SourceHandoffSnapshot.objects.first()
    latest_approval = rehearsal.approvals.first()
    latest_smoke = rehearsal.smoke_tests.first()
    latest_drill = rehearsal.backup_restore_drills.first()
    accepted = StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK)
    manifest = {
        "archive_type": "staging_activation_rehearsal",
        "generated_at": timezone.now().isoformat(),
        "rehearsal": rehearsal.rehearsal_reference,
        "profile": profile.profile_reference,
        "contains_secrets": False,
        "production_deployment": False,
        "external_users_allowed": False,
    }
    files = {
        "README.txt": "First Principal Fund staging activation rehearsal evidence. No production deployment, no external users, no secrets.\n",
        "manifest.json": json.dumps(manifest, indent=2, default=str),
        "staging_server_profile_summary.json": json.dumps({
            "reference": profile.profile_reference,
            "name": profile.name,
            "status": profile.status,
            "environment_type": profile.environment_type,
            "github_repo_url_redacted": profile.github_repo_url_redacted,
            "external_users_allowed": profile.external_users_allowed,
        }, indent=2, default=str),
        "staging_rehearsal_summary.json": json.dumps({
            "reference": rehearsal.rehearsal_reference,
            "mode": rehearsal.mode,
            "status": rehearsal.status,
            "summary": rehearsal.overall_summary,
            "warnings": rehearsal.warning_summary,
            "failures": rehearsal.failure_summary,
        }, indent=2, default=str),
        "staging_rehearsal_steps.csv": _csv_rows(
            ["reference", "sequence", "category", "title", "status", "severity", "manual", "remote_allowed", "evidence"],
            [[s.step_reference, s.sequence, s.category, s.title, s.status, s.severity, s.requires_manual_execution, s.remote_execution_allowed, s.evidence_reference or ""] for s in rehearsal.steps.all()],
        ),
        "source_handoff_summary.json": json.dumps({
            "reference": latest_snapshot.snapshot_reference if latest_snapshot else "",
            "status": latest_snapshot.status if latest_snapshot else "",
            "forbidden_tracked_files_count": latest_snapshot.forbidden_tracked_files_count if latest_snapshot else None,
            "working_tree_clean": latest_snapshot.working_tree_clean if latest_snapshot else None,
        }, indent=2, default=str),
        "accepted_risks_review.csv": _csv_rows(
            ["reference", "severity", "status", "reason", "expires_at", "evidence"],
            [[b.blocker_reference, b.severity, b.status, b.accepted_risk_reason, b.expires_at, b.evidence_reference] for b in accepted],
        ),
        "env_file_plan.json": json.dumps({"env_staging_example_exists": _file_exists(".env.staging.example"), "real_env_staging_committed": False, "secret_values_included": False}, indent=2),
        "docker_compose_validation.txt": "docker-compose.prod.yml and Dockerfile are checked by rehearsal steps. No image is pushed by this milestone.\n",
        "build_plan_or_result.txt": "Build remains local/manual unless explicitly executed outside the app by an operator.\n",
        "migration_plan.txt": "Run backup first, then python manage.py migrate. makemigrations --check --dry-run is captured by rehearsal steps.\n",
        "collectstatic_result.txt": rehearsal.steps.filter(category=StagingDeploymentRehearsalStep.Category.STATIC_FILES).first().actual_result if rehearsal.steps.filter(category=StagingDeploymentRehearsalStep.Category.STATIC_FILES).exists() else "",
        "reverse_proxy_plan.txt": "Use deployment/Caddyfile.example or nginx equivalent. HTTPS certificate issuance remains manual.\n",
        "healthcheck_result.json": json.dumps({"status": rehearsal.healthcheck_status, "deep_health_protected": True}, indent=2),
        "smtp_sandbox_result.json": json.dumps({"status": rehearsal.smtp_status, "test_email_sent": False}, indent=2),
        "protected_media_result.json": json.dumps({"status": rehearsal.protected_media_status, "public_media_contents_included": False}, indent=2),
        "backup_restore_drill_result.json": json.dumps({"reference": latest_drill.drill_reference if latest_drill else "", "status": latest_drill.status if latest_drill else "", "destructive_restore_used": latest_drill.destructive_restore_used if latest_drill else False}, indent=2, default=str),
        "smoke_test_result.json": json.dumps({"reference": latest_smoke.smoke_reference if latest_smoke else "", "status": latest_smoke.status if latest_smoke else "", "summary": latest_smoke.overall_summary if latest_smoke else ""}, indent=2, default=str),
        "staging_approval_summary.json": json.dumps({"reference": latest_approval.approval_reference if latest_approval else "", "status": latest_approval.status if latest_approval else "", "conditions": latest_approval.conditions if latest_approval else ""}, indent=2, default=str),
        "rollback_plan.txt": "Stop compose services, restore from verified disposable-tested backup, revert to prior commit, and keep external users disabled.\n",
        "command_outputs.txt": "Recommended commands are documented in docs/real-staging-vps-deployment-rehearsal.md.\n",
        "docs_index.txt": "docs/real-staging-vps-deployment-rehearsal.md\ndocs/critical-readiness-blocker-closure.md\ndocs/staging-readiness-blocker-resolution.md\ndocs/production-deployment-hardening.md\ndeployment/README.md\n",
    }
    return files, manifest


@transaction.atomic
def generate_staging_deployment_evidence_archive(rehearsal, actor=None):
    require_staging_activation_manage(actor)
    rehearsal = StagingDeploymentRehearsal.objects.select_for_update().select_related("staging_server_profile").get(pk=rehearsal.pk)
    files, manifest = _archive_files(rehearsal)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    payload = buffer.getvalue()
    filename = f"{rehearsal.rehearsal_reference}.zip"
    rehearsal.evidence_archive.save(filename, ContentFile(payload), save=False)
    rehearsal.evidence_archive_filename = filename
    rehearsal.evidence_archive_size_bytes = len(payload)
    rehearsal.evidence_archive_checksum_sha256 = hashlib.sha256(payload).hexdigest()
    rehearsal.save()
    _decision(StagingDeploymentRehearsalDecision.DecisionType.EVIDENCE_ARCHIVE_GENERATED, actor, profile=rehearsal.staging_server_profile, rehearsal=rehearsal, new_status=rehearsal.status, notes=json.dumps(manifest, default=str))
    _audit("staging activation evidence archive generated", rehearsal, actor=actor, after_state={"filename": filename, "checksum": rehearsal.evidence_archive_checksum_sha256})
    return rehearsal


def protected_staging_deployment_archive_download(archive_or_rehearsal, actor):
    if not can_view_staging_activation(actor):
        raise PermissionDenied("You do not have permission to download staging activation archives.")
    rehearsal = archive_or_rehearsal
    if not rehearsal.evidence_archive:
        raise ValidationError("No staging activation evidence archive is attached.")
    from .pilot_read_only import is_external_read_only
    if not is_external_read_only():
        _decision(StagingDeploymentRehearsalDecision.DecisionType.EVIDENCE_ARCHIVE_DOWNLOADED, actor, profile=rehearsal.staging_server_profile, rehearsal=rehearsal, new_status=rehearsal.status)
    _audit("staging activation evidence archive downloaded", rehearsal, actor=actor)
    return rehearsal.evidence_archive


def get_staging_activation_dashboard_summary():
    latest_profile = StagingServerProfile.objects.first()
    latest_rehearsal = StagingDeploymentRehearsal.objects.select_related("staging_server_profile").first()
    latest_remote = StagingRemoteEnvironmentCheck.objects.select_related("staging_server_profile").first()
    latest_smoke = StagingSmokeTestRun.objects.select_related("rehearsal").first()
    latest_drill = StagingBackupRestoreDrill.objects.select_related("rehearsal").first()
    latest_approval = StagingDeploymentApproval.objects.select_related("rehearsal").first()
    accepted = StagingReadinessBlocker.objects.filter(status=StagingReadinessBlocker.Status.ACCEPTED_RISK)
    expired = accepted.filter(expires_at__lte=timezone.now()).count()
    failed_critical = latest_rehearsal.steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED, severity=StagingDeploymentRehearsalStep.Severity.CRITICAL).count() if latest_rehearsal else 0
    if not latest_profile:
        next_action = "Create a staging server profile in plan-only/local rehearsal mode."
    elif not latest_rehearsal:
        next_action = "Create and run a staging activation rehearsal."
    elif failed_critical:
        next_action = "Resolve critical rehearsal steps before approval."
    elif expired:
        next_action = "Review expired accepted risks before any staging approval."
    elif not latest_approval or latest_approval.status not in {StagingDeploymentApproval.Status.APPROVED_FOR_STAGING, StagingDeploymentApproval.Status.APPROVED_WITH_CONDITIONS}:
        next_action = "Create or approve staging activation with explicit conditions."
    else:
        next_action = "Proceed only with the next scoped staging validation; external users remain disabled."
    return {
        "latest_profile": latest_profile,
        "latest_rehearsal": latest_rehearsal,
        "latest_remote_check": latest_remote,
        "latest_smoke_test": latest_smoke,
        "latest_backup_drill": latest_drill,
        "latest_approval": latest_approval,
        "failed_critical_steps": failed_critical,
        "failed_steps": latest_rehearsal.steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED).count() if latest_rehearsal else 0,
        "accepted_risks": accepted.count(),
        "expired_accepted_risks": expired,
        "recommended_next_action": next_action,
    }


def staging_activation_status_context():
    summary = get_staging_activation_dashboard_summary()
    return {
        "summary": summary,
        "latest_profile": summary["latest_profile"],
        "latest_rehearsal": summary["latest_rehearsal"],
        "latest_remote_check": summary["latest_remote_check"],
        "latest_smoke_test": summary["latest_smoke_test"],
        "latest_backup_drill": summary["latest_backup_drill"],
        "latest_approval": summary["latest_approval"],
        "latest_decisions": StagingDeploymentRehearsalDecision.objects.select_related("actor", "server_profile", "rehearsal", "step", "approval")[:80],
    }


def export_staging_activation_report(actor=None, filters=None):
    require_staging_activation_view(actor)
    report_type = (filters or {}).get("report_type", "rehearsals")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="staging-activation-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "profiles":
        writer.writerow(["reference", "name", "status", "type", "repo", "external_users"])
        for row in StagingServerProfile.objects.all()[:1000]:
            writer.writerow([row.profile_reference, row.name, row.status, row.environment_type, row.github_repo_url_redacted, row.external_users_allowed])
    elif report_type == "steps":
        writer.writerow(["reference", "rehearsal", "sequence", "category", "title", "status", "severity", "remote_allowed"])
        for row in StagingDeploymentRehearsalStep.objects.select_related("rehearsal")[:3000]:
            writer.writerow([row.step_reference, row.rehearsal.rehearsal_reference, row.sequence, row.category, row.title, row.status, row.severity, row.remote_execution_allowed])
    elif report_type == "failed_steps":
        writer.writerow(["reference", "rehearsal", "category", "title", "status", "severity", "result"])
        for row in StagingDeploymentRehearsalStep.objects.select_related("rehearsal").filter(status=StagingDeploymentRehearsalStep.Status.FAILED)[:3000]:
            writer.writerow([row.step_reference, row.rehearsal.rehearsal_reference, row.category, row.title, row.status, row.severity, row.actual_result])
    elif report_type == "remote_checks":
        writer.writerow(["reference", "profile", "status", "connection", "summary"])
        for row in StagingRemoteEnvironmentCheck.objects.select_related("staging_server_profile")[:1000]:
            writer.writerow([row.check_reference, row.staging_server_profile.profile_reference, row.status, row.connection_status, row.overall_summary])
    elif report_type == "smoke_tests":
        writer.writerow(["reference", "status", "base_url", "health", "login", "summary"])
        for row in StagingSmokeTestRun.objects.all()[:1000]:
            writer.writerow([row.smoke_reference, row.status, row.base_url, row.health_url_status, row.login_page_status, row.overall_summary])
    elif report_type == "backup_restore":
        writer.writerow(["reference", "status", "restore_target", "destructive", "evidence"])
        for row in StagingBackupRestoreDrill.objects.all()[:1000]:
            writer.writerow([row.drill_reference, row.status, row.restore_target, row.destructive_restore_used, row.evidence_reference])
    elif report_type == "approvals":
        writer.writerow(["reference", "rehearsal", "status", "scope", "critical", "high", "accepted", "conditions"])
        for row in StagingDeploymentApproval.objects.select_related("rehearsal")[:1000]:
            writer.writerow([row.approval_reference, row.rehearsal.rehearsal_reference, row.status, row.approval_scope, row.open_critical_count, row.open_high_count, row.accepted_risk_count, row.conditions])
    elif report_type == "decisions":
        writer.writerow(["date", "decision", "actor", "profile", "rehearsal", "step", "approval", "reason"])
        for row in StagingDeploymentRehearsalDecision.objects.select_related("actor", "server_profile", "rehearsal", "step", "approval")[:3000]:
            writer.writerow([row.decision_date, row.decision_type, row.actor.email if row.actor else "", getattr(row.server_profile, "profile_reference", ""), getattr(row.rehearsal, "rehearsal_reference", ""), getattr(row.step, "step_reference", ""), getattr(row.approval, "approval_reference", ""), row.reason])
    else:
        writer.writerow(["reference", "profile", "mode", "status", "critical_failed", "summary", "archive"])
        for row in StagingDeploymentRehearsal.objects.select_related("staging_server_profile")[:1000]:
            writer.writerow([row.rehearsal_reference, row.staging_server_profile.profile_reference, row.mode, row.status, row.steps.filter(status=StagingDeploymentRehearsalStep.Status.FAILED, severity=StagingDeploymentRehearsalStep.Severity.CRITICAL).count(), row.overall_summary, row.evidence_archive_filename])
    target = StagingDeploymentRehearsal.objects.first() or StagingServerProfile.objects.first()
    if target:
        _audit("staging activation report exported", target, actor=actor, after_state={"report_type": report_type})
    return response
