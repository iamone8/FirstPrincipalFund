from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.management.commands._operations import get_actor
from fund.models import (
    BackupRecord,
    DistributionDeclaration,
    DistributionEntitlement,
    DistributionPaymentEvidence,
    DistributionPolicySetting,
    Fund,
    GovernanceDecision,
    MonthlyValuation,
)
from fund.services import (
    approve_distribution_declaration,
    calculate_distribution_entitlements,
    complete_distribution_declaration,
    create_distribution_declaration,
    get_distribution_policy,
    mark_distribution_entitlement_paid,
    post_distribution_declaration,
    reverse_distribution_declaration,
    review_distribution_declaration,
    submit_distribution_declaration,
    upload_distribution_payment_evidence,
    verify_distribution_payment_evidence,
)


class Command(BaseCommand):
    help = "Seed Milestone 20 member distribution / profit allocation demo records."

    def handle(self, *args, **options):
        call_command("seed_milestone19_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        try:
            call_command("seed_milestone6_demo", verbosity=0)
        except Exception:
            pass
        actor = get_actor()
        fund = Fund.objects.filter(name="First Principal Fund").select_related("base_currency").first()
        if fund is None or actor is None:
            self.stdout.write(self.style.WARNING("Fund or Founder Admin demo user missing; run seed_demo first."))
            return

        policy = get_distribution_policy(fund)
        policy.allow_distributions = True
        policy.distribution_label = DistributionPolicySetting.DistributionLabel.MEMBER_DISTRIBUTION
        policy.require_governance_decision = True
        policy.require_backup_before_posting = True
        policy.allow_distribution_when_loan_arrears_critical = True
        policy.allow_distribution_when_investment_risk_critical = True
        policy.allow_distribution_if_member_has_overdue_contributions = True
        policy.allow_distribution_if_member_has_active_loan_arrears = True
        policy.entitlement_basis = DistributionPolicySetting.EntitlementBasis.EQUAL_PER_MEMBER
        policy.default_tax_note = "Demo member distribution only. The system does not provide tax or legal advice."
        policy.updated_by = actor
        policy.save()

        BackupRecord.objects.update_or_create(
            backup_reference="FPF-BACKUP-M20-DEMO",
            defaults={
                "backup_type": BackupRecord.BackupType.DATABASE,
                "status": BackupRecord.Status.VERIFIED,
                "storage_location": "demo",
                "filename": "milestone20-demo-backup.sql",
                "created_by": actor,
                "completed_at": timezone.now(),
                "verified_by": actor,
                "verified_at": timezone.now(),
                "notes": "Milestone 20 demo backup evidence.",
            },
        )

        decision, _ = GovernanceDecision.objects.get_or_create(
            title="Approve Milestone 20 member distribution demo",
            defaults={
                "decision_type": GovernanceDecision.DecisionType.FINANCIAL_DECISION,
                "status": GovernanceDecision.Status.APPROVED,
                "description": "Demo governance decision for member distribution workflow.",
                "rationale": "Milestone 20 seeded workflow evidence only.",
                "proposed_by": actor,
                "approved_by": actor,
                "decision_date": timezone.localdate(),
                "voting_method": GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
            },
        )

        valuation = MonthlyValuation.objects.filter(
            fund=fund,
            close_status=MonthlyValuation.CloseStatus.CLOSED,
        ).order_by("-year", "-month").first()

        def ensure(reference, title, status_path, amount):
            declaration = DistributionDeclaration.objects.filter(declaration_reference=reference).first()
            if declaration is None:
                declaration = create_distribution_declaration(
                    fund,
                    actor,
                    {
                        "declaration_reference": reference,
                        "title": title,
                        "source_basis": DistributionDeclaration.SourceBasis.GENERAL_SURPLUS,
                        "monthly_valuation": valuation,
                        "eligibility_date": valuation.period_end if valuation else timezone.localdate(),
                        "declaration_date": timezone.localdate(),
                        "total_distribution_amount": amount,
                        "currency": fund.base_currency,
                        "entitlement_basis": DistributionPolicySetting.EntitlementBasis.EQUAL_PER_MEMBER,
                        "linked_governance_decision": decision,
                        "tax_note": policy.default_tax_note,
                        "notes": "Milestone 20 demo declaration.",
                    },
                )
            if "submitted" in status_path and declaration.status == DistributionDeclaration.Status.DRAFT:
                submit_distribution_declaration(declaration, actor)
                declaration.refresh_from_db()
            if "reviewed" in status_path and declaration.status == DistributionDeclaration.Status.SUBMITTED:
                review_distribution_declaration(declaration, actor, notes="Milestone 20 demo review.")
                declaration.refresh_from_db()
            if "approved" in status_path and declaration.status == DistributionDeclaration.Status.UNDER_REVIEW:
                approve_distribution_declaration(declaration, actor, reason="Milestone 20 demo approval.", governance_decision=decision)
                declaration.refresh_from_db()
            if "calculated" in status_path and declaration.status == DistributionDeclaration.Status.APPROVED:
                calculate_distribution_entitlements(declaration, actor=actor)
                declaration.refresh_from_db()
            if "posted" in status_path and declaration.status == DistributionDeclaration.Status.ENTITLEMENT_CALCULATED:
                post_distribution_declaration(declaration, actor, reason="Milestone 20 demo posting.")
                declaration.refresh_from_db()
            if "completed" in status_path and declaration.status in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS}:
                first_entitlement = declaration.entitlements.select_related("currency").first()
                evidence = declaration.payment_evidence.filter(verification_status=DistributionPaymentEvidence.VerificationStatus.VERIFIED).first()
                if evidence is None:
                    evidence = upload_distribution_payment_evidence(
                        declaration,
                        actor,
                        evidence_data={
                            "entitlement": first_entitlement,
                            "evidence_type": DistributionPaymentEvidence.EvidenceType.INTERNAL_PAYMENT_NOTE,
                            "amount": first_entitlement.net_amount if first_entitlement else amount,
                            "currency": fund.base_currency,
                            "payment_date": timezone.localdate(),
                            "bank_reference": f"M20-{reference}",
                            "payee_name": "Demo member distribution bulk payment",
                            "notes": "Demo internal evidence only.",
                        },
                    )
                    verify_distribution_payment_evidence(evidence, actor, reason="Milestone 20 demo verification.")
                for entitlement in declaration.entitlements.exclude(payment_status=DistributionEntitlement.PaymentStatus.PAID):
                    mark_distribution_entitlement_paid(entitlement, actor, amount=entitlement.outstanding_amount, evidence=evidence, reason="Milestone 20 demo payment.")
                complete_distribution_declaration(declaration, actor, reason="Milestone 20 demo completion.")
                declaration.refresh_from_db()
            if "reversed" in status_path and declaration.status in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS, DistributionDeclaration.Status.COMPLETED}:
                reverse_distribution_declaration(declaration, actor, "Milestone 20 demo reversal.", governance_decision=decision)
            return declaration

        ensure("FPF-DIST-M20-DRAFT", "Milestone 20 Draft Distribution", [], Decimal("30.00"))
        ensure("FPF-DIST-M20-APPROVED", "Milestone 20 Approved Distribution", ["submitted", "reviewed", "approved"], Decimal("40.00"))
        ensure("FPF-DIST-M20-CALC", "Milestone 20 Calculated Distribution", ["submitted", "reviewed", "approved", "calculated"], Decimal("50.00"))
        ensure("FPF-DIST-M20-POSTED", "Milestone 20 Posted Distribution", ["submitted", "reviewed", "approved", "calculated", "posted"], Decimal("60.00"))
        ensure("FPF-DIST-M20-COMPLETE", "Milestone 20 Completed Distribution", ["submitted", "reviewed", "approved", "calculated", "posted", "completed"], Decimal("70.00"))
        ensure("FPF-DIST-M20-REVERSED", "Milestone 20 Reversed Distribution", ["submitted", "reviewed", "approved", "calculated", "posted", "reversed"], Decimal("20.00"))

        self.stdout.write(self.style.SUCCESS("Seeded Milestone 20 member distribution demo data."))
