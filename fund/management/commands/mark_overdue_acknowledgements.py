from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_date

from fund.services import mark_overdue_acknowledgements


class Command(BaseCommand):
    help = "Mark pending document acknowledgements overdue as of a date."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", default="", help="Date in YYYY-MM-DD format. Defaults to today.")

    def handle(self, *args, **options):
        as_of = timezone.localdate()
        if options["as_of"]:
            as_of = parse_date(options["as_of"])
            if as_of is None:
                raise CommandError("--as-of must be a valid date in YYYY-MM-DD format.")
        marked = mark_overdue_acknowledgements(as_of)
        self.stdout.write(self.style.SUCCESS(f"Marked {len(marked)} acknowledgement(s) overdue as of {as_of}."))
