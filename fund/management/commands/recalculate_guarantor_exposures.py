from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund
from fund.services import recalculate_all_guarantor_exposures


class Command(BaseCommand):
    help = "Recalculate guarantor exposure records for loan accounts."

    def add_arguments(self, parser):
        parser.add_argument("--fund", default="First Principal Fund")
        add_actor_argument(parser)

    def handle(self, *args, **options):
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund not found.")
        exposures = recalculate_all_guarantor_exposures(fund=fund, actor=get_actor(options.get("actor_email")))
        self.stdout.write(self.style.SUCCESS(f"Recalculated {len(exposures)} guarantor exposure record(s)."))
