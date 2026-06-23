from datetime import date

from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, ReportingPeriod
from fund.reporting import create_reporting_period, prepare_reporting_period


class Command(BaseCommand):
    help = "Create or prepare a tax-supporting reporting period."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--period-reference", help="Prepare an existing reporting period by reference.")
        parser.add_argument("--title", default="")
        parser.add_argument("--start-date", help="YYYY-MM-DD, required when creating a period.")
        parser.add_argument("--end-date", help="YYYY-MM-DD, required when creating a period.")
        parser.add_argument("--period-type", default=ReportingPeriod.PeriodType.ANNUAL, choices=[choice[0] for choice in ReportingPeriod.PeriodType.choices])
        parser.add_argument("--reporting-basis", default=ReportingPeriod.ReportingBasis.CASH, choices=[choice[0] for choice in ReportingPeriod.ReportingBasis.choices])
        parser.add_argument("--notes", default="Prepared from management command.")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor was not found.")
        fund = Fund.objects.select_related("base_currency").filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")

        if options.get("period_reference"):
            period = ReportingPeriod.objects.get(period_reference=options["period_reference"], fund=fund)
        else:
            if not options.get("start_date") or not options.get("end_date"):
                raise CommandError("--start-date and --end-date are required when creating a reporting period.")
            start_date = date.fromisoformat(options["start_date"])
            end_date = date.fromisoformat(options["end_date"])
            title = options["title"] or f"{fund.name} {start_date:%Y} reporting period"
            period = ReportingPeriod.objects.filter(fund=fund, start_date=start_date, end_date=end_date, title=title).first()
            if period is None:
                period = create_reporting_period(
                    fund,
                    actor,
                    title=title,
                    start_date=start_date,
                    end_date=end_date,
                    period_type=options["period_type"],
                    reporting_basis=options["reporting_basis"],
                    notes=options["notes"],
                )

        if period.status == ReportingPeriod.Status.DRAFT:
            prepare_reporting_period(period, actor, notes=options["notes"])
            period.refresh_from_db()
        self.stdout.write(self.style.SUCCESS(f"Reporting period ready: {period.period_reference} ({period.status})."))
