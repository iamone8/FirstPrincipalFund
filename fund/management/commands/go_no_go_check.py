import json

from django.core.management.base import BaseCommand, CommandError

from fund.models import ProductionSimulationRun
from fund.production_simulation import run_go_no_go_gate


class Command(BaseCommand):
    help = "Evaluate the local go/no-go gate for the latest or selected production simulation run."

    def add_arguments(self, parser):
        parser.add_argument("--run-reference", default="")
        parser.add_argument("--fail-on-no-go", action="store_true")

    def handle(self, *args, **options):
        run = ProductionSimulationRun.objects.filter(run_reference=options["run_reference"]).first() if options["run_reference"] else ProductionSimulationRun.objects.first()
        if run is None:
            raise CommandError("No production simulation run found.")
        gate = run_go_no_go_gate(run)
        self.stdout.write(json.dumps(gate, indent=2, default=str))
        if options["fail_on_no_go"] and gate["recommendation"] != "go":
            raise CommandError("Go/no-go gate recommendation is no_go.")
