from django.core.management.base import BaseCommand, CommandError

from fund.models import Fund
from fund.services import reconcile_investment_holdings


class Command(BaseCommand):
    help = "Run a read-only investment holding consistency check."

    def add_arguments(self, parser):
        parser.add_argument("--fund-name", default=None, help="Optional fund name to scope the reconciliation.")
        parser.add_argument("--fail-on-issues", action="store_true", help="Exit with an error when issues are found.")

    def handle(self, *args, **options):
        fund = None
        if options["fund_name"]:
            fund = Fund.objects.get(name=options["fund_name"])
        issues = reconcile_investment_holdings(fund=fund)
        if not issues:
            self.stdout.write(self.style.SUCCESS("Investment holding reconciliation passed with no issues."))
            return
        for reference, message in issues:
            self.stdout.write(f"{reference}: {message}")
        summary = f"Investment holding reconciliation found {len(issues)} issue(s)."
        if options["fail_on_issues"]:
            raise CommandError(summary)
        self.stdout.write(self.style.WARNING(summary))
