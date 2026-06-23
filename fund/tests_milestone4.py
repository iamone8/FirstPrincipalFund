from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    BankAccount,
    BankStatementImport,
    BankStatementLine,
    ContributionSchedule,
    Fund,
    LedgerTransaction,
    Reconciliation,
    UnitTransaction,
)
from fund.services import (
    create_bank_account,
    create_bank_statement_import,
    create_contribution_from_bank_line,
    create_contribution_transaction,
    create_or_update_reconciliation,
    generate_schedule_for_member,
    ignore_bank_line,
    import_bank_csv_lines,
    lock_reconciliation,
    mark_reconciliation_reconciled,
    match_bank_line_to_ledger,
)


class Milestone4BankReconciliationTests(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        self.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        self.treasurer = self._create_profile_user("treasurer.m4@firstprincipalfund.local", "Treasurer", "FPF-M4-T")
        self.auditor = self._create_profile_user("auditor.m4@firstprincipalfund.local", "Auditor", "FPF-M4-A")
        self.bank_account = create_bank_account(
            fund=self.fund,
            account_name="Test Operating Account",
            bank_name="Demo Bank",
            account_type=BankAccount.AccountType.CURRENT,
            account_number_masked="****9876",
            currency=self.fund.base_currency,
            opening_balance=Decimal("0.00"),
            current_balance=Decimal("0.00"),
            actor=self.admin,
        )

    def _create_profile_user(self, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = self.User.objects.create_user(
            email=email,
            username=email.split("@")[0],
            password="Founders!2026",
            first_name=role_name,
            last_name="User",
        )
        MemberProfile.objects.create(
            user=user,
            membership_number=membership_number,
            role=role,
            status=MemberProfile.Status.ACTIVE,
            default_currency=self.fund.base_currency,
            date_joined_fund=date.today(),
        )
        return user

    def _csv_file(self, content=None, name="bank.csv"):
        content = content or (
            "Date,Description,Reference,Amount,Balance\n"
            "2026-06-14,Founder Member One contribution,FPF-002,100.00,100.00\n"
            "2026-06-14,Founder Member One contribution,FPF-002,100.00,100.00\n"
            "bad-date,Broken row,BAD,abc,100.00\n"
        )
        return SimpleUploadedFile(name, content.encode("utf-8"), content_type="text/csv")

    def _mapping(self):
        return {
            "transaction_date": "Date",
            "description": "Description",
            "reference": "Reference",
            "amount": "Amount",
            "balance": "Balance",
            "value_date": "",
            "currency": "",
        }

    def _import_lines(self, content=None):
        import_batch = create_bank_statement_import(
            bank_account=self.bank_account,
            import_file=self._csv_file(content),
            original_filename="bank.csv",
            imported_by=self.admin,
        )
        result = import_bank_csv_lines(import_batch, self._mapping(), actor=self.admin)
        import_batch.refresh_from_db()
        return import_batch, result["created_lines"]

    def test_bank_account_creation(self):
        self.assertEqual(self.bank_account.account_number_masked, "****9876")
        self.assertTrue(AuditLog.objects.filter(action="bank account created", object_id=str(self.bank_account.pk)).exists())

    def test_csv_import_creates_import_and_statement_lines(self):
        import_batch, lines = self._import_lines()
        self.assertIsInstance(import_batch, BankStatementImport)
        self.assertEqual(import_batch.total_rows, 3)
        self.assertEqual(import_batch.imported_rows, 2)
        self.assertEqual(len(lines), 2)
        self.assertEqual(BankStatementLine.objects.filter(import_batch=import_batch).count(), 2)

    def test_duplicate_detection_marks_duplicate_rows(self):
        import_batch, _ = self._import_lines()
        self.assertEqual(import_batch.duplicate_rows, 1)
        duplicate = BankStatementLine.objects.get(import_batch=import_batch, match_status=BankStatementLine.MatchStatus.DUPLICATE)
        self.assertIsNotNone(duplicate.duplicate_of)

    def test_invalid_rows_are_skipped_safely(self):
        import_batch, _ = self._import_lines()
        self.assertEqual(import_batch.skipped_rows, 1)
        self.assertFalse(BankStatementLine.objects.filter(description="Broken row").exists())

    def test_import_does_not_create_ledger_transactions_automatically(self):
        before = LedgerTransaction.objects.count()
        self._import_lines()
        self.assertEqual(LedgerTransaction.objects.count(), before)

    def test_bank_line_can_be_matched_to_existing_posted_ledger_transaction(self):
        ledger_transaction = create_contribution_transaction(
            fund=self.fund,
            member=self.member1,
            amount=Decimal("100.00"),
            transaction_date=date(2026, 6, 14),
            created_by=self.admin,
        )
        import_batch, _ = self._import_lines(
            "Date,Description,Reference,Amount,Balance\n"
            "2026-06-14,Existing ledger payment,FPF-002,100.00,100.00\n"
        )
        line = import_batch.lines.get()
        line = match_bank_line_to_ledger(line, ledger_transaction, self.admin)
        self.assertEqual(line.match_status, BankStatementLine.MatchStatus.MATCHED_TO_LEDGER)
        self.assertEqual(line.matched_ledger_transaction, ledger_transaction)

    def test_positive_bank_line_can_create_contribution_from_schedule(self):
        schedule, _ = generate_schedule_for_member(self.member1, self.fund, 2026, 6, self.admin)
        import_batch, _ = self._import_lines(
            "Date,Description,Reference,Amount,Balance\n"
            "2026-06-14,Schedule payment,FPF-002,100.00,100.00\n"
        )
        line = import_batch.lines.get()
        ledger_transaction, schedule, line = create_contribution_from_bank_line(line, schedule, self.admin)
        self.assertEqual(ledger_transaction.status, LedgerTransaction.Status.POSTED)
        self.assertTrue(UnitTransaction.objects.filter(ledger_transaction=ledger_transaction).exists())
        self.assertEqual(schedule.status, ContributionSchedule.Status.PAID)
        self.assertEqual(line.match_status, BankStatementLine.MatchStatus.MATCHED_TO_SCHEDULE)

    def test_partial_bank_contribution_recalculates_schedule(self):
        schedule, _ = generate_schedule_for_member(self.member2, self.fund, 2026, 6, self.admin)
        import_batch, _ = self._import_lines(
            "Date,Description,Reference,Amount,Balance\n"
            "2026-06-14,Partial schedule payment,FPF-003,40.00,40.00\n"
        )
        line = import_batch.lines.get()
        _, schedule, _ = create_contribution_from_bank_line(line, schedule, self.admin)
        self.assertEqual(schedule.status, ContributionSchedule.Status.PARTIAL)
        self.assertEqual(schedule.amount_outstanding, Decimal("60.00"))

    def test_bank_line_can_be_ignored_with_reason(self):
        import_batch, _ = self._import_lines(
            "Date,Description,Reference,Amount,Balance\n"
            "2026-06-14,Unrelated item,MISC,25.00,25.00\n"
        )
        line = ignore_bank_line(import_batch.lines.get(), self.admin, "Not a fund transaction")
        self.assertEqual(line.match_status, BankStatementLine.MatchStatus.IGNORED)

    def test_reconciliation_can_be_created_and_calculates_difference(self):
        create_contribution_transaction(
            fund=self.fund,
            member=self.member1,
            amount=Decimal("100.00"),
            transaction_date=date(2026, 6, 14),
            created_by=self.admin,
        )
        reconciliation = create_or_update_reconciliation(
            fund=self.fund,
            bank_account=self.bank_account,
            year=2026,
            month=6,
            actor=self.treasurer,
            closing_bank_balance=Decimal("120.00"),
        )
        self.assertEqual(reconciliation.system_cash_balance, Decimal("100.00"))
        self.assertEqual(reconciliation.difference, Decimal("20.00"))

    def test_reconciliation_requires_admin_override_for_non_zero_difference(self):
        reconciliation = create_or_update_reconciliation(
            fund=self.fund,
            bank_account=self.bank_account,
            year=2026,
            month=6,
            actor=self.treasurer,
            closing_bank_balance=Decimal("20.00"),
        )
        with self.assertRaises(ValidationError):
            mark_reconciliation_reconciled(reconciliation, self.treasurer)
        reconciled = mark_reconciliation_reconciled(reconciliation, self.admin, reason="Founder approved difference")
        self.assertEqual(reconciled.status, Reconciliation.Status.RECONCILED)

    def test_locked_reconciliation_cannot_be_edited(self):
        reconciliation = create_or_update_reconciliation(
            fund=self.fund,
            bank_account=self.bank_account,
            year=2026,
            month=6,
            actor=self.admin,
            closing_bank_balance=Decimal("0.00"),
        )
        reconciliation = lock_reconciliation(reconciliation, self.admin, "Reviewed and locked")
        reconciliation.notes = "Illegal edit"
        with self.assertRaises(ValidationError):
            reconciliation.save()

    def test_auditor_cannot_upload_match_ignore_or_reconcile(self):
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("bank_import_upload")).status_code, 403)
        import_batch, _ = self._import_lines(
            "Date,Description,Reference,Amount,Balance\n"
            "2026-06-14,Unrelated item,MISC,25.00,25.00\n"
        )
        line = import_batch.lines.get()
        self.assertEqual(self.client.get(reverse("bank_line_ignore", args=[line.pk])).status_code, 403)
        reconciliation = create_or_update_reconciliation(
            fund=self.fund,
            bank_account=self.bank_account,
            year=2026,
            month=6,
            actor=self.admin,
            closing_bank_balance=Decimal("0.00"),
        )
        self.assertEqual(self.client.get(reverse("reconciliation_mark_reconciled", args=[reconciliation.pk])).status_code, 403)

    def test_treasurer_can_upload_and_prepare_reconciliation(self):
        self.client.login(email=self.treasurer.email, password="Founders!2026")
        upload = self._csv_file(
            "Date,Description,Reference,Amount,Balance\n"
            "2026-06-14,Treasurer upload,REF,10.00,10.00\n",
            name="treasurer.csv",
        )
        response = self.client.post(
            reverse("bank_import_upload"),
            {"bank_account": self.bank_account.pk, "csv_file": upload, "notes": "Treasurer upload"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(BankStatementImport.objects.filter(original_filename="treasurer.csv").exists())
        response = self.client.post(
            reverse("reconciliation_create"),
            {
                "bank_account": self.bank_account.pk,
                "year": 2026,
                "month": 6,
                "opening_bank_balance": "0.00",
                "closing_bank_balance": "0.00",
                "notes": "Prepared",
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_member_cannot_access_bank_pages(self):
        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("bank_account_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("reconciliation_list")).status_code, 403)

    def test_audit_logs_created_for_import_match_ignore_and_reconciliation(self):
        schedule, _ = generate_schedule_for_member(self.member1, self.fund, 2026, 6, self.admin)
        import_batch, _ = self._import_lines(
            "Date,Description,Reference,Amount,Balance\n"
            "2026-06-14,Schedule payment,FPF-002,100.00,100.00\n"
            "2026-06-14,Unrelated item,MISC,25.00,125.00\n"
        )
        payment_line = import_batch.lines.get(description="Schedule payment")
        create_contribution_from_bank_line(payment_line, schedule, self.admin)
        ignore_bank_line(import_batch.lines.get(description="Unrelated item"), self.admin, "Ignore audit")
        reconciliation = create_or_update_reconciliation(
            fund=self.fund,
            bank_account=self.bank_account,
            year=2026,
            month=6,
            actor=self.admin,
            closing_bank_balance=Decimal("125.00"),
        )
        mark_reconciliation_reconciled(reconciliation, self.admin, reason="Audit override")
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("CSV uploaded", actions)
        self.assertIn("CSV imported", actions)
        self.assertIn("bank line matched to contribution schedule", actions)
        self.assertIn("bank line ignored", actions)
        self.assertIn("reconciliation created", actions)
