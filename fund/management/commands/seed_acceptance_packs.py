from django.core.management.base import BaseCommand

from fund.acceptance import seed_acceptance_packs
from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund


class Command(BaseCommand):
    help = "Idempotently seed Milestone 24 acceptance test packs and cases."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        fund = Fund.objects.filter(name="First Principal Fund").first()
        result = seed_acceptance_packs(actor=actor, fund=fund)
        self.stdout.write(
            self.style.SUCCESS(
                "Seeded acceptance packs. "
                f"Packs created: {result['created']}; packs updated: {result['updated']}; "
                f"cases created: {result['case_created']}; cases updated: {result['case_updated']}."
            )
        )
