from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.operations import backup_path, create_database_backup


class Command(BaseCommand):
    help = "Create a database backup record and backup artifact."

    def add_arguments(self, parser):
        parser.add_argument("--notes", default="")
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        backup = create_database_backup(actor=actor, notes=options["notes"])
        path = backup_path(backup)
        self.stdout.write(f"Reference: {backup.backup_reference}")
        self.stdout.write(f"Status: {backup.get_status_display()}")
        self.stdout.write(f"Path: {path}")
        self.stdout.write(f"Checksum: {backup.checksum_sha256 or '-'}")
        if backup.status == backup.Status.FAILED:
            self.stderr.write(backup.error_message or "Database backup failed.")
        else:
            self.stdout.write(self.style.SUCCESS("Database backup complete."))
