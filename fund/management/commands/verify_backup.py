from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import BackupRecord
from fund.operations import backup_path, verify_backup


class Command(BaseCommand):
    help = "Verify a backup checksum by backup reference."

    def add_arguments(self, parser):
        parser.add_argument("--reference", required=True)
        add_actor_argument(parser)

    def handle(self, *args, **options):
        try:
            backup = BackupRecord.objects.get(backup_reference=options["reference"])
        except BackupRecord.DoesNotExist as exc:
            raise CommandError("Backup reference not found.") from exc
        actor = get_actor(options["actor_email"])
        backup = verify_backup(backup, actor=actor)
        self.stdout.write(f"Reference: {backup.backup_reference}")
        self.stdout.write(f"Status: {backup.get_status_display()}")
        self.stdout.write(f"Path: {backup_path(backup)}")
        self.stdout.write(f"Checksum: {backup.checksum_sha256 or '-'}")
        if backup.status == backup.Status.FAILED:
            self.stderr.write(backup.error_message or "Backup verification failed.")
        else:
            self.stdout.write(self.style.SUCCESS("Backup verified."))
