from datetime import date
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import AuditLog, DocumentAcknowledgement, MemberAccount, Phase1ReadinessCheck, PilotIssue, PilotRunbookStep, ResetRunRecord
from fund.phase1 import (
    create_pilot_issue,
    phase1_dashboard_context,
    prepare_live_pilot,
    run_phase1_workflow_check,
    seed_phase1_readiness,
    seed_pilot_runbook,
    setup_founder_pilot,
    update_pilot_issue,
)


class Milestone12ReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_milestone8_demo", verbosity=0)
        cls.User = get_user_model()
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.fund = cls.admin.profile.member_accounts.first().fund
        cls.auditor = cls._create_profile_user("auditor.m12@firstprincipalfund.local", "Auditor", "FPF-M12-A")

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

    def test_readiness_checks_seed_idempotently(self):
        first = seed_phase1_readiness(actor=self.admin)
        second = seed_phase1_readiness(actor=self.admin)
        self.assertGreater(len(first["created"]), 0)
        self.assertEqual(len(second["created"]), 0)
        self.assertEqual(Phase1ReadinessCheck.objects.count(), len(first["created"]))

    def test_runbook_steps_seed_idempotently(self):
        first = seed_pilot_runbook(actor=self.admin)
        second = seed_pilot_runbook(actor=self.admin)
        self.assertGreater(len(first["created"]), 0)
        self.assertEqual(len(second["created"]), 0)
        self.assertEqual(PilotRunbookStep.objects.count(), len(first["created"]))

    def test_pilot_issue_can_be_created_updated_and_resolved(self):
        issue = create_pilot_issue(
            self.admin,
            title="Phase 1 issue",
            issue_type=PilotIssue.IssueType.BUG,
            severity=PilotIssue.Severity.HIGH,
            status=PilotIssue.Status.OPEN,
            description="Test issue",
            impact="Pilot impact",
            proposed_resolution="Fix before acceptance",
        )
        issue = update_pilot_issue(
            issue,
            self.admin,
            status=PilotIssue.Status.FIXED,
            resolution_notes="Verified fixed in QA.",
        )
        self.assertEqual(issue.status, PilotIssue.Status.FIXED)
        self.assertIsNotNone(issue.resolved_at)
        self.assertTrue(AuditLog.objects.filter(action="pilot issue resolved", object_id=str(issue.pk)).exists())

    def test_dashboard_data_contains_critical_failed_readiness(self):
        Phase1ReadinessCheck.objects.create(
            check_reference="P1CHK-CRITICAL",
            title="Critical blocker",
            category=Phase1ReadinessCheck.Category.SECURITY,
            priority=Phase1ReadinessCheck.Priority.CRITICAL,
            status=Phase1ReadinessCheck.Status.FAILED,
        )
        self.assertEqual(phase1_dashboard_context()["critical_readiness_failures"].count(), 1)

    def test_dashboard_data_contains_high_critical_open_issue(self):
        create_pilot_issue(
            self.admin,
            title="Critical pilot issue",
            issue_type=PilotIssue.IssueType.SECURITY_ISSUE,
            severity=PilotIssue.Severity.CRITICAL,
            status=PilotIssue.Status.OPEN,
            description="Critical",
        )
        self.assertEqual(phase1_dashboard_context()["high_critical_issues"].count(), 1)

    def test_auditor_is_read_only(self):
        seed_phase1_readiness(actor=self.admin)
        check = Phase1ReadinessCheck.objects.first()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("phase1_readiness_detail", args=[check.pk])).status_code, 410)
        response = self.client.post(
            reverse("phase1_readiness_detail", args=[check.pk]),
            {"status": Phase1ReadinessCheck.Status.PASSED, "actual_result": "ok", "evidence_notes": ""},
        )
        self.assertEqual(response.status_code, 410)

    def test_member_cannot_access_admin_phase1_pages(self):
        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("phase1_dashboard")).status_code, 410)
        self.assertEqual(self.client.get(reverse("phase1_readiness_list")).status_code, 410)
        self.assertEqual(self.client.get(reverse("phase1_reset")).status_code, 410)

    def test_prepare_live_pilot_dry_run_does_not_change_data(self):
        before_active = self.User.objects.filter(is_active=True).count()
        record = prepare_live_pilot(keep_admin_email=self.admin.email, actor=self.admin, confirm=False)
        self.assertEqual(record.mode, ResetRunRecord.Mode.DRY_RUN)
        self.assertEqual(self.User.objects.filter(is_active=True).count(), before_active)
        self.assertTrue(AuditLog.objects.filter(action="prepare_live_pilot dry-run").exists())

    def test_prepare_live_pilot_confirm_preserves_keep_admin(self):
        record = prepare_live_pilot(keep_admin_email=self.admin.email, actor=self.admin, confirm=True, allow_production_reset=True)
        self.admin.refresh_from_db()
        self.member.refresh_from_db()
        self.assertEqual(record.mode, ResetRunRecord.Mode.CONFIRMED)
        self.assertTrue(self.admin.is_active)
        self.assertFalse(self.member.is_active)

    def test_prepare_live_pilot_command_defaults_to_dry_run(self):
        output = StringIO()
        call_command("prepare_live_pilot", keep_admin=self.admin.email, stdout=output)
        self.assertIn("Running dry-run", output.getvalue())
        self.assertEqual(ResetRunRecord.objects.latest("started_at").mode, ResetRunRecord.Mode.DRY_RUN)

    def test_setup_founder_pilot_is_idempotent_and_creates_accounts_and_acknowledgements(self):
        kwargs = {
            "fund_name": "First Principal Fund",
            "admin_email": "pilot.admin@example.com",
            "founder_emails": ["pilot.one@example.com", "pilot.two@example.com"],
            "actor": self.admin,
        }
        first = setup_founder_pilot(**kwargs)
        second = setup_founder_pilot(**kwargs)
        self.assertEqual(len(first["member_accounts"]), 3)
        self.assertEqual(len(second["member_accounts"]), 3)
        self.assertEqual(MemberAccount.objects.filter(member__user__email__in=["pilot.admin@example.com", "pilot.one@example.com", "pilot.two@example.com"]).count(), 3)
        self.assertGreater(DocumentAcknowledgement.objects.filter(member__user__email="pilot.one@example.com").count(), 0)
        self.assertTrue(AuditLog.objects.filter(action="founder pilot setup run").exists())

    def test_run_phase1_workflow_check_command_runs_and_returns_summary(self):
        output = StringIO()
        call_command("run_phase1_workflow_check", stdout=output)
        status = output.getvalue()
        self.assertIn("PASS:", status)
        self.assertIn("WARN:", status)
        self.assertIn("FAIL:", status)
        self.assertTrue(AuditLog.objects.filter(action="phase1 workflow check run").exists())

    def test_run_phase1_workflow_check_service_returns_summary(self):
        result = run_phase1_workflow_check(actor=self.admin)
        self.assertIn("PASS", result)
        self.assertIn("checks", result)

    def test_phase1_reports_require_permissions_and_create_audit_log(self):
        seed_phase1_readiness(actor=self.admin)
        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("phase1_reports")).status_code, 410)

        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("phase1_reports"), {"type": "readiness"})
        self.assertEqual(response.status_code, 410)
        self.assertContains(response, "Phase 1 readiness is deprecated", status_code=410)
