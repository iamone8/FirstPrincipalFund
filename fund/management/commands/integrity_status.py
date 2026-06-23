from django.core.management.base import BaseCommand, CommandError

from fund.integrity import get_integrity_dashboard_summary
from fund.models import Fund


class Command(BaseCommand):
    help = "Print Integrity Center status."

    def add_arguments(self, parser):
        parser.add_argument("--fund", default="First Principal Fund")

    def handle(self, *args, **options):
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")
        summary = get_integrity_dashboard_summary(fund)
        latest = summary["latest_run"]
        self.stdout.write(f"Fund: {fund.name}")
        self.stdout.write(f"Latest run: {latest.run_reference if latest else '-'}")
        self.stdout.write(f"Latest run status: {latest.get_status_display() if latest else 'Not run'}")
        self.stdout.write(f"Open issues: {summary['open_total']}")
        self.stdout.write(f"Critical: {summary['open_critical']}")
        self.stdout.write(f"High: {summary['open_high']}")
        self.stdout.write(f"Warning: {summary['open_warning']}")
        if summary["stale_critical"]:
            self.stdout.write(self.style.ERROR("Integrity run freshness is critical or missing."))
        elif summary["stale_warning"]:
            self.stdout.write(self.style.WARNING("Integrity run freshness warning."))
        else:
            self.stdout.write(self.style.SUCCESS("Integrity run freshness is within policy."))
