from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.phase1 import seed_pilot_runbook


class Command(BaseCommand):
    help = "Idempotently seed the Phase 1 first-month pilot runbook."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        result = seed_pilot_runbook(actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Seeded pilot runbook: {len(result['created'])} created, {len(result['existing'])} existing."))
