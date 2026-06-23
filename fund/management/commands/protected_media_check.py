from django.core.management.base import BaseCommand

from fund.deployment_hardening import protected_media_check


class Command(BaseCommand):
    help = "Validate protected media configuration and protected-download readiness."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        self.stdout.write(protected_media_check(output_format=options["format"]))
