from datetime import date
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.integrity import (
    accept_integrity_issue_risk,
    create_or_update_integrity_issue,
    ensure_integrity_allows_workflow,
    export_integrity_report,
    get_integrity_policy,
    resolve_integrity_issue,
    run_category_integrity_check,
    seed_integrity_check_definitions,
)
from fund.models import (
    ContributionSchedule,
    Currency,
    Fund,
    GovernanceDecision,
    IntegrityCheckDefinition,
    IntegrityIssue,
    IntegrityIssueDecision,
    IntegrityRun,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone22IntegrityCenterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.currency = Currency.objects.get(code="GBP")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member_user = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.treasurer = cls._create_profile_user("treasurer.m22@firstprincipalfund.local", "Treasurer", "FPF-M22-T")
        cls.auditor = cls._create_profile_user("auditor.m22@firstprincipalfund.local", "Auditor", "FPF-M22-A")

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

    def _decision(self, title="Milestone 22 Governance Evidence"):
        return GovernanceDecision.objects.create(
            title=title,
            decision_type=GovernanceDecision.DecisionType.GENERAL_RESOLUTION,
            status=GovernanceDecision.Status.APPROVED,
            description="Governance evidence for integrity test.",
            rationale="Test governance linkage.",
            proposed_by=self.admin,
            approved_by=self.admin,
            decision_date=timezone.localdate(),
            voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
        )

    def _issue(self, severity="critical", duplicate_key="m22:test"):
        definition = IntegrityCheckDefinition.objects.get(check_code="contributions.paid_without_ledger")
        issue, _ = create_or_update_integrity_issue(
            check_definition=definition,
            title="Milestone 22 test issue",
            description="Integrity issue for tests.",
            severity=severity,
            fund=self.fund,
            duplicate_key=duplicate_key,
            actor=self.admin,
        )
        return issue

    def test_seed_definitions_and_policy_are_idempotent(self):
        first = seed_integrity_check_definitions(actor=self.admin)
        second = seed_integrity_check_definitions(actor=self.admin)

        self.assertGreaterEqual(len(first), 20)
        self.assertEqual(IntegrityCheckDefinition.objects.count(), len(second))
        self.assertTrue(IntegrityCheckDefinition.objects.filter(check_code="contributions.paid_without_ledger").exists())
        policy = get_integrity_policy(self.fund)
        self.assertTrue(policy.block_month_close_on_critical_integrity_issue)
        self.assertTrue(policy.require_governance_decision_for_accepted_critical_issue)

    def test_duplicate_issue_generation_updates_existing_open_issue(self):
        seed_integrity_check_definitions(actor=self.admin)
        definition = IntegrityCheckDefinition.objects.get(check_code="bank.unreconciled_line")

        issue1, created1 = create_or_update_integrity_issue(
            check_definition=definition,
            title="Duplicate test",
            severity="warning",
            fund=self.fund,
            duplicate_key="m22:duplicate",
            actor=self.admin,
        )
        issue2, created2 = create_or_update_integrity_issue(
            check_definition=definition,
            title="Duplicate test seen again",
            severity="warning",
            fund=self.fund,
            duplicate_key="m22:duplicate",
            actor=self.admin,
        )

        self.assertTrue(created1)
        self.assertFalse(created2)
        self.assertEqual(issue1.pk, issue2.pk)
        issue2.refresh_from_db()
        self.assertEqual(issue2.occurrence_count, 2)
        self.assertEqual(issue2.decisions.count(), 2)

    def test_critical_risk_acceptance_requires_founder_admin_and_governance_link(self):
        seed_integrity_check_definitions(actor=self.admin)
        issue = self._issue(duplicate_key="m22:acceptance")

        with self.assertRaises(PermissionDenied):
            accept_integrity_issue_risk(issue, self.treasurer, "Treasurer cannot accept critical risk.", governance_decision=self._decision("Treasurer Blocked"))
        with self.assertRaises(ValidationError):
            accept_integrity_issue_risk(issue, self.admin, "Missing governance link.")

        decision = self._decision("Founder Admin Linked Acceptance")
        accept_integrity_issue_risk(issue, self.admin, "Accepted for test with governance evidence.", governance_decision=decision)
        issue.refresh_from_db()
        self.assertEqual(issue.status, IntegrityIssue.Status.ACCEPTED_RISK)
        self.assertEqual(issue.linked_governance_decision, decision)

    def test_workflow_blocking_uses_open_critical_issues_and_accepted_risk_allows(self):
        seed_integrity_check_definitions(actor=self.admin)
        issue = self._issue(duplicate_key="m22:blocking")

        with self.assertRaises(ValidationError):
            ensure_integrity_allows_workflow(self.fund, "month_close", self.admin)

        accept_integrity_issue_risk(issue, self.admin, "Accepted with governance evidence.", governance_decision=self._decision("Blocking Acceptance"))
        self.assertTrue(ensure_integrity_allows_workflow(self.fund, "month_close", self.admin))

    def test_category_run_detects_paid_contribution_without_ledger(self):
        seed_integrity_check_definitions(actor=self.admin)
        schedule = ContributionSchedule.objects.create(
            member=self.member_user.profile,
            fund=self.fund,
            due_month=date(2098, 1, 1),
            due_date=date(2098, 1, 31),
            expected_amount="100.00",
            amount_paid="100.00",
            amount_outstanding="0.00",
            currency=self.currency,
            status=ContributionSchedule.Status.PAID,
            generated_by=self.admin,
            paid_at=timezone.now(),
        )

        run = run_category_integrity_check("contributions", fund=self.fund, actor=self.treasurer)

        self.assertEqual(run.status, IntegrityRun.Status.COMPLETED_WITH_WARNINGS)
        self.assertTrue(
            IntegrityIssue.objects.filter(
                check_definition__check_code="contributions.paid_without_ledger",
                related_object_type="ContributionSchedule",
                related_object_id=str(schedule.pk),
            ).exists()
        )

    def test_issue_resolution_notes_and_decision_immutability(self):
        seed_integrity_check_definitions(actor=self.admin)
        issue = self._issue(severity="warning", duplicate_key="m22:resolve")

        with self.assertRaises(ValidationError):
            resolve_integrity_issue(issue, self.treasurer, "")
        resolve_integrity_issue(issue, self.treasurer, "Reviewed and resolved through controlled workflow.")
        issue.refresh_from_db()
        self.assertEqual(issue.status, IntegrityIssue.Status.RESOLVED)
        decision = issue.decisions.latest("created_at")
        decision.notes = "Attempted rewrite"
        with self.assertRaises(ValidationError):
            decision.save()

    def test_routes_and_permissions(self):
        seed_integrity_check_definitions(actor=self.admin)
        issue = self._issue(severity="warning", duplicate_key="m22:routes")

        self.client.force_login(self.admin)
        for name in ["integrity_dashboard", "integrity_run_list", "integrity_check_list", "integrity_issue_list", "integrity_policy", "integrity_reports"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.assertEqual(self.client.get(reverse("integrity_issue_detail", args=[issue.pk])).status_code, 200)

        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse("integrity_dashboard")).status_code, 200)
        self.assertEqual(self.client.post(reverse("integrity_issue_resolve", args=[issue.pk]), {"notes": "Auditor attempt"}).status_code, 403)

        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get(reverse("integrity_dashboard")).status_code, 403)

    def test_commands_and_csv_export(self):
        output = StringIO()
        call_command("seed_integrity_checks", stdout=output)
        self.assertIn("Seeded", output.getvalue())

        response = export_integrity_report(fund=self.fund, filters={"report_type": "checks"}, actor=self.admin)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Code,Name,Category", response.content.decode())
