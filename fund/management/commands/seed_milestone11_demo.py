from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.management.commands._operations import get_actor
from fund.models import DataExportRecord
from fund.operations import (
    create_database_backup,
    create_data_export,
    create_media_backup,
    create_restore_verification_test,
)


class Command(BaseCommand):
    help = "Seed Milestone 11 operations demo backups, restore test, and export data."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="Founders!2026")

    def handle(self, *args, **options):
        call_command("seed_milestone10_demo", password=options["password"], verbosity=0)
        actor = get_actor()
        database_backup = create_database_backup(actor=actor, notes="Milestone 11 demo database backup")
        create_media_backup(actor=actor, notes="Milestone 11 demo media backup")
        if database_backup.status != database_backup.Status.FAILED:
            create_restore_verification_test(database_backup, actor=actor)
        create_data_export(
            DataExportRecord.ExportType.LEDGER,
            actor=actor,
            filters={},
            notes="Milestone 11 demo ledger export",
        )
        self.stdout.write(self.style.SUCCESS("Seeded Milestone 11 operations demo data."))
