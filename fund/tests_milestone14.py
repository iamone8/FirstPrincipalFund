from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    BackupRecord,
    Fund,
    GovernanceDecision,
    InvestmentAsset,
    InvestmentDecision,
    InvestmentHolding,
    InvestmentMonthlySnapshot,
    InvestmentPolicySetting,
    InvestmentTransaction,
    InvestmentValuation,
    LedgerTransaction,
    MonthlyValuation,
)
from fund.services import (
    approve_investment_transaction,
    approve_investment_valuation,
    calculate_portfolio_value,
    close_month,
    create_investment_asset,
    create_investment_transaction,
    create_investment_valuation,
    get_investment_policy,
    post_investment_transaction,
    prepare_monthly_valuation,
    reconcile_investment_holdings,
    reject_investment_valuation,
    reverse_investment_transaction,
    review_investment_transaction,
    review_investment_valuation,
)


class Milestone14InvestmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_milestone7_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.member2 = cls.User.objects.get(email="founder.member2@firstprincipalfund.local")
        cls.treasurer = cls._create_profile_user("treasurer.m14@firstprincipalfund.local", "Treasurer", "FPF-M14-T")
        cls.auditor = cls._create_profile_user("auditor.m14@firstprincipalfund.local", "Auditor", "FPF-M14-A")
        BackupRecord.objects.create(
            backup_reference="BACKUP-M14-TEST",
            backup_type=BackupRecord.BackupType.DATABASE,
            status=BackupRecord.Status.COMPLETED,
            storage_location="test",
            filename="backup-m14-test.json",
            created_by=cls.admin,
        )

    @classmethod
    def _create_profile_user(cls, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = cls.User.objects.create_user(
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
            default_currency=cls.fund.base_currency,
            date_joined_fund=date.today(),
        )
        return user

    def _evidence(self, label="M14 evidence"):
        return ContentFile(f"{label}\n".encode("utf-8"), name=f"{label.lower().replace(' ', '-')}.txt")

    def _governance_decision(self):
        return GovernanceDecision.objects.create(
            title="Milestone 14 investment authority",
            decision_type=GovernanceDecision.DecisionType.FINANCIAL_DECISION,
            status=GovernanceDecision.Status.APPROVED,
            description="Approve an investment test action.",
            proposed_by=self.admin,
            decision_date=date.today(),
            approved_by=self.admin,
            voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
        )

    def _asset(self, name="M14 Test Asset", risk=InvestmentAsset.RiskRating.LOW):
        return create_investment_asset(
            fund=self.fund,
            name=name,
            asset_type=InvestmentAsset.AssetType.FUND,
            status=InvestmentAsset.Status.ACTIVE,
            currency=self.fund.base_currency,
            country="GB",
            institution_or_broker="Manual Test",
            identifier=name.upper().replace(" ", "-"),
            risk_rating=risk,
            liquidity_profile=InvestmentAsset.LiquidityProfile.MEDIUM_TERM,
            acquisition_date=date.today(),
            description="Test asset",
            notes="Created in tests",
            linked_governance_decision=self._governance_decision() if risk in {InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL} else None,
            created_by=self.admin,
        )

    def _transaction(self, asset=None, label="M14 buy", transaction_type=InvestmentTransaction.TransactionType.BUY, quantity=Decimal("10.000000"), amount=Decimal("1000.00"), evidence=True):
        asset = asset or self._asset()
        return create_investment_transaction(
            asset,
            self.treasurer,
            {
                "transaction_type": transaction_type,
                "transaction_date": date.today(),
                "units_or_quantity": quantity,
                "unit_price": Decimal("100.000000") if quantity else None,
                "gross_amount": amount,
                "fees": Decimal("0.00"),
                "net_amount": amount,
                "currency": self.fund.base_currency,
                "base_currency_amount": amount,
                "evidence_file": self._evidence(label) if evidence else None,
                "notes": label,
            },
        )

    def _posted_buy(self, asset=None, label="M14 posted buy", quantity=Decimal("10.000000"), amount=Decimal("1000.00")):
        transaction = self._transaction(asset=asset, label=label, quantity=quantity, amount=amount)
        transaction = review_investment_transaction(transaction, self.treasurer, notes="Treasurer reviewed.")
        transaction = approve_investment_transaction(transaction, self.admin, reason="Founder Admin approved.")
        return post_investment_transaction(transaction, self.treasurer, reason="Treasurer posted after approval.")

    def _valuation(self, asset, label="M14 valuation", value=Decimal("1200.00"), target="draft", valuation_date=None):
        valuation = create_investment_valuation(
            asset,
            self.treasurer,
            {
                "valuation_date": valuation_date or date.today(),
                "valuation_type": InvestmentValuation.ValuationType.MARKET_QUOTE,
                "quantity": Decimal("10.000000"),
                "price_per_unit": Decimal("120.000000"),
                "gross_value": value,
                "currency": self.fund.base_currency,
                "base_currency_value": value,
                "valuation_source": "Test evidence",
                "evidence_file": self._evidence(label),
                "confidence_level": InvestmentValuation.ConfidenceLevel.HIGH,
                "valuation_notes": label,
            },
        )
        if target in {"reviewed", "approved"}:
            valuation = review_investment_valuation(valuation, self.treasurer, notes="Treasurer reviewed valuation.")
        if target == "approved":
            valuation = approve_investment_valuation(valuation, self.admin, reason="Founder Admin approved valuation.")
        return valuation

    def test_asset_creation_requires_permission_and_does_not_mutate_ledger(self):
        before = LedgerTransaction.objects.count()
        asset = self._asset("M14 Permission Asset")

        self.assertEqual(asset.status, InvestmentAsset.Status.ACTIVE)
        self.assertEqual(LedgerTransaction.objects.count(), before)
        with self.assertRaises(PermissionDenied):
            create_investment_asset(
                fund=self.fund,
                name="Member cannot create",
                asset_type=InvestmentAsset.AssetType.FUND,
                currency=self.fund.base_currency,
                created_by=self.member,
            )

    def test_high_risk_asset_requires_governance_decision(self):
        with self.assertRaises(ValidationError):
            create_investment_asset(
                fund=self.fund,
                name="M14 High Risk Without Decision",
                asset_type=InvestmentAsset.AssetType.CRYPTO,
                currency=self.fund.base_currency,
                risk_rating=InvestmentAsset.RiskRating.HIGH,
                created_by=self.admin,
            )

        asset = self._asset("M14 High Risk With Decision", risk=InvestmentAsset.RiskRating.HIGH)
        self.assertEqual(asset.risk_rating, InvestmentAsset.RiskRating.HIGH)

    def test_draft_transaction_does_not_mutate_ledger_or_holding(self):
        asset = self._asset("M14 Draft Transaction Asset")
        before_ledger = LedgerTransaction.objects.count()
        transaction = self._transaction(asset=asset, label="M14 draft no mutation", evidence=False)

        self.assertEqual(transaction.status, InvestmentTransaction.Status.DRAFT)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertFalse(InvestmentHolding.objects.filter(asset=asset).exists())

    def test_posted_buy_uses_immutable_ledger_and_updates_holding(self):
        asset = self._asset("M14 Posted Buy Asset")
        transaction = self._posted_buy(asset=asset)
        holding = InvestmentHolding.objects.get(asset=asset)

        self.assertEqual(transaction.status, InvestmentTransaction.Status.POSTED)
        self.assertEqual(transaction.linked_ledger_transaction.status, LedgerTransaction.Status.POSTED)
        self.assertEqual(transaction.linked_ledger_transaction.transaction_type, LedgerTransaction.TransactionType.INVESTMENT_PURCHASE)
        self.assertEqual(holding.quantity, Decimal("10.000000"))
        self.assertEqual(holding.total_cost, Decimal("1000.00"))

        transaction.gross_amount = Decimal("999.00")
        with self.assertRaises(ValidationError):
            transaction.save()

    def test_sell_reduces_holding_and_cannot_exceed_quantity(self):
        asset = self._asset("M14 Sell Asset")
        self._posted_buy(asset=asset, quantity=Decimal("10.000000"), amount=Decimal("1000.00"))
        sale = self._transaction(
            asset=asset,
            label="M14 sell",
            transaction_type=InvestmentTransaction.TransactionType.SELL,
            quantity=Decimal("4.000000"),
            amount=Decimal("450.00"),
        )
        sale = review_investment_transaction(sale, self.treasurer)
        sale = approve_investment_transaction(sale, self.admin, "Approve sale.")
        sale = post_investment_transaction(sale, self.treasurer, "Post sale.")
        holding = InvestmentHolding.objects.get(asset=asset)

        self.assertEqual(sale.linked_ledger_transaction.transaction_type, LedgerTransaction.TransactionType.INVESTMENT_SALE)
        self.assertEqual(holding.quantity, Decimal("6.000000"))

        oversized = self._transaction(
            asset=asset,
            label="M14 oversized sale",
            transaction_type=InvestmentTransaction.TransactionType.SELL,
            quantity=Decimal("99.000000"),
            amount=Decimal("100.00"),
        )
        oversized = review_investment_transaction(oversized, self.treasurer)
        oversized = approve_investment_transaction(oversized, self.admin, "Approve oversized sale.")
        with self.assertRaises(ValidationError):
            post_investment_transaction(oversized, self.treasurer, "Cannot post oversized sale.")

    def test_reversal_creates_correction_and_restores_holding(self):
        asset = self._asset("M14 Reversal Asset")
        transaction = self._posted_buy(asset=asset, quantity=Decimal("5.000000"), amount=Decimal("500.00"))
        holding_after_post = InvestmentHolding.objects.get(asset=asset)

        reversed_transaction = reverse_investment_transaction(transaction, self.admin, "Correct investment posting.", governance_decision=self._governance_decision())
        holding_after_reversal = InvestmentHolding.objects.get(asset=asset)
        reversed_transaction.linked_ledger_transaction.refresh_from_db()

        self.assertEqual(reversed_transaction.status, InvestmentTransaction.Status.REVERSED)
        self.assertIsNotNone(reversed_transaction.linked_reversal_transaction)
        self.assertEqual(reversed_transaction.linked_ledger_transaction.status, LedgerTransaction.Status.REVERSED)
        self.assertEqual(holding_after_reversal.quantity, holding_after_post.quantity - Decimal("5.000000"))
        with self.assertRaises(PermissionDenied):
            reverse_investment_transaction(reversed_transaction, self.treasurer, "Treasurer cannot reverse.")

    def test_valuation_approval_updates_holding_and_supersedes_prior_valuation(self):
        asset = self._asset("M14 Valuation Asset")
        self._posted_buy(asset=asset, quantity=Decimal("10.000000"), amount=Decimal("1000.00"))
        draft = self._valuation(asset, "M14 draft valuation", value=Decimal("1200.00"), target="draft")
        holding = InvestmentHolding.objects.get(asset=asset)

        self.assertEqual(holding.current_value, Decimal("1000.00"))
        draft = review_investment_valuation(draft, self.treasurer)
        first = approve_investment_valuation(draft, self.admin, "Approve first valuation.")
        holding.refresh_from_db()
        self.assertEqual(holding.current_value, Decimal("1200.00"))

        second = self._valuation(asset, "M14 second valuation", value=Decimal("1300.00"), target="approved")
        first.refresh_from_db()
        self.assertEqual(second.status, InvestmentValuation.Status.APPROVED)
        self.assertEqual(first.status, InvestmentValuation.Status.SUPERSEDED)

    def test_rejected_valuation_does_not_update_holding(self):
        asset = self._asset("M14 Rejected Valuation Asset")
        self._posted_buy(asset=asset, quantity=Decimal("10.000000"), amount=Decimal("1000.00"))
        valuation = self._valuation(asset, "M14 reject valuation", value=Decimal("1500.00"), target="reviewed")
        rejected = reject_investment_valuation(valuation, self.admin, "Evidence was insufficient.")
        holding = InvestmentHolding.objects.get(asset=asset)

        self.assertEqual(rejected.status, InvestmentValuation.Status.REJECTED)
        self.assertEqual(holding.current_value, Decimal("1000.00"))

    def test_monthly_close_uses_approved_investment_snapshot_and_does_not_rewrite_it(self):
        asset = self._asset("M14 Monthly Snapshot Asset")
        self._posted_buy(asset=asset, quantity=Decimal("10.000000"), amount=Decimal("1000.00"))
        self._valuation(asset, "M14 January valuation", value=Decimal("1250.00"), target="approved", valuation_date=date(2030, 1, 10))

        valuation = prepare_monthly_valuation(self.fund, 2030, 1, self.treasurer)
        closed = close_month(valuation, self.admin, reason="Override non-investment demo checklist warnings.", override=True)
        snapshot = InvestmentMonthlySnapshot.objects.get(monthly_valuation=closed, asset=asset)

        self.assertEqual(closed.investment_portfolio_value, Decimal("1250.00"))
        self.assertEqual(snapshot.base_currency_value, Decimal("1250.00"))

        self._valuation(asset, "M14 later valuation", value=Decimal("1400.00"), target="approved", valuation_date=date(2030, 2, 1))
        snapshot.refresh_from_db()
        closed.refresh_from_db()
        self.assertEqual(snapshot.base_currency_value, Decimal("1250.00"))
        self.assertEqual(closed.investment_portfolio_value, Decimal("1250.00"))

    def test_evidence_downloads_are_protected_and_auditor_is_read_only(self):
        asset = self._asset("M14 Evidence Asset")
        transaction = self._posted_buy(asset=asset)

        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("investment_dashboard")).status_code, 302)
        self.assertEqual(self.client.get(reverse("my_investments")).status_code, 200)
        self.assertEqual(self.client.get(reverse("investment_transaction_evidence_download", args=[transaction.pk])).status_code, 403)
        self.client.logout()

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("investment_transaction_detail", args=[transaction.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("investment_transaction_review", args=[transaction.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("investment_transaction_evidence_download", args=[transaction.pk])).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="investment transaction evidence downloaded").exists())

    def test_policy_is_founder_admin_only(self):
        policy = get_investment_policy(self.fund)
        self.assertIsInstance(policy, InvestmentPolicySetting)

        self.client.login(email=self.treasurer.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("investment_policy")).status_code, 403)
        self.client.logout()

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("investment_policy")).status_code, 200)

    def test_reports_and_reconciliation_command(self):
        asset = self._asset("M14 Reports Asset")
        self._posted_buy(asset=asset)
        self._valuation(asset, "M14 report valuation", value=Decimal("1100.00"), target="approved")

        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("investment_reports"), {"report": "transactions", "format": "csv"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("investment-transactions-report", response["Content-Disposition"])
        self.assertEqual(reconcile_investment_holdings(), [])

        output = StringIO()
        call_command("reconcile_investment_holdings", stdout=output)
        self.assertIn("reconciliation passed", output.getvalue().lower())
        self.assertTrue(AuditLog.objects.filter(action="investment report exported").exists())

    def test_seed_milestone14_demo_is_idempotent(self):
        output = StringIO()
        call_command("seed_milestone14_demo", stdout=output)
        first_count = InvestmentAsset.objects.filter(name__startswith="Milestone 14 Demo").count()
        call_command("seed_milestone14_demo", stdout=StringIO())
        second_count = InvestmentAsset.objects.filter(name__startswith="Milestone 14 Demo").count()

        self.assertEqual(first_count, second_count)
        self.assertIn("Seeded Milestone 14 investment demo data", output.getvalue())

    def test_investment_decisions_are_immutable(self):
        asset = self._asset("M14 Decision Asset")
        decision = asset.decisions.get(decision_type=InvestmentDecision.DecisionType.ASSET_CREATED)

        decision.notes = "Try to mutate immutable decision."
        with self.assertRaises(ValidationError):
            decision.save()
        with self.assertRaises(ValidationError):
            decision.delete()

    def test_calculate_portfolio_value_uses_latest_approved_valuation(self):
        asset = self._asset("M14 Portfolio Value Asset")
        self._posted_buy(asset=asset, quantity=Decimal("10.000000"), amount=Decimal("1000.00"))
        self.assertEqual(calculate_portfolio_value(self.fund), Decimal("1000.00"))

        self._valuation(asset, "M14 portfolio value valuation", value=Decimal("1234.00"), target="approved")
        self.assertEqual(calculate_portfolio_value(self.fund), Decimal("1234.00"))
