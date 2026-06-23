from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from fund.integrity import create_or_update_integrity_issue, seed_integrity_check_definitions
from fund.management.commands._operations import get_actor
from fund.models import (
    Fund,
    GovernanceDecision,
    IntegrityCheckDefinition,
    IntegrityIssue,
    IntegritySeverity,
    RemediationEvidence,
    RemediationException,
    RemediationPlan,
    RemediationReview,
    RemediationTask,
)
from fund.remediation import (
    approve_remediation_plan,
    approve_remediation_review,
    create_remediation_exception,
    create_remediation_plan,
    create_remediation_review,
    create_remediation_task,
    expire_remediation_exceptions,
    get_remediation_policy,
    mark_remediation_plan_ready_for_review,
    run_pre_live_readiness_gate,
    submit_remediation_plan,
    upload_remediation_evidence,
    verify_remediation_evidence,
)


class Command(BaseCommand):
    help = "Seed Milestone 23 remediation and operational sign-off demo data."

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        actor = get_actor()
        fund = Fund.objects.filter(name="First Principal Fund").first()
        if actor is None or fund is None:
            raise CommandError("Fund or Founder Admin demo user missing; run seed_demo first.")

        seed_integrity_check_definitions(actor=actor)
        policy = get_remediation_policy(fund)
        policy.remediation_enabled = True
        policy.require_evidence_for_resolution = True
        policy.require_remediation_plan_for_high_issue = True
        policy.require_remediation_plan_for_critical_issue = True
        policy.updated_by = actor
        policy.save()

        governance_decision = GovernanceDecision.objects.filter(title="Milestone 23 Demo Remediation Governance Sign-Off").first()
        if governance_decision is None:
            governance_decision = GovernanceDecision.objects.create(
                title="Milestone 23 Demo Remediation Governance Sign-Off",
                decision_type=GovernanceDecision.DecisionType.GENERAL_RESOLUTION,
                status=GovernanceDecision.Status.APPROVED,
                description="Demo governance evidence for remediation sign-off and accepted risk.",
                rationale="Created by seed_milestone23_demo.",
                proposed_by=actor,
                approved_by=actor,
                decision_date=timezone.localdate(),
                voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
            )

        high_check = IntegrityCheckDefinition.objects.get(check_code="bank.reconciliation_discrepancy")
        high_issue, _ = create_or_update_integrity_issue(
            check_definition=high_check,
            title="Milestone 23 demo high issue requiring remediation",
            description="Demo issue for remediation task, evidence, and review workflow.",
            severity=IntegritySeverity.HIGH,
            fund=fund,
            duplicate_key="milestone23-demo:high-remediation",
            actor=actor,
        )
        critical_check = IntegrityCheckDefinition.objects.get(check_code="security.privileged_without_2fa")
        critical_issue, _ = create_or_update_integrity_issue(
            check_definition=critical_check,
            title="Milestone 23 demo critical readiness blocker",
            description="Demo critical issue to show critical plan approval/sign-off controls.",
            severity=IntegritySeverity.CRITICAL,
            fund=fund,
            duplicate_key="milestone23-demo:critical-blocker",
            actor=actor,
        )

        plan = RemediationPlan.objects.filter(title="Milestone 23 Demo High Remediation Plan", fund=fund).first()
        if plan is None:
            plan = create_remediation_plan(
                actor,
                {
                    "fund": fund,
                    "title": "Milestone 23 Demo High Remediation Plan",
                    "description": "Demo high-severity remediation plan with task, evidence, and review.",
                    "plan_type": RemediationPlan.PlanType.FINANCE_REMEDIATION,
                    "owner_user": actor,
                    "owner_role": "Founder Admin",
                    "target_completion_date": timezone.localdate() + timedelta(days=7),
                },
                issues=[high_issue],
            )
            submit_remediation_plan(plan, actor)
        if not plan.tasks.filter(title="Demo reconcile source workflow outcome").exists():
            task = create_remediation_task(
                plan,
                actor,
                {
                    "integrity_issue": high_issue,
                    "title": "Demo reconcile source workflow outcome",
                    "description": "Reference the correct module workflow outcome; do not edit source records here.",
                    "task_type": RemediationTask.TaskType.SOURCE_WORKFLOW_FIX,
                    "priority": RemediationTask.Priority.HIGH,
                    "assigned_to": actor,
                    "due_date": timezone.localdate() - timedelta(days=1),
                    "source_workflow_reference": "Bank reconciliation review",
                    "source_workflow_url": "/bank/reconciliations/",
                },
            )
        else:
            task = plan.tasks.filter(title="Demo reconcile source workflow outcome").first()
        evidence = plan.evidence.filter(title="Demo signed remediation note").first()
        if evidence is None:
            evidence = upload_remediation_evidence(
                plan,
                actor,
                data={
                    "title": "Demo signed remediation note",
                    "description": "Reference-only evidence showing a controlled source workflow was reviewed.",
                    "evidence_type": RemediationEvidence.EvidenceType.SIGNED_NOTE,
                    "source_reference": "M23-DEMO-NOTE",
                },
                task=task,
                issue=high_issue,
            )
        if evidence.verification_status != RemediationEvidence.VerificationStatus.VERIFIED:
            verify_remediation_evidence(evidence, actor, reason="Demo verified evidence.")
        if not plan.reviews.filter(review_type=RemediationReview.ReviewType.FOUNDER_ADMIN_REVIEW).exists():
            review = create_remediation_review(plan, actor, actor, RemediationReview.ReviewType.FOUNDER_ADMIN_REVIEW)
            approve_remediation_review(review, actor, notes="Demo review approved.", governance_decision=governance_decision)
        if plan.status in {RemediationPlan.Status.DRAFT, RemediationPlan.Status.SUBMITTED, RemediationPlan.Status.REJECTED}:
            approve_remediation_plan(plan, actor, reason="Demo plan approved for readiness review.")
            plan.refresh_from_db()
        if plan.status not in {RemediationPlan.Status.READY_FOR_REVIEW, RemediationPlan.Status.SIGNED_OFF}:
            mark_remediation_plan_ready_for_review(plan, actor, notes="Demo plan ready for review.")

        critical_plan = RemediationPlan.objects.filter(title="Milestone 23 Demo Critical Plan Awaiting Sign-Off", fund=fund).first()
        if critical_plan is None:
            critical_plan = create_remediation_plan(
                actor,
                {
                    "fund": fund,
                    "title": "Milestone 23 Demo Critical Plan Awaiting Sign-Off",
                    "description": "Critical demo plan requiring Founder Admin and governance decision before sign-off.",
                    "plan_type": RemediationPlan.PlanType.OPERATIONS_REMEDIATION,
                    "owner_user": actor,
                    "owner_role": "Founder Admin",
                    "target_completion_date": timezone.localdate() + timedelta(days=3),
                    "linked_governance_decision": governance_decision,
                },
                issues=[critical_issue],
            )
            submit_remediation_plan(critical_plan, actor)

        if not RemediationException.objects.filter(integrity_issue=high_issue, exception_type=RemediationException.ExceptionType.DEFERRED_RESOLUTION).exists():
            create_remediation_exception(
                high_issue,
                actor,
                RemediationException.ExceptionType.DEFERRED_RESOLUTION,
                "Demo short deferral for remediation planning.",
                expires_at=timezone.now() + timedelta(days=7),
            )
        expired_issue = IntegrityIssue.objects.filter(duplicate_key="milestone23-demo:expired-exception").order_by("id").first()
        if expired_issue is None:
            expired_issue, _ = create_or_update_integrity_issue(
                check_definition=high_check,
                title="Milestone 23 demo expired accepted risk",
                description="Demo issue for expired exception dashboard state.",
                severity=IntegritySeverity.WARNING,
                fund=fund,
                duplicate_key="milestone23-demo:expired-exception",
                actor=actor,
            )
        if not RemediationException.objects.filter(integrity_issue=expired_issue, exception_type=RemediationException.ExceptionType.ACCEPTED_RISK).exists():
            create_remediation_exception(
                expired_issue,
                actor,
                RemediationException.ExceptionType.ACCEPTED_RISK,
                "Demo accepted risk that is already expired.",
                expires_at=timezone.now() - timedelta(days=1),
            )
        expire_remediation_exceptions(actor=actor)
        checklist = run_pre_live_readiness_gate(fund=fund, actor=actor)

        self.stdout.write(self.style.SUCCESS(f"Seeded Milestone 23 demo data. Latest gate: {checklist.checklist_reference} ({checklist.get_status_display()})."))
