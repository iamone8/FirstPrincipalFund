from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.management.commands._operations import get_actor
from fund.models import BackupRecord, Currency, Fund, GovernanceDecision, InvestmentAsset, InvestmentTransaction, InvestmentValuation
from fund.services import (
    approve_investment_transaction,
    approve_investment_valuation,
    create_investment_asset,
    create_investment_transaction,
    create_investment_valuation,
    get_investment_policy,
    post_investment_transaction,
    review_investment_transaction,
    review_investment_valuation,
)


class Command(BaseCommand):
    help = "Seed Milestone 14 investment tracking demo records."

    def _actor(self):
        actor = get_actor()
        if actor is None:
            User = get_user_model()
            actor = User.objects.get(email="founder.admin@firstprincipalfund.local")
        return actor

    def _governance_decision(self, actor):
        decision, _ = GovernanceDecision.objects.get_or_create(
            title="Milestone 14 demo high-risk investment authority",
            defaults={
                "decision_type": GovernanceDecision.DecisionType.FINANCIAL_DECISION,
                "status": GovernanceDecision.Status.APPROVED,
                "description": "Demo governance authority for a high-risk investment tracking scenario.",
                "rationale": "Used only by Milestone 14 demo data.",
                "proposed_by": actor,
                "decision_date": timezone.localdate(),
                "approved_by": actor,
                "voting_method": GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
            },
        )
        return decision

    def _backup_available(self, actor):
        if BackupRecord.objects.filter(
            status__in=[BackupRecord.Status.COMPLETED, BackupRecord.Status.VERIFIED, BackupRecord.Status.RESTORED_TESTED],
            backup_type__in=[BackupRecord.BackupType.DATABASE, BackupRecord.BackupType.FULL],
        ).exists():
            return
        BackupRecord.objects.create(
            backup_reference=f"FPF-BACKUP-DEMO-{timezone.now():%Y%m%d%H%M%S}",
            backup_type=BackupRecord.BackupType.DATABASE,
            status=BackupRecord.Status.COMPLETED,
            storage_location="demo://milestone14",
            filename="milestone14-demo-backup.json",
            file_size_bytes=0,
            checksum_sha256="0" * 64,
            created_by=actor,
            completed_at=timezone.now(),
            notes="Demo backup marker used so investment posting policy can be exercised in local development.",
        )

    def _asset(self, fund, actor, currency, governance_decision, *, name, risk_rating, asset_type):
        asset = InvestmentAsset.objects.filter(fund=fund, name=name).first()
        if asset is not None:
            return asset
        return create_investment_asset(
            fund=fund,
            name=name,
            asset_type=asset_type,
            status=InvestmentAsset.Status.ACTIVE,
            currency=currency,
            country="GB",
            institution_or_broker="FPF Manual Demo",
            identifier=name.upper().replace(" ", "-"),
            risk_rating=risk_rating,
            liquidity_profile=InvestmentAsset.LiquidityProfile.MEDIUM_TERM,
            acquisition_date=timezone.localdate(),
            description="Milestone 14 manual investment tracking demo asset.",
            notes="Seeded by seed_milestone14_demo.",
            linked_governance_decision=governance_decision if risk_rating in {InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL} else None,
            created_by=actor,
        )

    def _content(self, label):
        return ContentFile(f"{label}\nGenerated for Milestone 14 demo data.\n".encode("utf-8"), name=f"{label.lower().replace(' ', '-')}.txt")

    def _transaction(self, asset, actor, label, target_state, **data):
        existing = InvestmentTransaction.objects.filter(asset=asset, notes__icontains=label).first()
        if existing is not None:
            return existing, False
        transaction = create_investment_transaction(
            asset,
            actor,
            {
                "transaction_type": data["transaction_type"],
                "transaction_date": data.get("transaction_date", timezone.localdate()),
                "units_or_quantity": data.get("units_or_quantity"),
                "unit_price": data.get("unit_price"),
                "gross_amount": data["gross_amount"],
                "fees": data.get("fees", Decimal("0.00")),
                "net_amount": data.get("net_amount"),
                "currency": asset.currency,
                "base_currency_amount": data.get("base_currency_amount", data["gross_amount"]),
                "counterparty": data.get("counterparty", "FPF Manual Demo"),
                "evidence_file": self._content(f"{label} evidence") if target_state != "draft" else None,
                "notes": label,
            },
        )
        if target_state in {"reviewed", "approved", "posted"}:
            review_investment_transaction(transaction, actor, notes=f"Demo review for {label}")
        if target_state in {"approved", "posted"}:
            approve_investment_transaction(transaction, actor, reason=f"Demo approval for {label}")
        if target_state == "posted":
            post_investment_transaction(transaction, actor, reason=f"Demo posting for {label}")
        return transaction, True

    def _valuation(self, asset, actor, label, target_state, **data):
        existing = InvestmentValuation.objects.filter(asset=asset, valuation_notes__icontains=label).first()
        if existing is not None:
            return existing, False
        valuation = create_investment_valuation(
            asset,
            actor,
            {
                "valuation_date": data.get("valuation_date", timezone.localdate()),
                "valuation_type": data.get("valuation_type", InvestmentValuation.ValuationType.MARKET_QUOTE),
                "quantity": data.get("quantity"),
                "price_per_unit": data.get("price_per_unit"),
                "gross_value": data["gross_value"],
                "currency": asset.currency,
                "base_currency_value": data.get("base_currency_value", data["gross_value"]),
                "valuation_source": "Milestone 14 demo manual evidence",
                "evidence_file": self._content(f"{label} valuation evidence") if target_state != "draft" else None,
                "confidence_level": data.get("confidence_level", InvestmentValuation.ConfidenceLevel.MEDIUM),
                "valuation_notes": label,
            },
        )
        if target_state in {"reviewed", "approved"}:
            review_investment_valuation(valuation, actor, notes=f"Demo review for {label}")
        if target_state == "approved":
            approve_investment_valuation(valuation, actor, reason=f"Demo approval for {label}")
        return valuation, True

    def handle(self, *args, **options):
        call_command("seed_milestone13_demo", verbosity=0)
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        actor = self._actor()
        gbp = Currency.objects.get(code="GBP")
        policy = get_investment_policy(fund)
        self._backup_available(actor)
        governance_decision = self._governance_decision(actor)

        treasury = self._asset(
            fund,
            actor,
            gbp,
            governance_decision,
            name="Milestone 14 Demo Treasury Bill",
            risk_rating=InvestmentAsset.RiskRating.LOW,
            asset_type=InvestmentAsset.AssetType.TREASURY_BILL,
        )
        growth = self._asset(
            fund,
            actor,
            gbp,
            governance_decision,
            name="Milestone 14 Demo Growth Fund",
            risk_rating=InvestmentAsset.RiskRating.HIGH,
            asset_type=InvestmentAsset.AssetType.FUND,
        )

        created = []
        for _, was_created in [
            self._transaction(
                treasury,
                actor,
                "Milestone 14 demo draft purchase",
                "draft",
                transaction_type=InvestmentTransaction.TransactionType.BUY,
                units_or_quantity=Decimal("10.000000"),
                unit_price=Decimal("100.000000"),
                gross_amount=Decimal("1000.00"),
            ),
            self._transaction(
                treasury,
                actor,
                "Milestone 14 demo posted purchase",
                "posted",
                transaction_type=InvestmentTransaction.TransactionType.BUY,
                units_or_quantity=Decimal("25.000000"),
                unit_price=Decimal("100.000000"),
                gross_amount=Decimal("2500.00"),
            ),
            self._transaction(
                treasury,
                actor,
                "Milestone 14 demo investment income",
                "posted",
                transaction_type=InvestmentTransaction.TransactionType.INCOME,
                gross_amount=Decimal("45.00"),
            ),
            self._valuation(
                treasury,
                actor,
                "Milestone 14 demo approved treasury valuation",
                "approved",
                quantity=Decimal("25.000000"),
                price_per_unit=Decimal("103.000000"),
                gross_value=Decimal("2575.00"),
                base_currency_value=Decimal("2575.00"),
                confidence_level=InvestmentValuation.ConfidenceLevel.HIGH,
            ),
            self._valuation(
                growth,
                actor,
                "Milestone 14 demo draft growth valuation",
                "draft",
                quantity=Decimal("1.000000"),
                price_per_unit=Decimal("5000.000000"),
                gross_value=Decimal("5000.00"),
            ),
        ]:
            if was_created:
                created.append("created")

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded Milestone 14 investment demo data: {len(created)} new record(s). Policy backup requirement is {'enabled' if policy.require_backup_before_investment_posting else 'disabled'}."
            )
        )
