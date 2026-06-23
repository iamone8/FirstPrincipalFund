from datetime import datetime

from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.remediation import expire_remediation_exceptions


class Command(BaseCommand):
    help = "Expire remediation exceptions that have reached their expiry date."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--as-of", help="Date to use for expiry, e.g. 2026-06-30.")
        parser.add_argument("--notify", action="store_true", help="Allow policy-controlled expired-exception notifications.")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        as_of = None
        if options.get("as_of"):
            as_of = timezone.make_aware(datetime.strptime(options["as_of"], "%Y-%m-%d"))
        expired = expire_remediation_exceptions(as_of_date=as_of, actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Expired {len(expired)} remediation exception(s)."))
