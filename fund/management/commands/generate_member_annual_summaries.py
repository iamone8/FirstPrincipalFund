from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, ReportingPeriod
from fund.reporting import create_all_member_annual_summaries


class Command(BaseCommand):
    help = "Generate member annual summaries for a reporting period."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--period-reference")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor was not found.")
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")
        queryset = ReportingPeriod.objects.filter(fund=fund)
        if options.get("period_reference"):
            queryset = queryset.filter(period_reference=options["period_reference"])
        period = queryset.first()
        if period is None:
            raise CommandError("Reporting period was not found.")
        summaries = create_all_member_annual_summaries(period, actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Generated {len(summaries)} member annual summarie(s) for {period.period_reference}."))
