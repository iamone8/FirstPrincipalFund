from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from fund.integrity import (
    accept_integrity_issue_risk,
    create_integrity_run,
    create_or_update_integrity_issue,
    fail_integrity_run,
    get_integrity_policy,
    mark_integrity_issue_false_positive,
    seed_integrity_check_definitions,
)
from fund.management.commands._operations import get_actor
from fund.models import Fund, GovernanceDecision, IntegrityCheckDefinition, IntegrityIssue, IntegrityRun, IntegritySeverity


class Command(BaseCommand):
    help = "Seed Milestone 22 Integrity Center demo data."

    def handle(self, *args, **options):
        call_command("seed_milestone21_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        actor = get_actor()
        fund = Fund.objects.filter(name="First Principal Fund").first()
        if actor is None or fund is None:
            raise CommandError("Fund or Founder Admin demo user missing; run seed_demo first.")

        definitions = seed_integrity_check_definitions(actor=actor)
        policy = get_integrity_policy(fund)
        policy.integrity_checks_enabled = True
        policy.block_month_close_on_critical_integrity_issue = True
        policy.block_statement_publication_on_critical_integrity_issue = True
        policy.block_distribution_posting_on_critical_integrity_issue = True
        policy.block_withdrawal_execution_on_critical_integrity_issue = True
        policy.block_loan_disbursement_on_critical_integrity_issue = True
        policy.updated_by = actor
        policy.save()

        failed_run = IntegrityRun.objects.filter(run_reference__startswith="FPF-INT-RUN", summary="Milestone 22 demo failed run.").first()
        if failed_run is None:
            failed_run = create_integrity_run(IntegrityRun.RunType.CUSTOM, fund=fund, actor=actor, parameters={"demo": "milestone22"})
            failed_run.summary = "Milestone 22 demo failed run."
            failed_run.save(update_fields=["summary", "updated_at"])
            fail_integrity_run(failed_run, "Demo failed run for Integrity Center review.")

        contribution_check = IntegrityCheckDefinition.objects.get(check_code="contributions.paid_without_ledger")
        critical_issue, _ = create_or_update_integrity_issue(
            check_definition=contribution_check,
            title="Demo critical issue requiring governance-linked risk acceptance",
            description="Milestone 22 demo issue showing the accepted-risk workflow.",
            severity=IntegritySeverity.CRITICAL,
            fund=fund,
            duplicate_key="milestone22-demo:critical-accepted-risk",
            actor=actor,
        )
        governance_decision = GovernanceDecision.objects.filter(title="Milestone 22 Demo Integrity Risk Acceptance").first()
        if governance_decision is None:
            governance_decision = GovernanceDecision.objects.create(
                title="Milestone 22 Demo Integrity Risk Acceptance",
                decision_type=GovernanceDecision.DecisionType.GENERAL_RESOLUTION,
                status=GovernanceDecision.Status.APPROVED,
                description="Demo governance evidence for accepted integrity risk.",
                rationale="Created by seed_milestone22_demo.",
                proposed_by=actor,
                approved_by=actor,
                decision_date=timezone.localdate(),
                voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
            )
        if critical_issue.status != IntegrityIssue.Status.ACCEPTED_RISK:
            accept_integrity_issue_risk(critical_issue, actor, "Demo governance-linked acceptance.", governance_decision=governance_decision)

        bank_check = IntegrityCheckDefinition.objects.get(check_code="bank.unreconciled_line")
        create_or_update_integrity_issue(
            check_definition=bank_check,
            title="Demo warning issue for reconciliation review",
            description="Milestone 22 demo warning issue.",
            severity=IntegritySeverity.WARNING,
            fund=fund,
            duplicate_key="milestone22-demo:warning-open",
            actor=actor,
        )

        reporting_check = IntegrityCheckDefinition.objects.get(check_code="reporting_exports.completed_pack_missing_manifest")
        false_issue, _ = create_or_update_integrity_issue(
            check_definition=reporting_check,
            title="Demo false-positive issue",
            description="Milestone 22 demo issue for false-positive audit trail.",
            severity=IntegritySeverity.HIGH,
            fund=fund,
            duplicate_key="milestone22-demo:false-positive",
            actor=actor,
        )
        if false_issue.status not in {IntegrityIssue.Status.FALSE_POSITIVE, IntegrityIssue.Status.RESOLVED}:
            mark_integrity_issue_false_positive(false_issue, actor, "Demo false-positive classification.")

        self.stdout.write(self.style.SUCCESS(f"Seeded Milestone 22 Integrity Center demo data ({len(definitions)} definitions)."))
