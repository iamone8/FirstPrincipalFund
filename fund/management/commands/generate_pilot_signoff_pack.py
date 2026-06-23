from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.production_simulation import seed_production_simulation_packs


class Command(BaseCommand):
    help = "Generate the default local pilot sign-off pack set."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        result = seed_production_simulation_packs(actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Pilot sign-off pack generation complete: {result}"))
