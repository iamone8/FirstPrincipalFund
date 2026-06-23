from datetime import datetime

from django.core.management.base import BaseCommand, CommandError

from fund.services import expire_old_invitations


class Command(BaseCommand):
    help = "Expire old draft or sent member invitations."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", required=True, help="Date to expire against, for example 2026-06-30.")

    def handle(self, *args, **options):
        try:
            as_of_date = datetime.strptime(options["as_of"], "%Y-%m-%d").date()
        except ValueError as exc:
            raise CommandError("--as-of must use YYYY-MM-DD format.") from exc
        expired = expire_old_invitations(as_of_date)
        self.stdout.write(self.style.SUCCESS(f"Expired {len(expired)} member invitation(s) as of {as_of_date}."))
