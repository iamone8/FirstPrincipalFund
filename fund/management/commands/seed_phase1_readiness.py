from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.phase1 import seed_phase1_readiness


class Command(BaseCommand):
    help = "Idempotently seed Phase 1 readiness checks."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        result = seed_phase1_readiness(actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Seeded Phase 1 readiness: {len(result['created'])} created, {len(result['existing'])} existing."))
