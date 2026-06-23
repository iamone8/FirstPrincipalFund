from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import MemberProfile
from fund.management.commands._operations import get_actor
from fund.models import GovernanceDecision, Fund, WithdrawalExecution, WithdrawalPaymentEvidence, WithdrawalRequest
from fund.services import (
    approve_withdrawal_execution,
    approve_withdrawal_request,
    complete_withdrawal_execution,
    create_withdrawal_execution,
    create_withdrawal_request,
    execute_withdrawal_redemption,
    mark_withdrawal_payout_pending,
    mark_withdrawal_under_review,
    reverse_withdrawal_execution,
    review_withdrawal_execution,
    submit_withdrawal_request,
    upload_withdrawal_payment_evidence,
    verify_withdrawal_payment_evidence,
)


class Command(BaseCommand):
    help = "Seed Milestone 13 withdrawal execution demo records."

    def _approved_request(self, fund, member, actor, label, amount):
        withdrawal_request = WithdrawalRequest.objects.filter(fund=fund, reason=label).first()
        if withdrawal_request is None:
            withdrawal_request = create_withdrawal_request(
                member,
                fund,
                WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL,
                label,
                requested_amount=amount,
                actor=actor,
            )
            submit_withdrawal_request(withdrawal_request, member.user)
            mark_withdrawal_under_review(withdrawal_request, actor, liquidity_status=WithdrawalRequest.LiquidityStatus.SUFFICIENT)
            approve_withdrawal_request(withdrawal_request, actor, f"Demo approval for {label}")
            mark_withdrawal_payout_pending(withdrawal_request, actor, f"Demo payout pending for {label}")
        return withdrawal_request

    def _governance_decision(self, actor):
        decision, created = GovernanceDecision.objects.get_or_create(
            title="Milestone 13 demo withdrawal execution reversal authority",
            defaults={
                "decision_type": GovernanceDecision.DecisionType.MEMBER_EXIT,
                "status": GovernanceDecision.Status.APPROVED,
                "description": "Demo governance authority for reversing a withdrawal execution correction.",
                "rationale": "Used only by Milestone 13 demo data.",
                "proposed_by": actor,
                "decision_date": timezone.localdate(),
                "approved_by": actor,
                "voting_method": GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
            },
        )
        return decision

    def handle(self, *args, **options):
        call_command("seed_milestone12_demo", verbosity=0)
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        actor = get_actor()
        if actor is None:
            User = get_user_model()
            actor = User.objects.get(email="founder.admin@firstprincipalfund.local")
        member = MemberProfile.objects.select_related("user").get(membership_number="FPF-002")

        created = []
        scenarios = [
            ("Milestone 13 demo draft execution", Decimal("1.00"), "draft"),
            ("Milestone 13 demo approved execution", Decimal("2.00"), "approved"),
            ("Milestone 13 demo completed execution", Decimal("3.00"), "completed"),
            ("Milestone 13 demo reversed execution", Decimal("4.00"), "reversed"),
        ]
        governance_decision = self._governance_decision(actor)

        for label, requested_amount, target_state in scenarios:
            existing = WithdrawalExecution.objects.filter(notes__icontains=label).first()
            if existing is not None:
                if target_state == "reversed" and existing.status != WithdrawalExecution.Status.REVERSED and existing.linked_ledger_transaction_id:
                    reverse_withdrawal_execution(
                        existing,
                        actor,
                        f"Demo reversal for {label}",
                        linked_governance_decision=governance_decision,
                    )
                    created.append(f"{label} finished")
                continue
            withdrawal_request = self._approved_request(fund, member, actor, label, requested_amount)
            execution = create_withdrawal_execution(
                withdrawal_request,
                actor,
                units_to_redeem=Decimal("1.000000"),
                notes=label,
            )
            if target_state in {"approved", "completed", "reversed"}:
                review_withdrawal_execution(execution, actor, notes=f"Demo review for {label}")
                approve_withdrawal_execution(execution, actor, f"Demo approval for {label}")
            if target_state in {"completed", "reversed"}:
                execute_withdrawal_redemption(execution, actor, f"Demo execution for {label}")
                execution.refresh_from_db()
                evidence = upload_withdrawal_payment_evidence(
                    execution,
                    actor,
                    evidence_type=WithdrawalPaymentEvidence.EvidenceType.INTERNAL_PAYMENT_NOTE,
                    amount=execution.net_payout_amount,
                    currency=execution.currency,
                    payment_date=timezone.localdate(),
                    bank_reference=f"DEMO-{execution.pk}",
                    payee_name=member.user.get_full_name() or member.user.email,
                    payee_account_reference="****demo",
                    notes="Demo manual payment evidence.",
                )
                verify_withdrawal_payment_evidence(evidence, actor, notes="Demo evidence verified.")
                complete_withdrawal_execution(execution, actor, f"Demo completion for {label}")
            if target_state == "reversed":
                execution.refresh_from_db()
                reverse_withdrawal_execution(
                    execution,
                    actor,
                    f"Demo reversal for {label}",
                    linked_governance_decision=governance_decision,
                )
            created.append(label)

        self.stdout.write(self.style.SUCCESS(f"Seeded Milestone 13 withdrawal execution demo data: {len(created)} new execution scenario(s)."))
