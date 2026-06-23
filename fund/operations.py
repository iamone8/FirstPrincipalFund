import csv
import json
import os
import shutil
import subprocess
import zipfile
from datetime import timedelta
from io import StringIO
from pathlib import Path
from uuid import uuid4

from django.apps import apps
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.db import connection
from django.utils import timezone

from accounts.models import MemberProfile
from .models import AuditLog, BackupRecord, DataExportRecord, RestoreTestRecord


FINANCE_EXPORT_TYPES = {
    DataExportRecord.ExportType.LEDGER,
    DataExportRecord.ExportType.CONTRIBUTIONS,
    DataExportRecord.ExportType.BANK_RECONCILIATION,
    DataExportRecord.ExportType.MONTHLY_CLOSE,
    DataExportRecord.ExportType.STATEMENTS,
    DataExportRecord.ExportType.WITHDRAWALS,
}

AUDITOR_EXPORT_TYPES = FINANCE_EXPORT_TYPES | {
    DataExportRecord.ExportType.AUDIT_LOGS,
    DataExportRecord.ExportType.SECURITY_LOGS,
    DataExportRecord.ExportType.GOVERNANCE,
}

EXPORT_MODEL_GROUPS = {
    DataExportRecord.ExportType.MEMBERS: [
        "accounts.User",
        "accounts.Role",
        "accounts.MemberProfile",
        "fund.MemberAccount",
    ],
    DataExportRecord.ExportType.LEDGER: [
        "fund.LedgerTransaction",
        "fund.UnitTransaction",
        "fund.MemberAccount",
    ],
    DataExportRecord.ExportType.CONTRIBUTIONS: [
        "fund.ContributionSchedule",
        "fund.LedgerTransaction",
        "fund.UnitTransaction",
    ],
    DataExportRecord.ExportType.BANK_RECONCILIATION: [
        "fund.BankAccount",
        "fund.BankStatementImport",
        "fund.BankStatementLine",
        "fund.Reconciliation",
    ],
    DataExportRecord.ExportType.MONTHLY_CLOSE: [
        "fund.MonthlyValuation",
        "fund.MonthCloseChecklist",
        "fund.MemberMonthlySnapshot",
    ],
    DataExportRecord.ExportType.STATEMENTS: [
        "fund.MemberMonthlyStatement",
    ],
    DataExportRecord.ExportType.WITHDRAWALS: [
        "fund.WithdrawalPolicySetting",
        "fund.WithdrawalRequest",
        "fund.WithdrawalDecision",
    ],
    DataExportRecord.ExportType.GOVERNANCE: [
        "fund.GovernanceDocument",
        "fund.DocumentAcknowledgement",
        "fund.GovernanceDecision",
        "fund.MeetingRecord",
        "fund.ScenarioTest",
    ],
    DataExportRecord.ExportType.ONBOARDING: [
        "fund.MemberInvitation",
        "fund.MembershipApplication",
        "fund.ApplicationDecision",
        "fund.OnboardingChecklist",
        "fund.MembershipPolicySetting",
    ],
    DataExportRecord.ExportType.AUDIT_LOGS: [
        "fund.AuditLog",
    ],
    DataExportRecord.ExportType.SECURITY_LOGS: [
        "accounts.UserTwoFactor",
        "accounts.LoginAttempt",
        "accounts.AccountLockout",
        "accounts.SecurityPolicySetting",
    ],
}

EXPORT_MODEL_GROUPS[DataExportRecord.ExportType.FULL_FUND_DATA] = sorted(
    {model_label for group in EXPORT_MODEL_GROUPS.values() for model_label in group}
    | {
        "fund.Phase1ReadinessCheck",
        "fund.PilotRunbookStep",
        "fund.PilotIssue",
        "fund.ResetRunRecord",
    }
)


def user_role_name(user):
    if not getattr(user, "is_authenticated", False):
        return None
    try:
        return user.profile.role.name
    except Exception:
        return None


def is_operations_founder_admin(user):
    return bool(getattr(user, "is_authenticated", False) and (user.is_superuser or user_role_name(user) == "Founder Admin"))


def is_operations_treasurer(user):
    return user_role_name(user) == "Treasurer"


def is_operations_auditor(user):
    return user_role_name(user) == "Auditor"


def is_operations_secretary(user):
    return user_role_name(user) == "Secretary"


def can_view_operations(user):
    return bool(
        is_operations_founder_admin(user)
        or is_operations_treasurer(user)
        or is_operations_auditor(user)
        or is_operations_secretary(user)
    )


def can_manage_backups(user):
    return is_operations_founder_admin(user)


def can_download_backup(user):
    return is_operations_founder_admin(user)


def can_create_export(user, export_type):
    if is_operations_founder_admin(user):
        return True
    if is_operations_treasurer(user) and export_type in FINANCE_EXPORT_TYPES:
        return True
    return False


def can_download_export(user, export_record):
    export_type = export_record.export_type
    if is_operations_founder_admin(user):
        return True
    if is_operations_treasurer(user) and export_type in FINANCE_EXPORT_TYPES:
        return True
    if is_operations_auditor(user) and export_type in AUDITOR_EXPORT_TYPES:
        return True
    return False


def ensure_operations_directories():
    backup_root = Path(settings.BACKUP_ROOT)
    export_root = Path(settings.EXPORT_ROOT)
    backup_root.mkdir(parents=True, exist_ok=True)
    export_root.mkdir(parents=True, exist_ok=True)
    return backup_root, export_root


def make_reference(prefix):
    return f"{prefix}-{timezone.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8].upper()}"


def calculate_file_checksum(path):
    digest = __import__("hashlib").sha256()
    with Path(path).open("rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_operations_audit(action, instance, actor=None, reason=None, request=None, before_state=None, after_state=None):
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        model_name=instance.__class__.__name__,
        object_id=str(instance.pk),
        before_state=before_state,
        after_state=after_state or {"object": str(instance), "status": getattr(instance, "status", "")},
        ip_address=request.META.get("REMOTE_ADDR") if request is not None else None,
        user_agent=request.META.get("HTTP_USER_AGENT", "") if request is not None else "",
        reason=reason,
    )


def backup_path(record):
    return Path(record.storage_location) / record.filename


def _create_backup_record(backup_type, actor=None, notes=None, filename_suffix="json"):
    backup_root, _ = ensure_operations_directories()
    reference = make_reference("BACKUP")
    filename = f"{reference}-{backup_type}.{filename_suffix}"
    return BackupRecord.objects.create(
        backup_reference=reference,
        backup_type=backup_type,
        status=BackupRecord.Status.REQUESTED,
        storage_location=str(backup_root),
        filename=filename,
        encrypted=settings.BACKUP_ENCRYPTION_ENABLED,
        encryption_method=settings.BACKUP_ENCRYPTION_METHOD or None,
        created_by=actor if getattr(actor, "is_authenticated", False) else None,
        notes=notes or "",
    )


def _complete_backup_record(record, path, actor=None, action_prefix="backup"):
    record.file_size_bytes = Path(path).stat().st_size
    record.checksum_sha256 = calculate_file_checksum(path)
    record.status = BackupRecord.Status.COMPLETED
    record.completed_at = timezone.now()
    record.error_message = None
    record.save(update_fields=["file_size_bytes", "checksum_sha256", "status", "completed_at", "error_message"])
    write_operations_audit(f"{action_prefix} completed", record, actor=actor, reason=record.notes)
    return record


def _fail_backup_record(record, exc, actor=None, action_prefix="backup"):
    record.status = BackupRecord.Status.FAILED
    record.error_message = str(exc)
    record.completed_at = timezone.now()
    record.save(update_fields=["status", "error_message", "completed_at"])
    write_operations_audit(f"{action_prefix} failed", record, actor=actor, reason=str(exc))
    return record


def _try_pg_dump(path):
    if connection.vendor != "postgresql" or not shutil.which("pg_dump"):
        return False
    db = connection.settings_dict
    env = os.environ.copy()
    if db.get("PASSWORD"):
        env["PGPASSWORD"] = db["PASSWORD"]
    command = [
        "pg_dump",
        "--format=custom",
        "--file",
        str(path),
        "--host",
        db.get("HOST") or "localhost",
        "--port",
        str(db.get("PORT") or 5432),
        "--username",
        db.get("USER") or "",
        db.get("NAME") or "",
    ]
    subprocess.run(command, check=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return True


def create_database_backup(actor=None, notes=None):
    suffix = "dump" if connection.vendor == "postgresql" and shutil.which("pg_dump") else "json"
    record = _create_backup_record(BackupRecord.BackupType.DATABASE, actor=actor, notes=notes, filename_suffix=suffix)
    write_operations_audit("database backup requested", record, actor=actor, reason=notes)
    record.status = BackupRecord.Status.RUNNING
    record.save(update_fields=["status"])
    path = backup_path(record)
    try:
        if not _try_pg_dump(path):
            call_command("dumpdata", indent=2, output=str(path))
        return _complete_backup_record(record, path, actor=actor, action_prefix="database backup")
    except Exception as exc:
        return _fail_backup_record(record, exc, actor=actor, action_prefix="database backup")


def create_media_backup(actor=None, notes=None):
    record = _create_backup_record(BackupRecord.BackupType.MEDIA, actor=actor, notes=notes, filename_suffix="zip")
    write_operations_audit("media backup requested", record, actor=actor, reason=notes)
    record.status = BackupRecord.Status.RUNNING
    record.save(update_fields=["status"])
    path = backup_path(record)
    media_root = Path(settings.MEDIA_ROOT)
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            if media_root.exists():
                for file_path in media_root.rglob("*"):
                    if file_path.is_file():
                        archive.write(file_path, file_path.relative_to(media_root))
            archive.writestr("manifest.json", json.dumps({"media_root": str(media_root), "created_at": timezone.now().isoformat()}, indent=2))
        return _complete_backup_record(record, path, actor=actor, action_prefix="media backup")
    except Exception as exc:
        return _fail_backup_record(record, exc, actor=actor, action_prefix="media backup")


def create_full_backup(actor=None, notes=None):
    record = _create_backup_record(BackupRecord.BackupType.FULL, actor=actor, notes=notes, filename_suffix="zip")
    write_operations_audit("full backup requested", record, actor=actor, reason=notes)
    record.status = BackupRecord.Status.RUNNING
    record.save(update_fields=["status"])
    path = backup_path(record)
    try:
        included = []
        if settings.BACKUP_INCLUDE_DATABASE:
            db_backup = create_database_backup(actor=actor, notes=f"Included in {record.backup_reference}")
            if db_backup.status == BackupRecord.Status.COMPLETED:
                included.append(db_backup)
        if settings.BACKUP_INCLUDE_MEDIA:
            media_backup = create_media_backup(actor=actor, notes=f"Included in {record.backup_reference}")
            if media_backup.status == BackupRecord.Status.COMPLETED:
                included.append(media_backup)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            manifest = {
                "backup_reference": record.backup_reference,
                "created_at": timezone.now().isoformat(),
                "included_backups": [
                    {
                        "backup_reference": item.backup_reference,
                        "backup_type": item.backup_type,
                        "filename": item.filename,
                        "checksum_sha256": item.checksum_sha256,
                    }
                    for item in included
                ],
            }
            archive.writestr("manifest.json", json.dumps(manifest, indent=2))
            for item in included:
                item_path = backup_path(item)
                if item_path.exists():
                    archive.write(item_path, item.filename)
        return _complete_backup_record(record, path, actor=actor, action_prefix="full backup")
    except Exception as exc:
        return _fail_backup_record(record, exc, actor=actor, action_prefix="full backup")


def verify_backup(backup_record, actor=None):
    path = backup_path(backup_record)
    if not path.exists():
        backup_record.status = BackupRecord.Status.FAILED
        backup_record.error_message = "Backup file is missing."
        backup_record.save(update_fields=["status", "error_message"])
        write_operations_audit("backup verification failed", backup_record, actor=actor, reason=backup_record.error_message)
        return backup_record
    checksum = calculate_file_checksum(path)
    if backup_record.checksum_sha256 and checksum != backup_record.checksum_sha256:
        backup_record.status = BackupRecord.Status.FAILED
        backup_record.error_message = "Checksum mismatch."
        backup_record.save(update_fields=["status", "error_message"])
        write_operations_audit("backup verification failed", backup_record, actor=actor, reason="Checksum mismatch.")
        return backup_record
    backup_record.checksum_sha256 = checksum
    backup_record.file_size_bytes = path.stat().st_size
    backup_record.status = BackupRecord.Status.VERIFIED
    backup_record.verified_by = actor if getattr(actor, "is_authenticated", False) else None
    backup_record.verified_at = timezone.now()
    backup_record.error_message = None
    backup_record.save(update_fields=["checksum_sha256", "file_size_bytes", "status", "verified_by", "verified_at", "error_message"])
    write_operations_audit("backup verified", backup_record, actor=actor)
    return backup_record


def create_restore_test_record(backup_record, actor=None):
    record = RestoreTestRecord.objects.create(
        backup_record=backup_record,
        test_reference=make_reference("RESTORETEST"),
        status=RestoreTestRecord.Status.RUNNING,
        test_environment="checksum-and-metadata verification only",
        tested_by=actor if getattr(actor, "is_authenticated", False) else None,
        started_at=timezone.now(),
        notes="Milestone 11 safe restore test. Does not overwrite the active database.",
    )
    write_operations_audit("restore test created", record, actor=actor, reason=record.notes)
    return record


def current_row_counts_summary():
    labels = [
        "accounts.User",
        "accounts.MemberProfile",
        "fund.Fund",
        "fund.LedgerTransaction",
        "fund.ContributionSchedule",
        "fund.BankStatementImport",
        "fund.MonthlyValuation",
        "fund.MemberMonthlyStatement",
        "fund.WithdrawalRequest",
        "fund.GovernanceDocument",
        "fund.MemberInvitation",
        "fund.MembershipApplication",
        "fund.AuditLog",
    ]
    return {label: apps.get_model(label).objects.count() for label in labels}


def mark_restore_test_passed(restore_test_record, actor=None, summary=None):
    restore_test_record.status = RestoreTestRecord.Status.PASSED
    restore_test_record.completed_at = timezone.now()
    restore_test_record.tested_by = actor if getattr(actor, "is_authenticated", False) else restore_test_record.tested_by
    restore_test_record.objects_checked_summary = summary or "Checksum verified and active database row counts captured. No active restore performed."
    restore_test_record.row_counts_summary = current_row_counts_summary()
    restore_test_record.error_message = None
    restore_test_record.save(
        update_fields=["status", "completed_at", "tested_by", "objects_checked_summary", "row_counts_summary", "error_message", "updated_at"]
    )
    backup_record = restore_test_record.backup_record
    backup_record.status = BackupRecord.Status.RESTORED_TESTED
    backup_record.restore_tested_by = actor if getattr(actor, "is_authenticated", False) else None
    backup_record.restore_tested_at = timezone.now()
    backup_record.save(update_fields=["status", "restore_tested_by", "restore_tested_at"])
    write_operations_audit("restore test passed", restore_test_record, actor=actor)
    return restore_test_record


def mark_restore_test_failed(restore_test_record, actor=None, error_message=None):
    restore_test_record.status = RestoreTestRecord.Status.FAILED
    restore_test_record.completed_at = timezone.now()
    restore_test_record.tested_by = actor if getattr(actor, "is_authenticated", False) else restore_test_record.tested_by
    restore_test_record.error_message = error_message or "Restore test failed."
    restore_test_record.save(update_fields=["status", "completed_at", "tested_by", "error_message", "updated_at"])
    write_operations_audit("restore test failed", restore_test_record, actor=actor, reason=restore_test_record.error_message)
    return restore_test_record


def create_restore_verification_test(backup_record, actor=None):
    record = create_restore_test_record(backup_record, actor=actor)
    verified = verify_backup(backup_record, actor=actor)
    if verified.status == BackupRecord.Status.FAILED:
        return mark_restore_test_failed(record, actor=actor, error_message=verified.error_message)
    return mark_restore_test_passed(record, actor=actor)


def _model_label_to_filename(model_label):
    return model_label.lower().replace(".", "_") + ".csv"


def _stringify(value):
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _write_model_csv_to_zip(archive, model_label):
    model = apps.get_model(model_label)
    fields = list(model._meta.concrete_fields)
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow([field.attname for field in fields])
    for obj in model.objects.all().iterator():
        writer.writerow([_stringify(getattr(obj, field.attname)) for field in fields])
    archive.writestr(_model_label_to_filename(model_label), buffer.getvalue())


def create_data_export(export_type, actor, filters=None, notes=None):
    if actor is None or not getattr(actor, "is_authenticated", False):
        raise PermissionDenied("An authenticated actor is required to create a data export.")
    if not can_create_export(actor, export_type):
        raise PermissionDenied("You do not have permission to create this export.")
    _, export_root = ensure_operations_directories()
    reference = make_reference("EXPORT")
    record = DataExportRecord.objects.create(
        export_reference=reference,
        export_type=export_type,
        status=DataExportRecord.Status.REQUESTED,
        file="",
        filename=f"{reference}-{export_type}.zip",
        exported_by=actor,
        filters=filters or {},
        notes=notes or "",
    )
    write_operations_audit("data export requested", record, actor=actor, reason=notes)
    record.status = DataExportRecord.Status.RUNNING
    record.save(update_fields=["status"])
    try:
        generate_export_file(record)
        record.status = DataExportRecord.Status.COMPLETED
        record.exported_at = timezone.now()
        record.error_message = None
        record.save(update_fields=["status", "exported_at", "error_message", "updated_at"])
        write_operations_audit("data export completed", record, actor=actor, reason=notes)
        return record
    except Exception as exc:
        record.status = DataExportRecord.Status.FAILED
        record.error_message = str(exc)
        record.save(update_fields=["status", "error_message", "updated_at"])
        write_operations_audit("data export failed", record, actor=actor, reason=str(exc))
        return record


def generate_export_file(export_record):
    _, export_root = ensure_operations_directories()
    path = export_root / export_record.filename
    model_labels = EXPORT_MODEL_GROUPS.get(export_record.export_type)
    if not model_labels:
        raise ValidationError(f"Unsupported export type: {export_record.export_type}")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        manifest = {
            "export_reference": export_record.export_reference,
            "export_type": export_record.export_type,
            "created_at": timezone.now().isoformat(),
            "filters": export_record.filters or {},
            "models": model_labels,
        }
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
        for model_label in model_labels:
            _write_model_csv_to_zip(archive, model_label)
    export_record.file = str(path)
    export_record.file_size_bytes = path.stat().st_size
    export_record.checksum_sha256 = calculate_file_checksum(path)
    export_record.save(update_fields=["file", "file_size_bytes", "checksum_sha256", "updated_at"])
    return path


def protected_export_download(export_record, actor):
    if not can_download_export(actor, export_record):
        raise PermissionDenied("You do not have permission to download this export.")
    path = Path(export_record.file)
    if not path.exists():
        raise ValidationError("Export file is missing.")
    write_operations_audit("export downloaded", export_record, actor=actor)
    return path


def protected_backup_download(backup_record, actor):
    if not can_download_backup(actor):
        raise PermissionDenied("You do not have permission to download this backup.")
    path = backup_path(backup_record)
    if not path.exists():
        raise ValidationError("Backup file is missing.")
    write_operations_audit("backup downloaded", backup_record, actor=actor)
    return path


def cleanup_old_backup_records(days=None, actor=None, dry_run=True):
    days = days if days is not None else settings.BACKUP_RETENTION_DAYS
    cutoff = timezone.now() - timedelta(days=days)
    queryset = BackupRecord.objects.filter(created_at__lt=cutoff).exclude(status=BackupRecord.Status.ARCHIVED)
    count = queryset.count()
    target = BackupRecord.objects.order_by("-created_at").first() or BackupRecord(
        backup_reference="DRY-RUN",
        backup_type=BackupRecord.BackupType.CONFIG,
        storage_location=str(settings.BACKUP_ROOT),
        filename="dry-run",
    )
    if dry_run:
        write_operations_audit("old backup cleanup dry run", target, actor=actor, reason=f"{count} backup(s) older than {days} day(s)")
        return {"count": count, "archived": 0, "references": list(queryset.values_list("backup_reference", flat=True))}
    references = list(queryset.values_list("backup_reference", flat=True))
    archived = queryset.update(status=BackupRecord.Status.ARCHIVED)
    write_operations_audit("old backup cleanup confirmed", target, actor=actor, reason=f"Archived {archived} backup(s): {', '.join(references)}")
    return {"count": count, "archived": archived, "references": references}


def operations_status_context():
    ensure_operations_directories()
    latest_database = BackupRecord.objects.filter(backup_type=BackupRecord.BackupType.DATABASE).first()
    latest_media = BackupRecord.objects.filter(backup_type=BackupRecord.BackupType.MEDIA).first()
    latest_full = BackupRecord.objects.filter(backup_type=BackupRecord.BackupType.FULL).first()
    latest_verified = BackupRecord.objects.filter(status=BackupRecord.Status.VERIFIED).first()
    latest_restore_test = RestoreTestRecord.objects.first()
    failed_backups = BackupRecord.objects.filter(status=BackupRecord.Status.FAILED).count()
    latest_backup = BackupRecord.objects.filter(status__in=[BackupRecord.Status.COMPLETED, BackupRecord.Status.VERIFIED, BackupRecord.Status.RESTORED_TESTED]).first()
    backup_age_hours = None
    backup_age_warning = True
    if latest_backup:
        backup_age_hours = (timezone.now() - latest_backup.created_at).total_seconds() / 3600
        backup_age_warning = backup_age_hours > settings.BACKUP_ALERT_IF_OLDER_THAN_HOURS
    return {
        "latest_database_backup": latest_database,
        "latest_media_backup": latest_media,
        "latest_full_backup": latest_full,
        "latest_verified_backup": latest_verified,
        "latest_restore_test": latest_restore_test,
        "backup_age_hours": backup_age_hours,
        "backup_age_warning": backup_age_warning,
        "export_count": DataExportRecord.objects.count(),
        "failed_backup_count": failed_backups,
        "backup_root": str(settings.BACKUP_ROOT),
        "export_root": str(settings.EXPORT_ROOT),
        "media_root": str(settings.MEDIA_ROOT),
        "backup_retention_days": settings.BACKUP_RETENTION_DAYS,
        "backup_require_verification": settings.BACKUP_REQUIRE_VERIFICATION,
        "backup_encryption_enabled": settings.BACKUP_ENCRYPTION_ENABLED,
        "database_backend": connection.vendor,
    }
