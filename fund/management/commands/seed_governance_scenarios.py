from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.services import seed_scenario_templates


class Command(BaseCommand):
    help = "Seed Milestone 8 governance scenario templates."

    def add_arguments(self, parser):
        parser.add_argument("--actor", default="founder.admin@firstprincipalfund.local")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        User = get_user_model()
        actor = User.objects.get(email=options["actor"])
        result = seed_scenario_templates(actor)
        self.stdout.write(
            self.style.SUCCESS(
                f"Governance scenario templates ready: created {len(result['created'])}, existing {len(result['existing'])}."
            )
        )
