from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import AuditLog, Currency, Fund, LedgerTransaction, MemberAccount, UnitTransaction
from fund.services import (
    calculate_current_unit_price,
    create_contribution_transaction,
    create_draft_transaction,
    post_transaction,
    reverse_transaction,
)


class Milestone2AccountingTests(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.fund = Fund.objects.get(name="First Principal Fund")
        self.gbp = Currency.objects.get(code="GBP")
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        self.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        self.treasurer = self._create_profile_user("treasurer@firstprincipalfund.local", "Treasurer", "FPF-T01")
        self.auditor = self._create_profile_user("auditor@firstprincipalfund.local", "Auditor", "FPF-A01")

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
            default_currency=self.gbp,
            date_joined_fund=date.today(),
        )
        return user

    def _draft_transaction(self, transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION, member=None):
        member = member if member is not None else self.member1
        direction = LedgerTransaction.Direction.INFLOW
        if transaction_type in {LedgerTransaction.TransactionType.EXPENSE, LedgerTransaction.TransactionType.BANK_FEE}:
            direction = LedgerTransaction.Direction.OUTFLOW
            member = None
        return create_draft_transaction(
            fund=self.fund,
            member=member,
            transaction_type=transaction_type,
            transaction_date=date.today(),
            description="Test transaction",
            original_amount=Decimal("100.00"),
            original_currency=self.gbp,
            base_amount=Decimal("100.00"),
            base_currency=self.gbp,
            direction=direction,
            created_by=self.admin,
            notes="Adjustment reason" if transaction_type == LedgerTransaction.TransactionType.ADJUSTMENT else "",
        )

    def test_member_account_creation(self):
        self.assertEqual(MemberAccount.objects.filter(fund=self.fund).count(), 3)
        account = MemberAccount.objects.get(member=self.member1, fund=self.fund)
        self.assertEqual(account.total_units, Decimal("0.000000"))

    def test_ledger_transaction_creation(self):
        ledger_transaction = self._draft_transaction()
        self.assertEqual(ledger_transaction.status, LedgerTransaction.Status.DRAFT)
        self.assertEqual(ledger_transaction.base_amount, Decimal("100.00"))
        self.assertTrue(AuditLog.objects.filter(action="ledger transaction created", object_id=str(ledger_transaction.pk)).exists())

    def test_draft_transaction_can_be_edited(self):
        ledger_transaction = self._draft_transaction()
        ledger_transaction.description = "Edited while draft"
        ledger_transaction.save()
        ledger_transaction.refresh_from_db()
        self.assertEqual(ledger_transaction.description, "Edited while draft")

    def test_posted_transaction_cannot_be_edited(self):
        ledger_transaction = post_transaction(self._draft_transaction(), approved_by=self.admin)
        ledger_transaction.description = "Illegal edit"
        with self.assertRaises(ValidationError):
            ledger_transaction.save()

    def test_posted_transaction_cannot_be_deleted(self):
        ledger_transaction = post_transaction(self._draft_transaction(), approved_by=self.admin)
        with self.assertRaises(ValidationError):
            ledger_transaction.delete()

    def test_reversal_creates_linked_reversing_transaction(self):
        ledger_transaction = post_transaction(self._draft_transaction(), approved_by=self.admin)
        reversal = reverse_transaction(ledger_transaction, reversed_by=self.admin, reason="Correction test")
        ledger_transaction.refresh_from_db()
        self.assertEqual(ledger_transaction.status, LedgerTransaction.Status.REVERSED)
        self.assertEqual(reversal.reversal_of, ledger_transaction)
        self.assertEqual(reversal.direction, LedgerTransaction.Direction.OUTFLOW)

    def test_contribution_creates_posted_ledger_transaction(self):
        ledger_transaction = create_contribution_transaction(
            fund=self.fund,
            member=self.member1,
            amount=Decimal("100.00"),
            transaction_date=date.today(),
            created_by=self.admin,
        )
        self.assertEqual(ledger_transaction.status, LedgerTransaction.Status.POSTED)
        self.assertEqual(ledger_transaction.transaction_type, LedgerTransaction.TransactionType.CONTRIBUTION)

    def test_contribution_creates_unit_transaction(self):
        ledger_transaction = create_contribution_transaction(
            fund=self.fund,
            member=self.member1,
            amount=Decimal("100.00"),
            transaction_date=date.today(),
            created_by=self.admin,
        )
        unit_transaction = UnitTransaction.objects.get(ledger_transaction=ledger_transaction)
        self.assertEqual(unit_transaction.unit_price, Decimal("1.000000"))
        self.assertEqual(unit_transaction.units, Decimal("100.000000"))

    def test_initial_unit_price_is_one(self):
        self.assertEqual(calculate_current_unit_price(self.fund), Decimal("1.000000"))

    def test_unit_price_calculation_uses_decimal(self):
        create_contribution_transaction(
            fund=self.fund,
            member=self.member1,
            amount=Decimal("100.00"),
            transaction_date=date.today(),
            created_by=self.admin,
        )
        expense = self._draft_transaction(transaction_type=LedgerTransaction.TransactionType.EXPENSE, member=None)
        post_transaction(expense, approved_by=self.admin)
        unit_price = calculate_current_unit_price(self.fund)
        self.assertIsInstance(unit_price, Decimal)
        self.assertEqual(unit_price, Decimal("0.000000"))

    def test_member_cannot_view_another_members_transactions(self):
        ledger_transaction = create_contribution_transaction(
            fund=self.fund,
            member=self.member1,
            amount=Decimal("100.00"),
            transaction_date=date.today(),
            created_by=self.admin,
        )
        self.client.login(email=self.member2.user.email, password="Founders!2026")
        response = self.client.get(reverse("ledger_detail", args=[ledger_transaction.pk]))
        self.assertEqual(response.status_code, 403)

    def test_auditor_cannot_post_or_reverse_transactions(self):
        draft = self._draft_transaction()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        response = self.client.post(reverse("ledger_post", args=[draft.pk]))
        self.assertEqual(response.status_code, 302)
        draft.refresh_from_db()
        self.assertEqual(draft.status, LedgerTransaction.Status.DRAFT)

        posted = post_transaction(draft, approved_by=self.admin)
        response = self.client.get(reverse("ledger_reverse", args=[posted.pk]))
        self.assertEqual(response.status_code, 403)

    def test_treasurer_can_create_and_post_allowed_transactions(self):
        expense = create_draft_transaction(
            fund=self.fund,
            member=None,
            transaction_type=LedgerTransaction.TransactionType.EXPENSE,
            transaction_date=date.today(),
            description="Treasurer expense",
            original_amount=Decimal("25.00"),
            original_currency=self.gbp,
            base_amount=Decimal("25.00"),
            base_currency=self.gbp,
            direction=LedgerTransaction.Direction.OUTFLOW,
            created_by=self.treasurer,
        )
        posted = post_transaction(expense, approved_by=self.treasurer)
        self.assertEqual(posted.status, LedgerTransaction.Status.POSTED)

    def test_audit_log_created_for_posting_and_reversal(self):
        ledger_transaction = post_transaction(self._draft_transaction(), approved_by=self.admin)
        reverse_transaction(ledger_transaction, reversed_by=self.admin, reason="Audit reversal")
        self.assertTrue(AuditLog.objects.filter(action="ledger transaction posted").exists())
        self.assertTrue(AuditLog.objects.filter(action="ledger transaction reversed").exists())
