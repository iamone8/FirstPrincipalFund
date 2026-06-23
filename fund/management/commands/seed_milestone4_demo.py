from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import MemberProfile
from fund.models import BankAccount, BankStatementImport, BankStatementLine, ContributionSchedule, Fund
from fund.services import (
    create_bank_account,
    create_bank_statement_import,
    create_contribution_from_bank_line,
    create_or_update_reconciliation,
    generate_monthly_contribution_schedules,
    ignore_bank_line,
    import_bank_csv_lines,
)


SAMPLE_CSV = """Date,Description,Reference,Amount,Balance
{today},Founder Member One contribution,FPF-002,100.00,100.00
{today},Founder Member Two partial contribution,FPF-003,40.00,140.00
{today},Founder Member Two partial contribution,FPF-003,40.00,140.00
{today},Monthly bank fee,FEE-001,-2.50,137.50
{today},Unidentified transfer,MISC-001,25.00,162.50
"""


class Command(BaseCommand):
    help = "Seed Milestone 4 demo bank account, CSV import, statement lines, matches, and reconciliation."

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        today = timezone.localdate()
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.get(email="founder.admin@firstprincipalfund.local")

        bank_account = BankAccount.objects.filter(fund=fund, account_name="FPF Operating Account").first()
        if bank_account is None:
            bank_account = create_bank_account(
                fund=fund,
                account_name="FPF Operating Account",
                bank_name="Demo Bank",
                account_type=BankAccount.AccountType.CURRENT,
                account_number_masked="****1234",
                sort_code="00-00-00",
                currency=fund.base_currency,
                opening_balance=Decimal("0.00"),
                current_balance=Decimal("0.00"),
                actor=actor,
            )

        generate_monthly_contribution_schedules(fund, today.year, today.month, actor)
        csv_content = SAMPLE_CSV.format(today=today.isoformat())
        import_batch = BankStatementImport.objects.filter(original_filename="milestone4-sample-bank-statement.csv").first()
        if import_batch is None:
            import_batch = create_bank_statement_import(
                bank_account=bank_account,
                import_file=ContentFile(csv_content.encode("utf-8"), name="milestone4-sample-bank-statement.csv"),
                original_filename="milestone4-sample-bank-statement.csv",
                imported_by=actor,
                notes="Milestone 4 demo import",
            )
        if not import_batch.lines.exists():
            import_bank_csv_lines(
                import_batch,
                {
                    "transaction_date": "Date",
                    "description": "Description",
                    "reference": "Reference",
                    "amount": "Amount",
                    "balance": "Balance",
                    "value_date": "",
                    "currency": "",
                },
                actor=actor,
            )

        member_one = MemberProfile.objects.get(membership_number="FPF-002")
        schedule_one = ContributionSchedule.objects.get(
            fund=fund,
            member=member_one,
            due_month__year=today.year,
            due_month__month=today.month,
        )
        contribution_line = import_batch.lines.filter(description__icontains="Member One", match_status=BankStatementLine.MatchStatus.UNMATCHED).first()
        if contribution_line is not None:
            create_contribution_from_bank_line(contribution_line, schedule_one, actor)

        fee_line = import_batch.lines.filter(description__icontains="bank fee", match_status=BankStatementLine.MatchStatus.UNMATCHED).first()
        if fee_line is not None:
            ignore_bank_line(fee_line, actor, "Demo bank fee ignored until expense workflow is expanded.")

        create_or_update_reconciliation(
            fund=fund,
            bank_account=bank_account,
            year=today.year,
            month=today.month,
            actor=actor,
            opening_bank_balance=Decimal("0.00"),
            closing_bank_balance=Decimal("162.50"),
            notes="Milestone 4 demo reconciliation",
        )

        self.stdout.write(self.style.SUCCESS("Seeded Milestone 4 demo bank import and reconciliation data."))
