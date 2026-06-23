from datetime import date

from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, LoanArrearsRecord
from fund.services import detect_loan_arrears


class Command(BaseCommand):
    help = "Detect overdue loan repayment schedules and create or update arrears records."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", dest="as_of", help="Detection date in YYYY-MM-DD format.")
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--fail-on-critical", action="store_true")
        add_actor_argument(parser)

    def handle(self, *args, **options):
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund not found.")
        actor = get_actor(options.get("actor_email"))
        as_of_date = date.fromisoformat(options["as_of"]) if options.get("as_of") else date.today()
        result = detect_loan_arrears(fund=fund, as_of_date=as_of_date, actor=actor)
        critical_count = LoanArrearsRecord.objects.filter(
            fund=fund,
            severity=LoanArrearsRecord.Severity.CRITICAL,
        ).exclude(status=LoanArrearsRecord.Status.RESOLVED).count()
        message = f"Loan arrears detection completed. Active/updated: {len(result['records'])}. Resolved: {len(result['resolved'])}. Critical: {critical_count}."
        if options["fail_on_critical"] and critical_count:
            raise CommandError(message)
        self.stdout.write(self.style.SUCCESS(message))
