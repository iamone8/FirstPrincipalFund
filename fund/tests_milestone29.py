import shutil
import tempfile
import zipfile
from datetime import timedelta
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.acceptance import ROUTE_PERMISSION_MATRIX
from fund.models import (
    AuditLog,
    Fund,
    OperationalSignoffChecklist,
    ReadinessBlockerClosureItem,
    ReadinessBlockerClosurePlan,
    ReadinessClosureDecision,
    ReadinessGoNoGoApproval,
    StagingReadinessBlocker,
)
from fund.readiness_closure import (
    accept_blocker_risk,
    approve_blocker_closure_plan,
    approve_readiness_go_no_go,
    approve_readiness_go_no_go_with_conditions,
    can_manage_readiness_closure,
    can_view_readiness_closure,
    classify_readiness_blocker,
    create_blocker_closure_plan,
    create_readiness_go_no_go_approval,
    execute_blocker_resolution,
    execute_readiness_closure_plan,
    generate_blocker_closure_evidence_archive,
    mark_blocker_not_applicable,
    protected_blocker_closure_archive_download,
    reject_blocker_closure_plan,
    reject_readiness_go_no_go,
    seed_blocker_closure_items,
    submit_readiness_go_no_go_approval,
    update_blocker_closure_item,
)
from fund.staging_readiness import create_or_update_readiness_blocker, run_staging_readiness_gate, scan_staging_readiness_blockers


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone29ReadinessClosureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m29@firstprincipalfund.local", "Auditor", "FPF-M29-A")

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
            date_joined_fund=timezone.localdate(),
        )
        return user

    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.settings_override = override_settings(MEDIA_ROOT=self.tmpdir / "media")
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.tmpdir, ignore_errors=True))

    def _blocker(self, ref="FPF-READY-PREFLIGHT-FAILED", severity=StagingReadinessBlocker.Severity.CRITICAL):
        blocker, _ = create_or_update_readiness_blocker(
            blocker_reference=ref,
            source=StagingReadinessBlocker.Source.PRODUCTION_PREFLIGHT,
            title=f"{ref} test blocker",
            description="Local-only readiness blocker for Milestone 29 tests.",
            severity=severity,
            remediation_plan="Accept only with reason and expiry for local staging readiness.",
            actor=self.admin,
        )
        return blocker

    def test_permissions_routes_search_and_route_matrix(self):
        self.assertTrue(can_view_readiness_closure(self.admin))
        self.assertTrue(can_manage_readiness_closure(self.admin))
        self.assertTrue(can_view_readiness_closure(self.auditor))
        self.assertFalse(can_manage_readiness_closure(self.auditor))
        self.assertFalse(can_view_readiness_closure(self.member))

        blocker = self._blocker()
        plan = create_blocker_closure_plan(self.admin)
        seed_blocker_closure_items(plan, actor=self.admin)

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("readiness_closure_dashboard")).status_code, 200)
        self.assertContains(self.client.get(reverse("global_search"), {"q": plan.plan_reference}), plan.plan_reference)

        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("readiness_closure_dashboard")).status_code, 403)

        self.client.logout()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("readiness_closure_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("readiness_closure_plan_new")).status_code, 403)

        matrix_names = {row[0] for row in ROUTE_PERMISSION_MATRIX}
        self.assertIn("readiness_closure", matrix_names)
        self.assertIn("readiness_closure_go_no_go", matrix_names)
        self.assertTrue(blocker.pk)

    def test_closure_plan_creation_items_and_approval_rules(self):
        blocker = self._blocker()
        classification = classify_readiness_blocker(blocker)
        self.assertEqual(classification["classification"], "may_accept_with_reason")

        plan = create_blocker_closure_plan(self.admin)
        items = seed_blocker_closure_items(plan, actor=self.admin)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].handling_mode, ReadinessBlockerClosureItem.HandlingMode.ACCEPT_RISK)

        with self.assertRaises(ValidationError):
            approve_blocker_closure_plan(plan, self.admin)

        result = execute_readiness_closure_plan(plan, self.admin, auto_accept_local_only=True)
        plan.refresh_from_db()
        blocker.refresh_from_db()
        self.assertEqual(blocker.status, StagingReadinessBlocker.Status.ACCEPTED_RISK)
        self.assertEqual(plan.remaining_critical_count, 0)
        self.assertEqual(result["gate"]["status"], "warning")
        approved = approve_blocker_closure_plan(plan, self.admin, reason="All critical blockers handled for local readiness.")
        self.assertEqual(approved.status, ReadinessBlockerClosurePlan.Status.APPROVED)

        with self.assertRaises(ValidationError):
            reject_blocker_closure_plan(plan, self.admin, "")

    def test_item_accept_defer_and_not_applicable_validation(self):
        blocker = self._blocker("FPF-READY-PREFLIGHT-CRITICAL-ITEMS")
        with self.assertRaises(ValidationError):
            accept_blocker_risk(blocker, self.admin, "", timezone.now() + timedelta(days=30))
        with self.assertRaises(ValidationError):
            accept_blocker_risk(blocker, self.admin, "Reason without expiry", None)

        plan = create_blocker_closure_plan(self.admin)
        item = seed_blocker_closure_items(plan, actor=self.admin)[0]
        item = update_blocker_closure_item(
            item,
            self.admin,
            {
                "handling_mode": ReadinessBlockerClosureItem.HandlingMode.ACCEPT_RISK,
                "accepted_risk_reason": "Local staging only; real staging must revisit.",
                "accepted_risk_expires_at": timezone.now() + timedelta(days=30),
            },
        )
        execute_blocker_resolution(item, self.admin)
        item.refresh_from_db()
        self.assertEqual(item.status, ReadinessBlockerClosureItem.Status.COMPLETED)

        blocker2 = self._blocker("FPF-READY-LOCAL-NOT-APPLICABLE", StagingReadinessBlocker.Severity.HIGH)
        with self.assertRaises(ValidationError):
            mark_blocker_not_applicable(blocker2, self.admin, "")
        mark_blocker_not_applicable(blocker2, self.admin, "Not applicable to local staging readiness.")
        blocker2.refresh_from_db()
        self.assertEqual(blocker2.status, StagingReadinessBlocker.Status.NOT_APPLICABLE)

    def test_operational_signoff_resolution_creates_scan_stable_evidence(self):
        blocker, _ = create_or_update_readiness_blocker(
            blocker_reference="FPF-READY-OPERATIONAL-SIGNOFF",
            source=StagingReadinessBlocker.Source.SIGNOFF_PACK,
            title="Operational sign-off is missing",
            description="No signed operational sign-off checklist exists.",
            severity=StagingReadinessBlocker.Severity.HIGH,
            remediation_plan="Complete local operational sign-off.",
            actor=self.admin,
        )
        plan = create_blocker_closure_plan(self.admin)
        seed_blocker_closure_items(plan, actor=self.admin)
        item = plan.items.get(blocker=blocker)
        self.assertEqual(item.handling_mode, ReadinessBlockerClosureItem.HandlingMode.RESOLVE)

        execute_blocker_resolution(item, self.admin)
        self.assertTrue(OperationalSignoffChecklist.objects.filter(status=OperationalSignoffChecklist.Status.SIGNED_OFF).exists())
        scan_staging_readiness_blockers(actor=self.admin)
        blocker.refresh_from_db()
        self.assertEqual(blocker.status, StagingReadinessBlocker.Status.RESOLVED)

    def test_go_no_go_workflow_blocks_unresolved_critical_and_requires_conditions(self):
        self._blocker()
        approval = create_readiness_go_no_go_approval(self.admin)
        submitted = submit_readiness_go_no_go_approval(approval, self.admin)
        self.assertEqual(submitted.status, ReadinessGoNoGoApproval.Status.SUBMITTED)
        with self.assertRaises(ValidationError):
            approve_readiness_go_no_go(submitted, self.admin)
        with self.assertRaises(ValidationError):
            approve_readiness_go_no_go_with_conditions(submitted, self.admin, "")
        with self.assertRaises(ValidationError):
            reject_readiness_go_no_go(submitted, self.admin, "")

        plan = create_blocker_closure_plan(self.admin)
        seed_blocker_closure_items(plan, actor=self.admin)
        execute_readiness_closure_plan(plan, self.admin, auto_accept_local_only=True)
        approval = create_readiness_go_no_go_approval(self.admin)
        approval = submit_readiness_go_no_go_approval(approval, self.admin)
        approval = approve_readiness_go_no_go_with_conditions(approval, self.admin, "Real staging validation remains required.")
        self.assertEqual(approval.status, ReadinessGoNoGoApproval.Status.APPROVED_WITH_CONDITIONS)

    def test_evidence_archive_protected_download_and_audit(self):
        self._blocker()
        plan = create_blocker_closure_plan(self.admin)
        seed_blocker_closure_items(plan, actor=self.admin)
        plan = generate_blocker_closure_evidence_archive(plan, actor=self.admin)
        self.assertTrue(plan.evidence_archive.name.startswith("protected/readiness_closure/"))

        archive_path = Path(plan.evidence_archive.path)
        with zipfile.ZipFile(archive_path) as archive:
            names = set(archive.namelist())
            self.assertIn("README.txt", names)
            self.assertIn("manifest.json", names)
            self.assertIn("blocker_closure_plan.json", names)
            self.assertIn("readiness_gate_before_after.json", names)
            self.assertNotIn(".env", names)
            self.assertNotIn("db.sqlite3", names)

        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("readiness_closure_plan_archive_download", args=[plan.pk])).status_code, 403)
        self.client.logout()
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("readiness_closure_plan_archive_download", args=[plan.pk])).status_code, 200)
        protected_blocker_closure_archive_download(plan, self.admin)
        self.assertTrue(AuditLog.objects.filter(action__icontains="readiness closure evidence archive").exists())

    def test_commands_run(self):
        self._blocker()
        out = StringIO()
        call_command("readiness_blocker_detail", "--format", "json", stdout=out)
        self.assertIn("FPF-READY-PREFLIGHT-FAILED", out.getvalue())

        plan = create_blocker_closure_plan(self.admin)
        seed_blocker_closure_items(plan, actor=self.admin)
        out = StringIO()
        call_command("execute_readiness_closure_plan", "--plan", plan.plan_reference, "--auto-accept-local-only", "--format", "json", stdout=out)
        self.assertIn(plan.plan_reference, out.getvalue())

        for command in ["readiness_closure_status", "rerun_readiness_gate", "create_readiness_go_no_go"]:
            call_command(command, stdout=StringIO())

    def test_regression_routes_still_load(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("ledger_list")).status_code, 200)
        self.assertEqual(self.client.get("/phase1/").status_code, 410)
        self.assertEqual(self.client.get(reverse("global_search"), {"q": "readiness"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("user_settings")).status_code, 200)
        self.assertEqual(self.client.get(reverse("production_simulation_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("deployment_hardening_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_deployment_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_readiness_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("health_check")).status_code, 200)
        self.assertEqual(run_staging_readiness_gate()["status"] in {"passed", "warning", "failed"}, True)
