from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import ProductionSimulationRun
from fund.production_simulation import generate_simulation_evidence_archive


class Command(BaseCommand):
    help = "Generate a protected ZIP evidence archive for a production simulation run."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--run-reference", default="")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        run = ProductionSimulationRun.objects.filter(run_reference=options["run_reference"]).first() if options["run_reference"] else ProductionSimulationRun.objects.first()
        if run is None:
            raise CommandError("No production simulation run found.")
        archive = generate_simulation_evidence_archive(run, actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Archive generated: {archive.archive_reference} ({archive.filename})"))
