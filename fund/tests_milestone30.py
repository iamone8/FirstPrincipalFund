import shutil
import tempfile
import zipfile
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.acceptance import ROUTE_PERMISSION_MATRIX, seed_acceptance_packs
from fund.models import (
    AcceptanceTestPack,
    AuditLog,
    Fund,
    StagingBackupRestoreDrill,
    StagingDeploymentApproval,
    StagingDeploymentRehearsal,
    StagingDeploymentRehearsalDecision,
    StagingDeploymentRehearsalStep,
    StagingRemoteEnvironmentCheck,
    StagingServerProfile,
    StagingSmokeTestRun,
)
from fund.staging_activation import (
    approve_staging_deployment_with_conditions,
    can_manage_staging_activation,
    can_view_staging_activation,
    create_staging_backup_restore_drill,
    create_staging_deployment_approval,
    create_staging_deployment_rehearsal,
    create_staging_remote_environment_check,
    create_staging_server_profile,
    create_staging_smoke_test_run,
    generate_staging_deployment_evidence_archive,
    protected_staging_deployment_archive_download,
    run_staging_backup_restore_drill,
    run_staging_deployment_rehearsal,
    run_staging_remote_environment_check,
    run_staging_smoke_tests,
    seed_staging_rehearsal_steps,
    submit_staging_deployment_approval,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone30StagingActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m30@firstprincipalfund.local", "Auditor", "FPF-M30-A")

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

    def _profile(self):
        return create_staging_server_profile(
            self.admin,
            {
                "name": "Test Local VPS Rehearsal",
                "environment_type": StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL,
                "status": StagingServerProfile.Status.READY_FOR_REHEARSAL,
                "staging_domain_placeholder": "staging.example.invalid",
                "server_host_redacted": "staging-host-placeholder",
                "github_repo_url_redacted": "https://github.com/example/first-principal-fund.git",
                "database_mode": StagingServerProfile.DatabaseMode.LOCAL_REHEARSAL,
            },
        )

    def _rehearsal(self):
        profile = self._profile()
        rehearsal = create_staging_deployment_rehearsal(
            self.admin,
            profile,
            {"title": "Test Staging Activation Rehearsal", "mode": StagingDeploymentRehearsal.Mode.PLAN_ONLY},
        )
        seed_staging_rehearsal_steps(rehearsal, actor=self.admin)
        return run_staging_deployment_rehearsal(rehearsal, actor=self.admin)

    def test_permissions_routes_search_acceptance_matrix(self):
        profile = self._profile()
        self.assertTrue(can_view_staging_activation(self.admin))
        self.assertTrue(can_manage_staging_activation(self.admin))
        self.assertTrue(can_view_staging_activation(self.auditor))
        self.assertFalse(can_manage_staging_activation(self.auditor))
        self.assertFalse(can_view_staging_activation(self.member))

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_activation_dashboard")).status_code, 200)
        self.assertContains(self.client.get(reverse("global_search"), {"q": profile.profile_reference}), profile.profile_reference)

        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_activation_dashboard")).status_code, 403)

        self.client.logout()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_activation_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_server_profile_new")).status_code, 403)

        matrix_names = {row[0] for row in ROUTE_PERMISSION_MATRIX}
        self.assertIn("staging_activation", matrix_names)
        self.assertIn("staging_activation_approvals", matrix_names)

        result = seed_acceptance_packs(actor=self.admin, fund=self.fund)
        self.assertGreaterEqual(result["case_created"] + result["case_updated"], 1)
        self.assertTrue(AcceptanceTestPack.objects.filter(title="Milestone 30 Real Staging VPS Activation Acceptance Pack").exists())

    def test_profile_rejects_secrets_and_external_users(self):
        with self.assertRaises(ValidationError):
            create_staging_server_profile(
                self.admin,
                {
                    "name": "Unsafe profile",
                    "environment_type": StagingServerProfile.EnvironmentType.STAGING_VPS_PLANNED,
                    "github_repo_url_redacted": "https://example.invalid/repo.git?PASSWORD=secret",
                },
            )
        with self.assertRaises(ValidationError):
            create_staging_server_profile(
                self.admin,
                {
                    "name": "External users profile",
                    "environment_type": StagingServerProfile.EnvironmentType.STAGING_VPS_PLANNED,
                    "external_users_allowed": True,
                },
            )

    def test_rehearsal_steps_archive_and_protected_download(self):
        rehearsal = self._rehearsal()
        self.assertGreaterEqual(rehearsal.steps.count(), 10)
        self.assertFalse(rehearsal.execute_remote)
        self.assertTrue(StagingDeploymentRehearsalDecision.objects.filter(rehearsal=rehearsal).exists())

        generate_staging_deployment_evidence_archive(rehearsal, actor=self.admin)
        rehearsal.refresh_from_db()
        self.assertTrue(rehearsal.evidence_archive)
        self.assertTrue(rehearsal.evidence_archive_checksum_sha256)

        protected_file = protected_staging_deployment_archive_download(rehearsal, self.admin)
        with zipfile.ZipFile(protected_file.path) as archive:
            names = set(archive.namelist())
        self.assertIn("README.txt", names)
        self.assertIn("manifest.json", names)
        self.assertIn("staging_rehearsal_steps.csv", names)
        self.assertFalse(any(name.startswith(".env") for name in names))

    def test_remote_smoke_backup_and_approval_workflow(self):
        rehearsal = self._rehearsal()
        profile = rehearsal.staging_server_profile

        remote = create_staging_remote_environment_check(self.admin, profile, {"rehearsal": rehearsal})
        remote = run_staging_remote_environment_check(remote, actor=self.admin)
        self.assertIn(remote.status, [StagingRemoteEnvironmentCheck.Status.PASSED, StagingRemoteEnvironmentCheck.Status.PASSED_WITH_WARNINGS])
        self.assertFalse(remote.execute_remote)

        smoke = create_staging_smoke_test_run(self.admin, rehearsal, {"base_url": "http://localhost:8000"})
        smoke = run_staging_smoke_tests(smoke, actor=self.admin)
        self.assertIn(smoke.status, [StagingSmokeTestRun.Status.PASSED, StagingSmokeTestRun.Status.PASSED_WITH_WARNINGS, StagingSmokeTestRun.Status.FAILED])

        drill = create_staging_backup_restore_drill(
            self.admin,
            rehearsal,
            {"backup_source": "latest-local-backup", "restore_target": "disposable-local-target"},
        )
        drill = run_staging_backup_restore_drill(drill, actor=self.admin)
        self.assertIn(drill.status, [StagingBackupRestoreDrill.Status.PASSED, StagingBackupRestoreDrill.Status.PASSED_WITH_WARNINGS])
        self.assertFalse(drill.destructive_restore_used)

        approval = create_staging_deployment_approval(self.admin, rehearsal, {"title": "Test Staging Approval"})
        submit_staging_deployment_approval(approval, self.admin)
        approval.refresh_from_db()
        self.assertEqual(approval.status, StagingDeploymentApproval.Status.SUBMITTED)
        self.assertFalse(approval.external_users_allowed)
        if approval.open_critical_count:
            with self.assertRaises(ValidationError):
                approve_staging_deployment_with_conditions(approval, self.admin, "Critical blockers remain.")
        else:
            approve_staging_deployment_with_conditions(approval, self.admin, "Local staging activation only.")
            approval.refresh_from_db()
            self.assertEqual(approval.status, StagingDeploymentApproval.Status.APPROVED_WITH_CONDITIONS)
        self.assertTrue(AuditLog.objects.filter(model_name="StagingDeploymentApproval", object_id=str(approval.pk)).exists())

    def test_management_commands(self):
        out = StringIO()
        call_command("seed_milestone30_demo", "--generate-archive", stdout=out)
        self.assertIn("Milestone 30 demo seeded", out.getvalue())
        self.assertTrue(StagingDeploymentRehearsal.objects.filter(evidence_archive__gt="").exists())

        status = StringIO()
        call_command("staging_activation_status", stdout=status)
        self.assertIn("Latest rehearsal", status.getvalue())

        report = StringIO()
        call_command("create_staging_activation_approval", "--conditional", stdout=report)
        self.assertIn("critical=", report.getvalue())
