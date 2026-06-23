from django.core.management.base import BaseCommand

from fund.models import Fund
from fund.services import reconcile_loan_accounts


class Command(BaseCommand):
    help = "Reconcile loan balances and repayment schedule status flags."

    def add_arguments(self, parser):
        parser.add_argument("--fund", default="First Principal Fund")

    def handle(self, *args, **options):
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            self.stdout.write(self.style.ERROR("Fund not found."))
            return
        issues = reconcile_loan_accounts(fund)
        if not issues:
            self.stdout.write(self.style.SUCCESS("Loan reconciliation completed with no issues."))
            return
        self.stdout.write(self.style.WARNING(f"Loan reconciliation found {len(issues)} issue(s):"))
        for issue in issues:
            self.stdout.write(f"- {issue}")
