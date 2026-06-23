from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, ProductionSimulationRun
from fund.production_simulation import create_production_simulation_run, run_production_simulation_checks


class Command(BaseCommand):
    help = "Create and run local production simulation checks."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--title", default="Local Production Simulation")
        parser.add_argument("--simulation-type", default=ProductionSimulationRun.SimulationType.LOCAL_PILOT, choices=[choice[0] for choice in ProductionSimulationRun.SimulationType.choices])
        parser.add_argument("--fail-on-critical", action="store_true")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found. Run seed_demo first or pass --actor-email.")
        fund = Fund.objects.filter(name="First Principal Fund").first()
        run = create_production_simulation_run(
            actor,
            {"fund": fund, "title": options["title"], "simulation_type": options["simulation_type"]},
        )
        run = run_production_simulation_checks(run, actor=actor)
        self.stdout.write(f"{run.run_reference}: {run.get_status_display()}")
        self.stdout.write(run.overall_summary)
        critical_failed = run.checks.filter(status="failed", severity="critical").count()
        if options["fail_on_critical"] and critical_failed:
            raise CommandError(f"Production simulation has {critical_failed} critical failed check(s).")
