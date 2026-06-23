from django.core.management.base import BaseCommand, CommandError

from fund.deployment_hardening import check_production_health


class Command(BaseCommand):
    help = "Container healthcheck command."

    def handle(self, *args, **options):
        health = check_production_health()
        if health["database"] != "ok":
            raise CommandError("Database unavailable.")
        self.stdout.write("ok")
