from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.production_simulation import seed_production_simulation_packs


class Command(BaseCommand):
    help = "Seed Milestone 25(b) local pilot sign-off packs and items."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        result = seed_production_simulation_packs(actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Production simulation sign-off packs seeded: {result}"))
