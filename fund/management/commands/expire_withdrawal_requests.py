from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_date

from fund.services import expire_old_withdrawal_requests


class Command(BaseCommand):
    help = "Expire submitted, under-review, or info-requested withdrawal requests past their expiry date."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", default="", help="Expiry date in YYYY-MM-DD format. Defaults to today.")
        parser.add_argument("--actor", default="", help="Optional actor email for audit attribution.")

    def handle(self, *args, **options):
        as_of = timezone.localdate()
        if options["as_of"]:
            as_of = parse_date(options["as_of"])
            if as_of is None:
                raise CommandError("--as-of must be a valid date in YYYY-MM-DD format.")

        actor = None
        if options["actor"]:
            User = get_user_model()
            try:
                actor = User.objects.get(email=options["actor"])
            except User.DoesNotExist as exc:
                raise CommandError(f"No user found for --actor {options['actor']}.") from exc

        expired = expire_old_withdrawal_requests(as_of, actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Expired {len(expired)} withdrawal request(s) as of {as_of}."))
