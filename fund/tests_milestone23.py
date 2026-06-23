import shutil
import tempfile
from datetime import date, timedelta
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.integrity import create_or_update_integrity_issue, seed_integrity_check_definitions
from fund.models import (
    AuditLog,
    BackupRecord,
    Currency,
    Fund,
    GovernanceDecision,
    IntegrityCheckDefinition,
    IntegrityIssue,
    IntegritySeverity,
    OperationalSignoffChecklist,
    RemediationDecision,
    RemediationEvidence,
    RemediationException,
    RemediationPlan,
    RemediationReview,
    RemediationTask,
)
from fund.remediation import (
    approve_remediation_plan,
    approve_remediation_review,
    cancel_remediation_plan,
    complete_remediation_task,
    create_remediation_exception,
    create_remediation_plan,
    create_remediation_review,
    create_remediation_task,
    expire_remediation_exceptions,
    export_remediation_report,
    get_remediation_policy,
    refresh_remediation_sla_status,
    reject_remediation_task,
    revoke_remediation_exception,
    run_pre_live_readiness_gate,
    signoff_operational_checklist,
    signoff_remediation_plan,
    update_remediation_policy,
    upload_remediation_evidence,
    verify_remediation_evidence,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone23RemediationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        seed_integrity_check_definitions()
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.currency = Currency.objects.get(code="GBP")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member_user = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.treasurer = cls._create_profile_user("treasurer.m23@firstprincipalfund.local", "Treasurer", "FPF-M23-T")
        cls.auditor = cls._create_profile_user("auditor.m23@firstprincipalfund.local", "Auditor", "FPF-M23-A")
        BackupRecord.objects.create(
            backup_reference="FPF-M23-DB-BACKUP",
            backup_type=BackupRecord.BackupType.DATABASE,
            status=BackupRecord.Status.VERIFIED,
            storage_location="test",
            filename="m23-db.sql",
            created_by=cls.admin,
            completed_at=timezone.now(),
            verified_by=cls.admin,
            verified_at=timezone.now(),
        )
        BackupRecord.objects.create(
            backup_reference="FPF-M23-MEDIA-BACKUP",
            backup_type=BackupRecord.BackupType.MEDIA,
            status=BackupRecord.Status.VERIFIED,
            storage_location="test",
            filename="m23-media.zip",
            created_by=cls.admin,
            completed_at=timezone.now(),
            verified_by=cls.admin,
            verified_at=timezone.now(),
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

    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.settings_override = override_settings(MEDIA_ROOT=self.tmpdir / "media")
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.tmpdir, ignore_errors=True))

    def _decision(self, title="Milestone 23 Governance Evidence"):
        return GovernanceDecision.objects.create(
            title=title,
            decision_type=GovernanceDecision.DecisionType.GENERAL_RESOLUTION,
            status=GovernanceDecision.Status.APPROVED,
            description="Governance evidence for remediation test.",
            rationale="Test governance linkage.",
            proposed_by=self.admin,
            approved_by=self.admin,
            decision_date=timezone.localdate(),
            voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
        )

    def _issue(self, severity=IntegritySeverity.HIGH, duplicate_key="m23:issue"):
        check_code = "bank.reconciliation_discrepancy" if severity != IntegritySeverity.CRITICAL else "security.privileged_without_2fa"
        definition = IntegrityCheckDefinition.objects.get(check_code=check_code)
        issue, _ = create_or_update_integrity_issue(
            check_definition=definition,
            title=f"Milestone 23 {severity} issue",
            description="Integrity issue for remediation tests.",
            severity=severity,
            fund=self.fund,
            duplicate_key=duplicate_key,
            actor=self.admin,
        )
        return issue

    def _plan(self, issue=None, severity=None, title="Milestone 23 Test Plan"):
        issue = issue or self._issue()
        return create_remediation_plan(
            self.admin,
            {
                "fund": self.fund,
                "title": title,
                "description": "Remediation plan for test.",
                "severity": severity or issue.severity,
                "plan_type": RemediationPlan.PlanType.FINANCE_REMEDIATION,
                "owner_user": self.admin,
                "owner_role": "Founder Admin",
                "target_completion_date": timezone.localdate() + timedelta(days=7),
            },
            issues=[issue],
        )

    def test_policy_permissions_and_audit(self):
        policy = get_remediation_policy(self.fund)

        update_remediation_policy(policy, self.admin, remediation_enabled=False)
        policy.refresh_from_db()
        self.assertFalse(policy.remediation_enabled)
        self.assertTrue(AuditLog.objects.filter(action="remediation policy updated", model_name="RemediationPolicySetting").exists())

        with self.assertRaises(PermissionDenied):
            update_remediation_policy(policy, self.member_user, remediation_enabled=True)
        with self.assertRaises(PermissionDenied):
            update_remediation_policy(policy, self.auditor, remediation_enabled=True)

    def test_critical_plan_requires_founder_admin_and_governance_for_signoff(self):
        issue = self._issue(IntegritySeverity.CRITICAL, "m23:critical-plan")
        plan = self._plan(issue=issue, severity=IntegritySeverity.CRITICAL, title="Milestone 23 Critical Plan")

        with self.assertRaises(PermissionDenied):
            approve_remediation_plan(plan, self.treasurer, reason="Treasurer attempt")

        approve_remediation_plan(plan, self.admin, reason="Founder Admin approved.")
        evidence = upload_remediation_evidence(
            plan,
            self.admin,
            data={"title": "Verified critical evidence", "evidence_type": RemediationEvidence.EvidenceType.SIGNED_NOTE, "source_reference": "M23-CRIT"},
            issue=issue,
        )
        verify_remediation_evidence(evidence, self.admin, reason="Evidence verified.")
        plan.status = RemediationPlan.Status.READY_FOR_REVIEW
        plan.save(update_fields=["status", "updated_at"])

        with self.assertRaises(ValidationError):
            signoff_remediation_plan(plan, self.admin, reason="Missing governance.")

        signoff_remediation_plan(plan, self.admin, reason="Governance-linked signoff.", governance_decision=self._decision())
        plan.refresh_from_db()
        issue.refresh_from_db()
        self.assertEqual(plan.status, RemediationPlan.Status.SIGNED_OFF)
        self.assertEqual(issue.status, IntegrityIssue.Status.OPEN)
        self.assertTrue(plan.decisions.filter(decision_type=RemediationDecision.DecisionType.PLAN_SIGNED_OFF).exists())

    def test_task_completion_requires_evidence_and_rejection_requires_reason(self):
        plan = self._plan(title="Milestone 23 Task Plan")
        task = create_remediation_task(
            plan,
            self.admin,
            {"title": "Investigate discrepancy", "task_type": RemediationTask.TaskType.INVESTIGATION, "assigned_to": self.treasurer},
        )

        with self.assertRaises(ValidationError):
            complete_remediation_task(task, self.admin, notes="Completed without evidence.")
        with self.assertRaises(ValidationError):
            reject_remediation_task(task, self.admin, "")

        upload_remediation_evidence(
            plan,
            self.admin,
            data={"title": "Task evidence note", "evidence_type": RemediationEvidence.EvidenceType.SIGNED_NOTE, "source_reference": "M23-TASK"},
            task=task,
        )
        complete_remediation_task(task, self.admin, notes="Evidence reviewed.")
        task.refresh_from_db()
        self.assertEqual(task.status, RemediationTask.Status.COMPLETED)

    def test_evidence_upload_verification_and_protected_download_permissions(self):
        plan = self._plan(title="Milestone 23 Evidence Plan")
        uploaded = SimpleUploadedFile("remediation-note.txt", b"controlled evidence", content_type="text/plain")
        evidence = upload_remediation_evidence(
            plan,
            self.admin,
            file=uploaded,
            data={"title": "Protected note", "evidence_type": RemediationEvidence.EvidenceType.SIGNED_NOTE},
        )
        self.assertIsNotNone(evidence.file_hash)
        verify_remediation_evidence(evidence, self.admin, reason="Verified.")
        evidence.refresh_from_db()
        self.assertEqual(evidence.verification_status, RemediationEvidence.VerificationStatus.VERIFIED)

        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get(reverse("remediation_evidence_download", args=[evidence.pk])).status_code, 403)

        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse("remediation_evidence_download", args=[evidence.pk])).status_code, 200)

    def test_exceptions_expire_and_revoke_without_deleting_history(self):
        issue = self._issue(IntegritySeverity.WARNING, "m23:exception")
        exception = create_remediation_exception(
            issue,
            self.admin,
            RemediationException.ExceptionType.ACCEPTED_RISK,
            "Accepted for test.",
            expires_at=timezone.now() - timedelta(days=1),
        )

        expired = expire_remediation_exceptions(actor=self.admin)
        self.assertIn(exception.pk, [row.pk for row in expired])
        exception.refresh_from_db()
        self.assertEqual(exception.status, RemediationException.Status.EXPIRED)
        self.assertTrue(exception.decisions.filter(decision_type=RemediationDecision.DecisionType.EXCEPTION_EXPIRED).exists())

        revoke_remediation_exception(exception, self.admin, "Revoked after review.")
        exception.refresh_from_db()
        self.assertEqual(exception.status, RemediationException.Status.REVOKED)

    def test_pre_live_gate_blocks_signoff_with_open_critical_issue(self):
        self._issue(IntegritySeverity.CRITICAL, "m23:gate-critical")
        checklist = run_pre_live_readiness_gate(fund=self.fund, actor=self.admin)

        self.assertEqual(checklist.status, OperationalSignoffChecklist.Status.BLOCKED)
        self.assertGreater(checklist.unresolved_blocker_count, 0)
        self.assertTrue(checklist.items.filter(status="failed").exists())
        with self.assertRaises(ValidationError):
            signoff_operational_checklist(checklist, self.admin, reason="Attempt blocked.")

    def test_sla_refresh_and_reports(self):
        issue = self._issue(IntegritySeverity.HIGH, "m23:sla")
        issue.detected_at = timezone.now() - timedelta(days=30)
        issue.save(update_fields=["detected_at", "updated_at"])

        summary = refresh_remediation_sla_status(self.fund, actor=self.admin)
        issue.refresh_from_db()
        self.assertEqual(issue.remediation_sla_status, "overdue")
        self.assertGreaterEqual(summary["overdue"], 1)

        response = export_remediation_report(fund=self.fund, filters={"report_type": "overdue"}, actor=self.admin)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Type,Reference", response.content.decode())

    def test_routes_and_permissions(self):
        plan = self._plan(title="Milestone 23 Route Plan")
        task = create_remediation_task(plan, self.admin, {"title": "Route task"})
        evidence = upload_remediation_evidence(
            plan,
            self.admin,
            data={"title": "Route evidence", "evidence_type": RemediationEvidence.EvidenceType.SIGNED_NOTE, "source_reference": "ROUTE"},
        )
        exception = create_remediation_exception(self._issue(IntegritySeverity.WARNING, "m23:route-exc"), self.admin, RemediationException.ExceptionType.TEMPORARY_WAIVER, "Route waiver.")
        checklist = run_pre_live_readiness_gate(fund=self.fund, actor=self.admin)

        self.client.force_login(self.admin)
        for name in [
            "remediation_dashboard",
            "remediation_plan_list",
            "remediation_exception_list",
            "remediation_signoff_list",
            "remediation_policy",
            "remediation_reports",
        ]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.assertEqual(self.client.get(reverse("remediation_plan_detail", args=[plan.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("remediation_task_detail", args=[task.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("remediation_evidence_detail", args=[evidence.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("remediation_exception_detail", args=[exception.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("remediation_signoff_detail", args=[checklist.pk])).status_code, 200)

        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse("remediation_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("remediation_plan_new")).status_code, 403)

        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get(reverse("remediation_dashboard")).status_code, 403)

    def test_commands_are_idempotent(self):
        first = StringIO()
        second = StringIO()
        call_command("seed_milestone23_demo", stdout=first)
        call_command("seed_milestone23_demo", stdout=second)
        self.assertIn("Seeded Milestone 23 demo data", second.getvalue())

        output = StringIO()
        call_command("refresh_remediation_slas", stdout=output)
        self.assertIn("Fund: First Principal Fund", output.getvalue())

        output = StringIO()
        call_command("expire_remediation_exceptions", stdout=output)
        self.assertIn("Expired", output.getvalue())

        output = StringIO()
        call_command("run_pre_live_readiness_gate", stdout=output)
        self.assertIn("checklist_reference", output.getvalue())

        output = StringIO()
        call_command("remediation_status", stdout=output)
        self.assertIn("Open plans", output.getvalue())
