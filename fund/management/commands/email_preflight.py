from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from fund.deployment_hardening import email_preflight


class Command(BaseCommand):
    help = "Validate SMTP readiness. Sends a test email only with --send-test."

    def add_arguments(self, parser):
        parser.add_argument("--send-test", action="store_true")
        parser.add_argument("--to", default="")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        try:
            self.stdout.write(email_preflight(send_test=options["send_test"], to_address=options["to"], output_format=options["format"]))
        except ValidationError as exc:
            raise CommandError(exc.messages[0] if hasattr(exc, "messages") else str(exc))
