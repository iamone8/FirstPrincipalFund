from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, ReportingPeriod
from fund.reporting import reconcile_export_packs


class Command(BaseCommand):
    help = "Reconcile protected reporting export pack files, checksums, and manifest items."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--period-reference")

    def handle(self, *args, **options):
        if get_actor(options["actor_email"]) is None:
            raise CommandError("Actor was not found.")
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")
        period = None
        if options.get("period_reference"):
            period = ReportingPeriod.objects.get(fund=fund, period_reference=options["period_reference"])
        results = reconcile_export_packs(reporting_period=period, fund=None if period else fund)
        for result in results:
            issues = ", ".join(result["issues"]) if result["issues"] else "OK"
            self.stdout.write(f"{result['pack'].pack_reference}: {issues}")
        self.stdout.write(self.style.SUCCESS(f"Checked {len(results)} export pack(s)."))
