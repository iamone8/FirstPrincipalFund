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
    ContributionSchedule,
    Fund,
    MemberMonthlySnapshot,
    MonthCloseChecklist,
    MonthlyValuation,
)
from fund.services import (
    calculate_current_nav,
    close_month,
    create_bank_account,
    create_bank_statement_import,
    create_or_update_reconciliation,
    generate_monthly_contribution_schedules,
    import_bank_csv_lines,
    mark_checklist_items_reviewed,
    mark_month_ready_for_review,
    mark_reconciliation_reconciled,
    match_bank_line_to_ledger,
    prepare_monthly_valuation,
    record_contribution_from_schedule,
    reopen_month,
)


class Milestone5MonthCloseTests(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        self.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        self.treasurer = self._create_profile_user("treasurer.m5@firstprincipalfund.local", "Treasurer", "FPF-M5-T")
        self.auditor = self._create_profile_user("auditor.m5@firstprincipalfund.local", "Auditor", "FPF-M5-A")
        self.bank_account = create_bank_account(
            fund=self.fund,
            account_name="M5 Operating Account",
            bank_name="Demo Bank",
            account_type=BankAccount.AccountType.CURRENT,
            account_number_masked="****5555",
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

    def _csv_file(self, content):
        return SimpleUploadedFile("close-bank.csv", content.encode("utf-8"), content_type="text/csv")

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

    def _import_single_matched_line(self, ledger_transaction):
        csv_content = (
            "Date,Description,Reference,Amount,Balance\n"
            f"2026-06-14,Matched contribution,{ledger_transaction.transaction_reference},100.00,100.00\n"
        )
        import_batch = create_bank_statement_import(
            bank_account=self.bank_account,
            import_file=self._csv_file(csv_content),
            original_filename="close-bank.csv",
            imported_by=self.admin,
        )
        import_bank_csv_lines(import_batch, self._mapping(), actor=self.admin)
        line = import_batch.lines.get()
        match_bank_line_to_ledger(line, ledger_transaction, self.admin)
        return import_batch

    def _prepare_clean_month(self):
        result = generate_monthly_contribution_schedules(self.fund, 2026, 6, self.admin)
        ledger_transactions = []
        for schedule in result["created"] + result["existing"]:
            ledger_transaction, _ = record_contribution_from_schedule(
                schedule,
                amount=Decimal("100.00"),
                transaction_date=date(2026, 6, 14),
                actor=self.admin,
            )
            ledger_transactions.append(ledger_transaction)
        self._import_single_matched_line(ledger_transactions[0])
        reconciliation = create_or_update_reconciliation(
            fund=self.fund,
            bank_account=self.bank_account,
            year=2026,
            month=6,
            actor=self.admin,
            opening_bank_balance=Decimal("0.00"),
            closing_bank_balance=calculate_current_nav(self.fund),
        )
        mark_reconciliation_reconciled(reconciliation, self.admin)
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        mark_checklist_items_reviewed(
            valuation,
            self.admin,
            ledger_reviewed=True,
            audit_log_reviewed=True,
            notes="Reviewed in test",
        )
        valuation.refresh_from_db()
        return valuation

    def test_monthly_valuation_creation(self):
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        self.assertEqual(valuation.close_status, MonthlyValuation.CloseStatus.DRAFT)
        self.assertTrue(MonthCloseChecklist.objects.filter(monthly_valuation=valuation).exists())

    def test_only_one_active_valuation_per_fund_month(self):
        first = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        second = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(MonthlyValuation.objects.filter(fund=self.fund, year=2026, month=6).count(), 1)

    def test_prepare_monthly_valuation_calculates_nav_from_posted_ledger(self):
        schedule, _ = generate_monthly_contribution_schedules(self.fund, 2026, 6, self.admin)["created"][0], True
        record_contribution_from_schedule(schedule, amount=Decimal("100.00"), transaction_date=date(2026, 6, 14), actor=self.admin)
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        self.assertEqual(valuation.total_contributions, Decimal("100.00"))
        self.assertEqual(valuation.closing_nav, Decimal("100.00"))

    def test_unit_price_uses_decimal_and_defaults_to_one_when_no_units(self):
        valuation = prepare_monthly_valuation(self.fund, 2026, 7, self.admin)
        self.assertIsInstance(valuation.closing_unit_price, Decimal)
        self.assertEqual(valuation.closing_unit_price, Decimal("1.000000"))

    def test_member_snapshots_are_generated_correctly(self):
        valuation = self._prepare_clean_month()
        snapshot = MemberMonthlySnapshot.objects.get(monthly_valuation=valuation, member=self.member1)
        self.assertEqual(snapshot.unit_price, valuation.closing_unit_price)
        self.assertEqual(snapshot.closing_value, Decimal(snapshot.closing_units * snapshot.unit_price).quantize(Decimal("0.01")))

    def test_checklist_detects_missing_reconciliation(self):
        generate_monthly_contribution_schedules(self.fund, 2026, 6, self.admin)
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        self.assertFalse(valuation.checklist.reconciliation_exists)
        self.assertFalse(valuation.checklist.reconciliation_reconciled)

    def test_checklist_detects_unmatched_bank_lines(self):
        import_batch = create_bank_statement_import(
            bank_account=self.bank_account,
            import_file=self._csv_file("Date,Description,Reference,Amount,Balance\n2026-06-14,Unmatched,REF,10.00,10.00\n"),
            original_filename="unmatched.csv",
            imported_by=self.admin,
        )
        import_bank_csv_lines(import_batch, self._mapping(), actor=self.admin)
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        self.assertFalse(valuation.checklist.no_unmatched_bank_lines)

    def test_checklist_detects_pending_contribution_schedules(self):
        generate_monthly_contribution_schedules(self.fund, 2026, 6, self.admin)
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        self.assertFalse(valuation.checklist.no_pending_contribution_schedules)

    def test_clean_month_can_be_marked_ready_for_review_and_closed(self):
        valuation = self._prepare_clean_month()
        valuation = mark_month_ready_for_review(valuation, self.treasurer)
        self.assertEqual(valuation.close_status, MonthlyValuation.CloseStatus.READY_FOR_REVIEW)
        valuation = close_month(valuation, self.admin, reason="Clean close")
        self.assertEqual(valuation.close_status, MonthlyValuation.CloseStatus.CLOSED)
        self.assertIsNotNone(valuation.closed_at)

    def test_failed_checklist_cannot_be_closed_by_treasurer(self):
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        with self.assertRaises(PermissionDenied):
            close_month(valuation, self.treasurer, reason="Try close")

    def test_founder_admin_can_close_with_override_and_reason(self):
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        with self.assertRaises(ValidationError):
            close_month(valuation, self.admin, override=True)
        valuation = close_month(valuation, self.admin, override=True, reason="Known missing reconciliation")
        self.assertEqual(valuation.close_status, MonthlyValuation.CloseStatus.CLOSED)

    def test_closed_month_cannot_be_closed_again(self):
        valuation = close_month(self._prepare_clean_month(), self.admin, reason="Close once")
        with self.assertRaises(ValidationError):
            close_month(valuation, self.admin, reason="Close twice")

    def test_closed_month_can_be_reopened_only_by_founder_admin_with_reason(self):
        valuation = close_month(self._prepare_clean_month(), self.admin, reason="Close")
        with self.assertRaises(PermissionDenied):
            reopen_month(valuation, self.treasurer, "Treasurer reopen")
        with self.assertRaises(ValidationError):
            reopen_month(valuation, self.admin, "")
        reopened = reopen_month(valuation, self.admin, "Correction required")
        self.assertEqual(reopened.close_status, MonthlyValuation.CloseStatus.REOPENED)

    def test_member_can_view_own_closed_snapshot_only(self):
        valuation = close_month(self._prepare_clean_month(), self.admin, reason="Close")
        own_snapshot = MemberMonthlySnapshot.objects.get(monthly_valuation=valuation, member=self.member1)
        other_snapshot = MemberMonthlySnapshot.objects.get(monthly_valuation=valuation, member=self.member2)
        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("member_snapshot_detail", args=[own_snapshot.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("member_snapshot_detail", args=[other_snapshot.pk])).status_code, 403)

    def test_auditor_cannot_close_reopen_or_cancel(self):
        valuation = self._prepare_clean_month()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("monthly_close_close", args=[valuation.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("monthly_close_reopen", args=[valuation.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("monthly_close_cancel", args=[valuation.pk])).status_code, 403)

    def test_audit_logs_created_for_prepare_refresh_close_override_and_reopen(self):
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        close_month(valuation, self.admin, override=True, reason="Audit override")
        valuation.refresh_from_db()
        reopen_month(valuation, self.admin, "Audit reopen")
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("monthly valuation created", actions)
        self.assertIn("monthly valuation refreshed", actions)
        self.assertIn("member snapshots generated", actions)
        self.assertIn("checklist generated/refreshed", actions)
        self.assertIn("month closed with override", actions)
        self.assertIn("month reopened", actions)
