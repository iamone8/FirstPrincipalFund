from django.core.management.base import BaseCommand

from fund.operations import operations_status_context


class Command(BaseCommand):
    help = "Print backup, restore test, export, and deployment readiness status."

    def handle(self, *args, **options):
        status = operations_status_context()
        self.stdout.write(f"Database backend: {status['database_backend']}")
        self.stdout.write(f"Backup root: {status['backup_root']}")
        self.stdout.write(f"Export root: {status['export_root']}")
        self.stdout.write(f"Media root: {status['media_root']}")
        self.stdout.write(f"Backup retention days: {status['backup_retention_days']}")
        self.stdout.write(f"Backup verification required: {status['backup_require_verification']}")
        self.stdout.write(f"Backup encryption enabled: {status['backup_encryption_enabled']}")
        self.stdout.write(f"Failed backups: {status['failed_backup_count']}")
        latest_verified = status["latest_verified_backup"]
        latest_restore_test = status["latest_restore_test"]
        self.stdout.write(f"Latest verified backup: {latest_verified.backup_reference if latest_verified else '-'}")
        self.stdout.write(f"Latest restore test: {latest_restore_test.test_reference if latest_restore_test else '-'}")
        if status["backup_age_hours"] is None:
            self.stdout.write("Latest backup age: unknown")
        else:
            self.stdout.write(f"Latest backup age hours: {status['backup_age_hours']:.1f}")
        if status["backup_age_warning"]:
            self.stdout.write(self.style.WARNING("Warning: latest backup is missing or older than the configured threshold."))
        else:
            self.stdout.write(self.style.SUCCESS("Backup age is within the configured threshold."))
