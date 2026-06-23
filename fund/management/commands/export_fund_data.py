from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import DataExportRecord
from fund.operations import create_data_export


class Command(BaseCommand):
    help = "Create a protected ZIP export of selected fund data."

    def add_arguments(self, parser):
        parser.add_argument("--type", required=True, choices=DataExportRecord.ExportType.values)
        parser.add_argument("--notes", default="")
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user was not found. Run seed_demo or pass --actor-email.")
        export = create_data_export(options["type"], actor=actor, filters={}, notes=options["notes"])
        self.stdout.write(f"Reference: {export.export_reference}")
        self.stdout.write(f"Status: {export.get_status_display()}")
        self.stdout.write(f"Path: {export.file or '-'}")
        self.stdout.write(f"Checksum: {export.checksum_sha256 or '-'}")
        if export.status == export.Status.FAILED:
            self.stderr.write(export.error_message or "Data export failed.")
        else:
            self.stdout.write(self.style.SUCCESS("Data export complete."))
