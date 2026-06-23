from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.operations import cleanup_old_backup_records


class Command(BaseCommand):
    help = "Archive old backup records. Defaults to a dry run unless --confirm is supplied."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=None)
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--confirm", action="store_true")
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        dry_run = not options["confirm"] or options["dry_run"]
        result = cleanup_old_backup_records(days=options["days"], actor=actor, dry_run=dry_run)
        self.stdout.write(f"Old backups found: {result['count']}")
        self.stdout.write(f"Archived: {result['archived']}")
        if result["references"]:
            self.stdout.write("References:")
            for reference in result["references"]:
                self.stdout.write(f"- {reference}")
        if dry_run:
            self.stdout.write("Dry run only. Re-run with --confirm to archive matching records.")
        else:
            self.stdout.write(self.style.SUCCESS("Old backup records archived."))
