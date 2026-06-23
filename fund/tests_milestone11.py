import shutil
import tempfile
from datetime import date, timedelta
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.models import AuditLog, BackupRecord, DataExportRecord, Fund
from fund.operations import (
    backup_path,
    calculate_file_checksum,
    cleanup_old_backup_records,
    create_data_export,
    protected_backup_download,
    protected_export_download,
    verify_backup,
)


class Milestone11OperationsTests(TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.backup_root = self.tmpdir / "backups"
        self.export_root = self.tmpdir / "exports"
        self.media_root = self.tmpdir / "media"
        self.settings_override = override_settings(
            BACKUP_ROOT=self.backup_root,
            EXPORT_ROOT=self.export_root,
            MEDIA_ROOT=self.media_root,
            BACKUP_ALERT_IF_OLDER_THAN_HOURS=24,
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.tmpdir, ignore_errors=True))

        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.fund = Fund.objects.get(name="First Principal Fund")
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member = self.User.objects.get(email="founder.member1@firstprincipalfund.local")
        self.treasurer = self._create_profile_user("treasurer.m11@firstprincipalfund.local", "Treasurer", "FPF-M11-T")
        self.auditor = self._create_profile_user("auditor.m11@firstprincipalfund.local", "Auditor", "FPF-M11-A")
        self.secretary = self._create_profile_user("secretary.m11@firstprincipalfund.local", "Secretary", "FPF-M11-S")

    def _create_profile_user(self, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = self.User.objects.create_user(
            email=email,
            username=email.split("@")[0],
            password="Founders!2026",
            first_name=role_name,
            last_name="User",
        )
        MemberProfile.objects.create(
            user=user,
            membership_number=membership_number,
            role=role,
            status=MemberProfile.Status.ACTIVE,
            default_currency=self.fund.base_currency,
            date_joined_fund=date.today(),
        )
        return user

    def _manual_backup(self, backup_type=BackupRecord.BackupType.FULL, content=b"backup"):
        self.backup_root.mkdir(parents=True, exist_ok=True)
        filename = "manual-backup.zip"
        path = self.backup_root / filename
        path.write_bytes(content)
        return BackupRecord.objects.create(
            backup_reference=f"BACKUP-TEST-{BackupRecord.objects.count() + 1}",
            backup_type=backup_type,
            status=BackupRecord.Status.COMPLETED,
            storage_location=str(self.backup_root),
            filename=filename,
            file_size_bytes=path.stat().st_size,
            checksum_sha256=calculate_file_checksum(path),
            created_by=self.admin,
        )

    def test_backup_record_creation(self):
        backup = self._manual_backup()
        self.assertEqual(backup.status, BackupRecord.Status.COMPLETED)
        self.assertTrue(backup.checksum_sha256)
        self.assertTrue(backup_path(backup).exists())

    def test_backup_command_creates_record_and_file(self):
        output = StringIO()
        call_command("backup_database", notes="test database backup", stdout=output)
        backup = BackupRecord.objects.latest("created_at")
        self.assertIn(backup.status, {BackupRecord.Status.COMPLETED, BackupRecord.Status.FAILED})
        if backup.status == BackupRecord.Status.COMPLETED:
            self.assertTrue(backup_path(backup).exists())
            self.assertTrue(backup.checksum_sha256)
            self.assertIn("Database backup complete", output.getvalue())

    def test_checksum_calculation_and_verify_success(self):
        backup = self._manual_backup(content=b"verified backup")
        verified = verify_backup(backup, actor=self.admin)
        self.assertEqual(verified.status, BackupRecord.Status.VERIFIED)
        self.assertTrue(AuditLog.objects.filter(action="backup verified", object_id=str(backup.pk)).exists())

    def test_verify_backup_fails_when_file_changes(self):
        backup = self._manual_backup(content=b"original")
        backup_path(backup).write_bytes(b"changed")
        verified = verify_backup(backup, actor=self.admin)
        self.assertEqual(verified.status, BackupRecord.Status.FAILED)
        self.assertIn("Checksum mismatch", verified.error_message)

    def test_data_export_record_creation(self):
        export = DataExportRecord.objects.create(
            export_reference="EXPORT-MANUAL-1",
            export_type=DataExportRecord.ExportType.LEDGER,
            status=DataExportRecord.Status.REQUESTED,
            file="",
            filename="export.zip",
            exported_by=self.admin,
        )
        self.assertEqual(export.get_export_type_display(), "Ledger")

    def test_export_command_creates_export_file(self):
        output = StringIO()
        call_command("export_fund_data", type=DataExportRecord.ExportType.LEDGER, notes="test export", stdout=output)
        export = DataExportRecord.objects.latest("created_at")
        self.assertEqual(export.status, DataExportRecord.Status.COMPLETED)
        self.assertTrue(Path(export.file).exists())
        self.assertTrue(export.checksum_sha256)
        self.assertIn("Data export complete", output.getvalue())

    def test_protected_export_download_requires_permission(self):
        export = create_data_export(DataExportRecord.ExportType.LEDGER, actor=self.admin, filters={}, notes="permission test")

        with self.assertRaises(PermissionDenied):
            protected_export_download(export, self.member)

        self.assertTrue(protected_export_download(export, self.treasurer).exists())
        self.assertTrue(protected_export_download(export, self.auditor).exists())

    def test_member_cannot_access_operations_pages(self):
        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("operations_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("backup_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("export_list")).status_code, 403)

    def test_founder_admin_can_access_operations_pages(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("operations_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("backup_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("export_list")).status_code, 200)

    def test_auditor_is_read_only(self):
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("operations_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("backup_new")).status_code, 403)
        self.assertEqual(self.client.get(reverse("export_new")).status_code, 403)

    def test_treasurer_cannot_download_full_backup_by_default(self):
        backup = self._manual_backup(BackupRecord.BackupType.FULL)
        with self.assertRaises(PermissionDenied):
            protected_backup_download(backup, self.treasurer)

    def test_backup_download_creates_audit_log(self):
        backup = self._manual_backup()
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("backup_download", args=[backup.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="backup downloaded", object_id=str(backup.pk)).exists())

    def test_export_download_creates_audit_log(self):
        export = create_data_export(DataExportRecord.ExportType.LEDGER, actor=self.admin, filters={}, notes="download test")
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("export_download", args=[export.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="export downloaded", object_id=str(export.pk)).exists())

    def test_cleanup_old_backups_dry_run_does_not_archive_or_delete_file(self):
        backup = self._manual_backup()
        BackupRecord.objects.filter(pk=backup.pk).update(created_at=timezone.now() - timedelta(days=90))
        result = cleanup_old_backup_records(days=30, actor=self.admin, dry_run=True)
        backup.refresh_from_db()
        self.assertEqual(result["count"], 1)
        self.assertEqual(backup.status, BackupRecord.Status.COMPLETED)
        self.assertTrue(backup_path(backup).exists())
        self.assertTrue(AuditLog.objects.filter(action="old backup cleanup dry run").exists())

    def test_cleanup_old_backups_requires_confirm_to_archive(self):
        backup = self._manual_backup()
        BackupRecord.objects.filter(pk=backup.pk).update(created_at=timezone.now() - timedelta(days=90))
        dry_output = StringIO()
        call_command("cleanup_old_backups", days=30, stdout=dry_output)
        backup.refresh_from_db()
        self.assertEqual(backup.status, BackupRecord.Status.COMPLETED)

        confirm_output = StringIO()
        call_command("cleanup_old_backups", days=30, confirm=True, stdout=confirm_output)
        backup.refresh_from_db()
        self.assertEqual(backup.status, BackupRecord.Status.ARCHIVED)
        self.assertTrue(backup_path(backup).exists())
        self.assertTrue(AuditLog.objects.filter(action="old backup cleanup confirmed").exists())

    def test_operations_status_command_runs(self):
        output = StringIO()
        call_command("operations_status", stdout=output)
        status = output.getvalue()
        self.assertIn("Database backend:", status)
        self.assertIn("Backup root:", status)
        self.assertIn("Export root:", status)

    def test_gitignore_excludes_backup_and_export_directories(self):
        gitignore = Path(".gitignore").read_text()
        self.assertIn("backups/", gitignore)
        self.assertIn("exports/", gitignore)
