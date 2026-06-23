from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, ProductionSimulationRun
from fund.production_simulation import (
    create_production_simulation_run,
    get_production_simulation_policy,
    seed_production_simulation_packs,
)


class Command(BaseCommand):
    help = "Seed Milestone 25(b) production simulation demo records."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        call_command("seed_acceptance_packs", verbosity=0)
        actor = get_actor(options["actor_email"])
        fund = Fund.objects.filter(name="First Principal Fund").first()
        get_production_simulation_policy(fund)
        run = ProductionSimulationRun.objects.filter(title="Milestone 25(b) Local Production Simulation").first()
        if run is None:
            run = create_production_simulation_run(
                actor,
                {
                    "fund": fund,
                    "title": "Milestone 25(b) Local Production Simulation",
                    "simulation_type": ProductionSimulationRun.SimulationType.LOCAL_PILOT,
                    "notes": "Seeded demo run for local production simulation and sign-off.",
                },
            )
        pack_result = seed_production_simulation_packs(actor=actor, fund=fund, run=run)
        self.stdout.write(self.style.SUCCESS(f"Milestone 25(b) demo seeded. Run: {run.run_reference}. Packs: {pack_result}"))
