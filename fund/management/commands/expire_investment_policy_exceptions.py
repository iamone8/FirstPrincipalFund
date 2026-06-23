from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_date

from fund.services import expire_investment_policy_exceptions


class Command(BaseCommand):
    help = "Expire approved investment policy exceptions whose expiry date has passed."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", dest="as_of", default=None)

    def handle(self, *args, **options):
        as_of_date = parse_date(options["as_of"]) if options["as_of"] else timezone.localdate()
        if options["as_of"] and as_of_date is None:
            raise CommandError("--as-of must be in YYYY-MM-DD format.")
        expired = expire_investment_policy_exceptions(as_of_date)
        self.stdout.write(self.style.SUCCESS(f"Expired {len(expired)} investment policy exception(s)."))
