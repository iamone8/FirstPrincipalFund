from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.management.commands._operations import get_actor
from fund.models import (
    Fund,
    GovernanceDecision,
    InvestmentAsset,
    InvestmentPolicyException,
    InvestmentRiskCheck,
    InvestmentRiskPolicy,
    InvestmentTransaction,
    InvestmentValuation,
)
from fund.services import (
    accept_investment_risk_exception,
    activate_investment_risk_policy,
    approve_investment_transaction,
    approve_investment_valuation,
    create_investment_asset,
    create_investment_transaction,
    create_investment_valuation,
    investment_reference,
    post_investment_transaction,
    review_investment_transaction,
    review_investment_valuation,
    run_investment_risk_review,
)


class Command(BaseCommand):
    help = "Seed Milestone 15 investment risk controls demo records."

    def _actor(self):
        actor = get_actor()
        if actor is None:
            User = get_user_model()
            actor = User.objects.get(email="founder.admin@firstprincipalfund.local")
        return actor

    def _content(self, label):
        return ContentFile(f"{label}\nGenerated for Milestone 15 demo data.\n".encode("utf-8"), name=f"{label.lower().replace(' ', '-')}.txt")

    def _governance_decision(self, actor):
        decision, _ = GovernanceDecision.objects.get_or_create(
            title="Milestone 15 demo investment risk exception authority",
            defaults={
                "decision_type": GovernanceDecision.DecisionType.FINANCIAL_DECISION,
                "status": GovernanceDecision.Status.APPROVED,
                "description": "Demo governance evidence for an investment risk policy exception.",
                "rationale": "Used only by Milestone 15 demo data.",
                "proposed_by": actor,
                "decision_date": timezone.localdate(),
                "approved_by": actor,
                "voting_method": GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
            },
        )
        return decision

    def _asset(self, fund, actor, governance_decision, *, name, asset_type, risk_rating, liquidity_profile):
        asset = InvestmentAsset.objects.filter(fund=fund, name=name).first()
        if asset:
            return asset
        return create_investment_asset(
            fund=fund,
            name=name,
            asset_type=asset_type,
            status=InvestmentAsset.Status.ACTIVE,
            currency=fund.base_currency,
            country="GB",
            institution_or_broker="FPF Risk Demo",
            identifier=name.upper().replace(" ", "-"),
            risk_rating=risk_rating,
            liquidity_profile=liquidity_profile,
            acquisition_date=timezone.localdate(),
            description="Milestone 15 investment risk demo asset.",
            notes="Seeded by seed_milestone15_demo.",
            linked_governance_decision=governance_decision if risk_rating in {InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL} else None,
            created_by=actor,
        )

    def _posted_buy(self, asset, actor, label, amount, quantity=Decimal("10.000000")):
        existing = InvestmentTransaction.objects.filter(asset=asset, notes__icontains=label).first()
        if existing:
            return existing
        transaction = create_investment_transaction(
            asset,
            actor,
            {
                "transaction_type": InvestmentTransaction.TransactionType.BUY,
                "transaction_date": timezone.localdate(),
                "units_or_quantity": quantity,
                "unit_price": Decimal(amount) / quantity,
                "gross_amount": amount,
                "fees": Decimal("0.00"),
                "net_amount": amount,
                "currency": asset.currency,
                "base_currency_amount": amount,
                "counterparty": "FPF Risk Demo",
                "evidence_file": self._content(f"{label} evidence"),
                "notes": label,
            },
        )
        review_investment_transaction(transaction, actor, notes=f"Demo review for {label}.")
        approve_investment_transaction(transaction, actor, reason=f"Demo approval for {label}.")
        return post_investment_transaction(transaction, actor, reason=f"Demo posting for {label}.")

    def _approved_valuation(self, asset, actor, label, amount, valuation_date):
        existing = InvestmentValuation.objects.filter(asset=asset, valuation_notes__icontains=label).first()
        if existing:
            return existing
        valuation = create_investment_valuation(
            asset,
            actor,
            {
                "valuation_date": valuation_date,
                "valuation_type": InvestmentValuation.ValuationType.MARKET_QUOTE,
                "quantity": Decimal("10.000000"),
                "price_per_unit": Decimal(amount) / Decimal("10.000000"),
                "gross_value": amount,
                "currency": asset.currency,
                "base_currency_value": amount,
                "valuation_source": "Milestone 15 demo evidence",
                "evidence_file": self._content(f"{label} valuation evidence"),
                "confidence_level": InvestmentValuation.ConfidenceLevel.MEDIUM,
                "valuation_notes": label,
            },
        )
        review_investment_valuation(valuation, actor, notes=f"Demo review for {label}.")
        return approve_investment_valuation(valuation, actor, reason=f"Demo approval for {label}.")

    def handle(self, *args, **options):
        call_command("seed_milestone14_demo", verbosity=0)
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        actor = self._actor()
        governance_decision = self._governance_decision(actor)

        active_policy = InvestmentRiskPolicy.objects.filter(fund=fund, status=InvestmentRiskPolicy.Status.ACTIVE, notes__icontains="Milestone 15").first()
        if active_policy is None:
            policy = InvestmentRiskPolicy.objects.create(
                fund=fund,
                policy_reference=investment_reference("FPF-INV-RISK-POL"),
                status=InvestmentRiskPolicy.Status.DRAFT,
                maximum_single_asset_allocation_percent=Decimal("25.0000"),
                maximum_high_risk_allocation_percent=Decimal("10.0000"),
                maximum_illiquid_allocation_percent=Decimal("20.0000"),
                maximum_crypto_allocation_percent=Decimal("0.0000"),
                maximum_private_investment_allocation_percent=Decimal("20.0000"),
                minimum_cash_liquidity_percent=Decimal("5.0000"),
                stale_valuation_days_low_risk=30,
                stale_valuation_days_medium_risk=20,
                stale_valuation_days_high_risk=10,
                stale_valuation_days_critical_risk=7,
                notes="Milestone 15 demo active risk policy.",
                created_by=actor,
            )
            activate_investment_risk_policy(policy, actor, reason="Seed Milestone 15 demo policy.")

        private_asset = self._asset(
            fund,
            actor,
            governance_decision,
            name="Milestone 15 Demo Private Note",
            asset_type=InvestmentAsset.AssetType.PRIVATE_INVESTMENT,
            risk_rating=InvestmentAsset.RiskRating.HIGH,
            liquidity_profile=InvestmentAsset.LiquidityProfile.ILLIQUID,
        )
        stale_asset = self._asset(
            fund,
            actor,
            governance_decision,
            name="Milestone 15 Demo Stale Valuation Bond",
            asset_type=InvestmentAsset.AssetType.BOND,
            risk_rating=InvestmentAsset.RiskRating.MEDIUM,
            liquidity_profile=InvestmentAsset.LiquidityProfile.LONG_TERM,
        )
        crypto_asset = self._asset(
            fund,
            actor,
            governance_decision,
            name="Milestone 15 Demo Crypto Exposure",
            asset_type=InvestmentAsset.AssetType.CRYPTO,
            risk_rating=InvestmentAsset.RiskRating.LOW,
            liquidity_profile=InvestmentAsset.LiquidityProfile.INSTANT,
        )

        self._posted_buy(private_asset, actor, "Milestone 15 demo private concentration purchase", Decimal("3500.00"))
        self._posted_buy(stale_asset, actor, "Milestone 15 demo stale bond purchase", Decimal("1500.00"))
        self._posted_buy(crypto_asset, actor, "Milestone 15 demo crypto purchase", Decimal("250.00"))
        self._approved_valuation(
            stale_asset,
            actor,
            "Milestone 15 demo stale approved valuation",
            Decimal("1500.00"),
            timezone.localdate() - timedelta(days=45),
        )

        review = run_investment_risk_review(fund, actor=actor, review_type="ad_hoc")
        critical_crypto = InvestmentRiskCheck.objects.filter(
            fund=fund,
            check_type=InvestmentRiskCheck.CheckType.CRYPTO_EXPOSURE,
            severity=InvestmentRiskCheck.Severity.CRITICAL,
            status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED],
        ).first()
        if critical_crypto and not InvestmentPolicyException.objects.filter(risk_check=critical_crypto, status=InvestmentPolicyException.Status.APPROVED).exists():
            accept_investment_risk_exception(
                critical_crypto,
                actor,
                "Demo governance-approved exception evidence for crypto exposure; not suitability advice.",
                governance_decision=governance_decision,
                expiry_date=timezone.localdate() + timedelta(days=30),
            )

        self.stdout.write(self.style.SUCCESS(f"Seeded Milestone 15 risk demo data. Latest review: {review.review_reference} ({review.summary})"))
