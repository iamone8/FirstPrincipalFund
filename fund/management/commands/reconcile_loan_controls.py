from django.core.management.base import BaseCommand, CommandError

from fund.models import Fund
from fund.services import reconcile_loan_arrears_and_exposure


class Command(BaseCommand):
    help = "Reconcile loan arrears, guarantor exposure, reminders, restructures, and write-off control records."

    def add_arguments(self, parser):
        parser.add_argument("--fund", default="First Principal Fund")

    def handle(self, *args, **options):
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund not found.")
        issues = reconcile_loan_arrears_and_exposure(fund)
        if not issues:
            self.stdout.write(self.style.SUCCESS("Loan-control reconciliation completed with no issues."))
            return
        self.stdout.write(self.style.WARNING(f"Loan-control reconciliation found {len(issues)} issue(s):"))
        for issue in issues:
            self.stdout.write(f"- {issue}")
