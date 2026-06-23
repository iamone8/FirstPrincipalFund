from django.core.management.base import BaseCommand

from fund.deployment_hardening import production_settings_check


class Command(BaseCommand):
    help = "Validate production settings readiness with redacted output."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        self.stdout.write(production_settings_check(output_format=options["format"]))
