from django.core.management.base import BaseCommand

from fund.management.commands._operations import get_actor
from fund.models import Fund, LoanAccount
from fund.services import generate_loan_repayment_schedule


class Command(BaseCommand):
    help = "Generate missing repayment schedules for loan accounts."

    def add_arguments(self, parser):
        parser.add_argument("--fund", default="First Principal Fund")

    def handle(self, *args, **options):
        actor = get_actor()
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            self.stdout.write(self.style.ERROR("Fund not found."))
            return
        count = 0
        for account in LoanAccount.objects.filter(fund=fund).exclude(status=LoanAccount.Status.REVERSED):
            before = account.repayment_schedules.count()
            generate_loan_repayment_schedule(account, actor=actor)
            after = account.repayment_schedules.count()
            if after > before:
                count += 1
        self.stdout.write(self.style.SUCCESS(f"Generated schedules for {count} loan account(s)."))
