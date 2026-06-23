from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts.security import unlock_identifier


class Command(BaseCommand):
    help = "Unlock a locked login identifier after out-of-band verification."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="Email/login identifier to unlock.")
        parser.add_argument("--reason", required=True, help="Audit reason for the unlock.")
        parser.add_argument("--actor", default="", help="Optional actor email recorded in the audit log.")

    def handle(self, *args, **options):
        actor = None
        if options["actor"]:
            actor = get_user_model().objects.filter(email__iexact=options["actor"]).first()
            if actor is None:
                raise CommandError(f"Actor not found: {options['actor']}")
        lockout = unlock_identifier(options["email"], actor=actor, reason=options["reason"])
        self.stdout.write(self.style.SUCCESS(f"Unlocked {lockout.email_or_username}."))
