from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command, CommandError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    BackupRecord,
    Fund,
    GovernanceDecision,
    InvestmentAsset,
    InvestmentHolding,
    InvestmentPolicyException,
    InvestmentRiskCheck,
    InvestmentRiskPolicy,
    InvestmentRiskReview,
    InvestmentTransaction,
    InvestmentValuation,
    LedgerTransaction,
    MonthlyValuation,
)
from fund.services import (
    accept_investment_risk_exception,
    activate_investment_risk_policy,
    approve_investment_policy_exception,
    approve_investment_transaction,
    approve_investment_valuation,
    calculate_high_risk_exposure,
    calculate_investment_allocation,
    close_month,
    create_investment_asset,
    create_investment_transaction,
    create_investment_valuation,
    create_or_update_investment_risk_check,
    expire_investment_policy_exceptions,
    get_active_investment_risk_policy,
    investment_reference,
    post_investment_transaction,
    prepare_monthly_valuation,
    reject_investment_policy_exception,
    request_investment_policy_exception,
    resolve_investment_risk_check,
    review_investment_transaction,
    review_investment_valuation,
    run_investment_risk_review,
)


class Milestone15InvestmentRiskTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_milestone7_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.treasurer = cls._create_profile_user("treasurer.m15@firstprincipalfund.local", "Treasurer", "FPF-M15-T")
        cls.auditor = cls._create_profile_user("auditor.m15@firstprincipalfund.local", "Auditor", "FPF-M15-A")
        BackupRecord.objects.create(
            backup_reference="BACKUP-M15-TEST",
            backup_type=BackupRecord.BackupType.DATABASE,
            status=BackupRecord.Status.COMPLETED,
            storage_location="test",
            filename="backup-m15-test.json",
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

    def _evidence(self, label="M15 evidence"):
        return ContentFile(f"{label}\n".encode("utf-8"), name=f"{label.lower().replace(' ', '-')}.txt")

    def _governance_decision(self, title="M15 governance decision"):
        return GovernanceDecision.objects.create(
            title=title,
            decision_type=GovernanceDecision.DecisionType.FINANCIAL_DECISION,
            status=GovernanceDecision.Status.APPROVED,
            description="Approve an investment risk test action.",
            proposed_by=self.admin,
            decision_date=date.today(),
            approved_by=self.admin,
            voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
        )

    def _asset(self, name="M15 Test Asset", risk=InvestmentAsset.RiskRating.LOW, asset_type=InvestmentAsset.AssetType.FUND, liquidity=InvestmentAsset.LiquidityProfile.MEDIUM_TERM):
        return create_investment_asset(
            fund=self.fund,
            name=name,
            asset_type=asset_type,
            status=InvestmentAsset.Status.ACTIVE,
            currency=self.fund.base_currency,
            risk_rating=risk,
            liquidity_profile=liquidity,
            linked_governance_decision=self._governance_decision(f"{name} authority") if risk in {InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL} else None,
            created_by=self.admin,
        )

    def _transaction(self, asset=None, label="M15 buy", amount=Decimal("1000.00"), evidence=True):
        asset = asset or self._asset()
        return create_investment_transaction(
            asset,
            self.treasurer,
            {
                "transaction_type": InvestmentTransaction.TransactionType.BUY,
                "transaction_date": date.today(),
                "units_or_quantity": Decimal("10.000000"),
                "unit_price": Decimal("100.000000"),
                "gross_amount": amount,
                "fees": Decimal("0.00"),
                "net_amount": amount,
                "currency": self.fund.base_currency,
                "base_currency_amount": amount,
                "evidence_file": self._evidence(label) if evidence else None,
                "notes": label,
            },
        )

    def _posted_buy(self, asset=None, label="M15 posted buy", amount=Decimal("1000.00")):
        transaction = self._transaction(asset=asset, label=label, amount=amount)
        transaction = review_investment_transaction(transaction, self.treasurer, notes="Treasurer reviewed.")
        transaction = approve_investment_transaction(transaction, self.admin, reason="Founder Admin approved.")
        return post_investment_transaction(transaction, self.treasurer, reason="Treasurer posted.")

    def _approved_valuation(self, asset, label="M15 valuation", value=Decimal("1000.00"), valuation_date=None):
        valuation = create_investment_valuation(
            asset,
            self.treasurer,
            {
                "valuation_date": valuation_date or date.today(),
                "valuation_type": InvestmentValuation.ValuationType.MARKET_QUOTE,
                "quantity": Decimal("10.000000"),
                "price_per_unit": Decimal("100.000000"),
                "gross_value": value,
                "currency": self.fund.base_currency,
                "base_currency_value": value,
                "valuation_source": "Test evidence",
                "evidence_file": self._evidence(label),
                "confidence_level": InvestmentValuation.ConfidenceLevel.HIGH,
                "valuation_notes": label,
            },
        )
        valuation = review_investment_valuation(valuation, self.treasurer, notes="Treasurer reviewed valuation.")
        return approve_investment_valuation(valuation, self.admin, reason="Founder Admin approved valuation.")

    def test_only_one_active_risk_policy_and_activation_is_audited(self):
        first = get_active_investment_risk_policy(self.fund)
        second = InvestmentRiskPolicy.objects.create(
            fund=self.fund,
            policy_reference=investment_reference("FPF-INV-RISK-POL"),
            status=InvestmentRiskPolicy.Status.DRAFT,
            maximum_single_asset_allocation_percent=Decimal("20.0000"),
            created_by=self.admin,
        )

        activated = activate_investment_risk_policy(second, self.admin, reason="New test version.")
        first.refresh_from_db()

        self.assertEqual(activated.status, InvestmentRiskPolicy.Status.ACTIVE)
        self.assertEqual(first.status, InvestmentRiskPolicy.Status.SUPERSEDED)
        self.assertEqual(InvestmentRiskPolicy.objects.filter(fund=self.fund, status=InvestmentRiskPolicy.Status.ACTIVE).count(), 1)
        self.assertTrue(AuditLog.objects.filter(action="investment risk policy activated", object_id=str(second.pk)).exists())

    def test_non_admin_cannot_activate_risk_policy(self):
        policy = InvestmentRiskPolicy.objects.create(
            fund=self.fund,
            policy_reference=investment_reference("FPF-INV-RISK-POL"),
            status=InvestmentRiskPolicy.Status.DRAFT,
            created_by=self.treasurer,
        )
        with self.assertRaises(PermissionDenied):
            activate_investment_risk_policy(policy, self.treasurer)

    def test_concentration_high_risk_stale_and_missing_valuation_checks_are_generated_without_duplicates(self):
        low_asset = self._asset("M15 Concentration Asset")
        self._posted_buy(low_asset, amount=Decimal("2500.00"))
        stale_asset = self._asset("M15 Stale Asset")
        self._posted_buy(stale_asset, label="M15 stale buy", amount=Decimal("500.00"))
        self._approved_valuation(stale_asset, valuation_date=timezone.localdate() - timedelta(days=100))
        high_asset = self._asset("M15 High Risk Asset", risk=InvestmentAsset.RiskRating.HIGH)
        self._posted_buy(high_asset, label="M15 high risk buy", amount=Decimal("1000.00"))

        review_one = run_investment_risk_review(self.fund, actor=self.treasurer)
        count_one = InvestmentRiskCheck.objects.count()
        review_two = run_investment_risk_review(self.fund, actor=self.treasurer)

        self.assertGreater(review_one.total_checks, 0)
        self.assertEqual(InvestmentRiskCheck.objects.count(), count_one)
        self.assertTrue(InvestmentRiskCheck.objects.filter(check_type=InvestmentRiskCheck.CheckType.SINGLE_ASSET_CONCENTRATION).exists())
        self.assertTrue(InvestmentRiskCheck.objects.filter(check_type=InvestmentRiskCheck.CheckType.HIGH_RISK_EXPOSURE).exists())
        self.assertTrue(InvestmentRiskCheck.objects.filter(check_type=InvestmentRiskCheck.CheckType.STALE_VALUATION).exists())
        self.assertTrue(InvestmentRiskCheck.objects.filter(check_type=InvestmentRiskCheck.CheckType.MISSING_VALUATION).exists())
        self.assertEqual(review_two.status, InvestmentRiskReview.Status.COMPLETED)

    def test_resolve_and_accept_exception_validation(self):
        risk_check = create_or_update_investment_risk_check(
            fund=self.fund,
            check_type=InvestmentRiskCheck.CheckType.MISSING_GOVERNANCE_APPROVAL,
            severity=InvestmentRiskCheck.Severity.CRITICAL,
            description="Missing governance approval.",
            actor=self.admin,
        )

        with self.assertRaises(ValidationError):
            resolve_investment_risk_check(risk_check, self.treasurer, "")
        with self.assertRaises(ValidationError):
            accept_investment_risk_exception(risk_check, self.admin, "")
        with self.assertRaises(ValidationError):
            accept_investment_risk_exception(risk_check, self.admin, "Needs governance.")

        exception = accept_investment_risk_exception(
            risk_check,
            self.admin,
            "Approved governance exception evidence.",
            governance_decision=self._governance_decision("M15 exception governance"),
            expiry_date=timezone.localdate() + timedelta(days=7),
        )
        risk_check.refresh_from_db()
        self.assertEqual(exception.status, InvestmentPolicyException.Status.APPROVED)
        self.assertEqual(risk_check.status, InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION)

    def test_policy_exception_request_approval_rejection_and_expiry(self):
        risk_check = create_or_update_investment_risk_check(
            fund=self.fund,
            check_type=InvestmentRiskCheck.CheckType.CRYPTO_EXPOSURE,
            severity=InvestmentRiskCheck.Severity.CRITICAL,
            description="Crypto exposure exceeds policy.",
            actor=self.admin,
        )
        requested = request_investment_policy_exception(
            risk_check,
            self.treasurer,
            "Temporary operational delay.",
            "Exit plan under review.",
            expiry_date=timezone.localdate() - timedelta(days=1),
        )
        with self.assertRaises(PermissionDenied):
            approve_investment_policy_exception(requested, self.treasurer)
        approved = approve_investment_policy_exception(
            requested,
            self.admin,
            reason="Governance approved.",
            governance_decision=self._governance_decision("M15 approve exception governance"),
        )
        expired = expire_investment_policy_exceptions(timezone.localdate())
        approved.refresh_from_db()

        rejected_request = request_investment_policy_exception(risk_check, self.treasurer, "Second request.", "No mitigation.")
        rejected = reject_investment_policy_exception(rejected_request, self.admin, "Insufficient basis.")

        self.assertIn(approved, expired)
        self.assertEqual(approved.status, InvestmentPolicyException.Status.EXPIRED)
        self.assertEqual(rejected.status, InvestmentPolicyException.Status.REJECTED)

    def test_critical_risk_blocks_posting_and_governance_exception_allows_retry(self):
        asset = self._asset("M15 Posting Block Asset")
        transaction = self._transaction(asset=asset, label="M15 blocked posting")
        transaction = review_investment_transaction(transaction, self.treasurer, notes="Reviewed.")
        transaction = approve_investment_transaction(transaction, self.admin, reason="Approved.")
        risk_check = create_or_update_investment_risk_check(
            fund=self.fund,
            check_type=InvestmentRiskCheck.CheckType.MISSING_GOVERNANCE_APPROVAL,
            severity=InvestmentRiskCheck.Severity.CRITICAL,
            description="Critical risk blocks posting.",
            investment_transaction=transaction,
            actor=self.admin,
        )

        with self.assertRaises(ValidationError):
            post_investment_transaction(transaction, self.treasurer, reason="Should block.")
        self.assertFalse(LedgerTransaction.objects.filter(investment_transactions=transaction).exists())

        accept_investment_risk_exception(
            risk_check,
            self.admin,
            "Governance exception permits controlled posting.",
            governance_decision=self._governance_decision("M15 posting exception governance"),
        )
        posted = post_investment_transaction(transaction, self.treasurer, reason="Retry after exception.")

        self.assertEqual(posted.status, InvestmentTransaction.Status.POSTED)
        self.assertTrue(AuditLog.objects.filter(action="transaction posting blocked by risk policy").exists())

    def test_draft_transaction_still_does_not_affect_ledger_or_holding(self):
        asset = self._asset("M15 Draft Integrity Asset")
        before_ledger = LedgerTransaction.objects.count()
        transaction = self._transaction(asset=asset, label="M15 draft integrity", evidence=False)

        self.assertEqual(transaction.status, InvestmentTransaction.Status.DRAFT)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertFalse(InvestmentHolding.objects.filter(asset=asset).exists())

    def test_pre_close_review_runs_and_unresolved_critical_risk_blocks_close(self):
        asset = self._asset("M15 Close Block Asset")
        self._posted_buy(asset, label="M15 close block buy")
        next_month = timezone.localdate().replace(day=1) + timedelta(days=40)
        valuation = prepare_monthly_valuation(self.fund, next_month.year, next_month.month, self.treasurer)
        create_or_update_investment_risk_check(
            fund=self.fund,
            check_type=InvestmentRiskCheck.CheckType.CRYPTO_EXPOSURE,
            severity=InvestmentRiskCheck.Severity.CRITICAL,
            description="Critical close blocker.",
            monthly_valuation=valuation,
            actor=self.admin,
        )

        with self.assertRaises(ValidationError):
            close_month(valuation, self.admin, reason="Override requested.", override=True)
        self.assertTrue(InvestmentRiskReview.objects.filter(review_type=InvestmentRiskReview.ReviewType.PRE_MONTH_CLOSE, linked_monthly_valuation=valuation).exists())
        self.assertTrue(AuditLog.objects.filter(action="month close blocked by investment risk policy").exists())

    def test_allocation_services_use_decimal_outputs(self):
        asset = self._asset("M15 Decimal Asset", risk=InvestmentAsset.RiskRating.HIGH)
        self._posted_buy(asset, label="M15 decimal buy", amount=Decimal("750.00"))

        allocation = calculate_investment_allocation(self.fund)
        high_risk = calculate_high_risk_exposure(self.fund)

        self.assertIsInstance(allocation["portfolio_value"], Decimal)
        self.assertIsInstance(high_risk, Decimal)

    def test_internal_risk_routes_and_csv_permissions(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("investment_risk_dashboard"))
        self.assertEqual(response.status_code, 200)

        response = self.client.get(reverse("investment_risk_reports") + "?format=csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertTrue(AuditLog.objects.filter(action="investment risk report exported").exists())

        self.client.force_login(self.auditor)
        response = self.client.get(reverse("investment_risk_check_list"))
        self.assertEqual(response.status_code, 200)

        self.client.force_login(self.member)
        response = self.client.get(reverse("investment_risk_check_list"))
        self.assertEqual(response.status_code, 403)

    def test_commands_seed_run_and_fail_on_critical(self):
        out = StringIO()
        call_command("seed_milestone15_demo", stdout=out, verbosity=0)
        call_command("seed_milestone15_demo", stdout=StringIO(), verbosity=0)
        self.assertIn("Seeded Milestone 15", out.getvalue())

        review_out = StringIO()
        call_command("run_investment_risk_review", "--fund", "First Principal Fund", stdout=review_out)
        self.assertIn("check", review_out.getvalue())

        create_or_update_investment_risk_check(
            fund=self.fund,
            check_type=InvestmentRiskCheck.CheckType.NEGATIVE_HOLDING,
            severity=InvestmentRiskCheck.Severity.CRITICAL,
            description="Fail command test.",
            actor=self.admin,
        )
        with self.assertRaises(CommandError):
            call_command("run_investment_risk_review", "--fund", "First Principal Fund", "--fail-on-critical", stdout=StringIO())

        expire_out = StringIO()
        call_command("expire_investment_policy_exceptions", "--as-of", str(timezone.localdate()), stdout=expire_out)
        self.assertIn("Expired", expire_out.getvalue())
