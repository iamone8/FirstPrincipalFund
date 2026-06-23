from django.core.management.base import BaseCommand

from fund.models import Fund
from fund.services import reconcile_distribution_declarations


class Command(BaseCommand):
    help = "Read-only consistency check for distribution declarations, entitlements, evidence, posting, and reversals."

    def add_arguments(self, parser):
        parser.add_argument("--fund", default="First Principal Fund")

    def handle(self, *args, **options):
        fund = Fund.objects.filter(name=options["fund"]).first()
        issues = reconcile_distribution_declarations(fund)
        if not issues:
            self.stdout.write(self.style.SUCCESS("No distribution reconciliation issues detected."))
            return
        for issue in issues:
            self.stdout.write(self.style.WARNING(str(issue)))
        self.stdout.write(self.style.WARNING(f"{len(issues)} distribution issue(s) detected."))
