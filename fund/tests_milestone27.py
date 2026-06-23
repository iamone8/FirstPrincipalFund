import shutil
import tempfile
import zipfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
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
    LedgerTransaction,
    ProductionSimulationCheck,
    ProductionSimulationRun,
    RoutePermissionCheckRun,
    StagingDeploymentDecision,
    StagingDeploymentDryRun,
    StagingDeploymentStep,
    StagingEnvironmentProfile,
    StagingReleaseArtifact,
)
from fund.production_simulation import create_production_simulation_run, seed_default_simulation_checks
import fund.staging_deployment as staging_deployment_module
from fund.staging_deployment import (
    can_manage_staging_deployment,
    can_view_staging_deployment,
    create_staging_deployment_dry_run,
    create_staging_environment_profile,
    detect_large_static_files,
    detect_tracked_forbidden_files,
    generate_staging_evidence_archive,
    protected_staging_artifact_download,
    run_staging_deployment_dry_run,
    seed_staging_deployment_steps,
    validate_git_source_handoff,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone27StagingDeploymentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m27@firstprincipalfund.local", "Auditor", "FPF-M27-A")
        cls.treasurer = cls._create_profile_user("treasurer.m27@firstprincipalfund.local", "Treasurer", "FPF-M27-T")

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
        return create_staging_environment_profile(
            self.admin,
            {
                "name": "Test Staging Profile",
                "environment_type": StagingEnvironmentProfile.EnvironmentType.LOCAL_STAGING,
                "status": StagingEnvironmentProfile.Status.READY_FOR_VALIDATION,
                "domain_placeholder": "staging.example.com",
                "allowed_hosts_preview": "staging.example.com",
                "csrf_trusted_origins_preview": "https://staging.example.com",
                "database_url_redacted": "postgresql://fpf_user:***@db:5432/first_principal_fund_staging",
                "email_backend_summary": "SMTP sandbox placeholder",
                "smtp_config_status": StagingEnvironmentProfile.CheckStatus.PASSED,
                "protected_media_root_preview": "/app/media/protected",
                "backup_root_preview": "/app/backups",
                "static_root_preview": "/app/staticfiles",
                "media_root_preview": "/app/media",
                "notes": "Test profile.",
            },
        )

    def _fast_git_result(self):
        return {
            "status": "warning",
            "branch": "main",
            "commit": "test",
            "remote_origin": "https://github.com/example/first-principal-fund.git",
            "remote_is_github": True,
            "working_tree_summary": "test source handoff",
            "working_tree_dirty": False,
            "forbidden_files": [],
            "large_files": [
                {
                    "path": "static/videos/login_background.mp4",
                    "size_bytes": 68 * 1024 * 1024,
                    "severity": "warning",
                    "message": "Above GitHub normal browser warning threshold",
                }
            ],
            "missing_required_files": [],
            "failures": [],
            "warnings": ["Large static file warning retained for test."],
            "example_env_files_allowed": [".env.example", ".env.production.example", ".env.staging.example"],
            "tracked_file_count": 10,
        }

    def _fast_git_patches(self):
        step_checks = dict(staging_deployment_module.STEP_CHECKS)
        step_checks["STAGE-GIT-SOURCE"] = self._fast_git_result
        return patch.multiple(
            staging_deployment_module,
            STEP_CHECKS=step_checks,
            validate_git_source_handoff=self._fast_git_result,
        )

    def test_git_source_handoff_detection_is_local_and_pattern_based(self):
        result = validate_git_source_handoff()
        self.assertIn(result["status"], {"passed", "warning", "failed"})
        self.assertIn("branch", result)
        self.assertIn("forbidden_files", result)

        forbidden = detect_tracked_forbidden_files([".env", ".env.example", ".sqlite_deps/pkg.py", "db.sqlite3", "static/app.css"])
        self.assertIn(".env", forbidden)
        self.assertIn(".sqlite_deps/pkg.py", forbidden)
        self.assertIn("db.sqlite3", forbidden)
        self.assertNotIn(".env.example", forbidden)

        large = detect_large_static_files(paths=[("static/videos/login_background.mp4", 101 * 1024 * 1024)])
        self.assertEqual(large[0]["severity"], "critical")

    def test_permissions_routes_search_and_auditor_read_only(self):
        profile = self._profile()
        self.assertTrue(can_view_staging_deployment(self.admin))
        self.assertTrue(can_view_staging_deployment(self.auditor))
        self.assertTrue(can_manage_staging_deployment(self.admin))
        self.assertFalse(can_manage_staging_deployment(self.auditor))
        self.assertFalse(can_view_staging_deployment(self.member))

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_deployment_dashboard")).status_code, 200)
        self.assertContains(self.client.get(reverse("dashboard")), "Staging Dry Run")
        response = self.client.get(reverse("global_search"), {"q": profile.profile_reference})
        self.assertContains(response, "Staging Deployment")
        self.client.logout()

        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_deployment_dashboard")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard")), "Staging Dry Run")
        response = self.client.get(reverse("global_search"), {"q": profile.profile_reference})
        self.assertNotContains(response, "Staging Deployment")
        self.client.logout()

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_deployment_dashboard")).status_code, 200)
        self.assertNotContains(self.client.get(reverse("staging_deployment_dashboard")), "New Dry Run")
        self.assertEqual(self.client.get(reverse("staging_profile_new")).status_code, 403)

    def test_profile_dry_run_steps_and_no_financial_mutation(self):
        profile = self._profile()
        before_ledger = LedgerTransaction.objects.count()
        dry_run = create_staging_deployment_dry_run(self.admin, profile, {"title": "Regression dry run"})
        self.assertGreaterEqual(dry_run.steps.count(), 10)
        seed_staging_deployment_steps(dry_run, actor=self.admin)
        self.assertGreaterEqual(dry_run.steps.count(), 10)
        with self._fast_git_patches():
            dry_run = run_staging_deployment_dry_run(dry_run, actor=self.admin)
        self.assertIn(dry_run.status, {StagingDeploymentDryRun.Status.PASSED, StagingDeploymentDryRun.Status.PASSED_WITH_WARNINGS, StagingDeploymentDryRun.Status.FAILED})
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertTrue(StagingDeploymentDecision.objects.filter(dry_run=dry_run).exists())

        failed = dry_run.steps.create(
            step_reference="STAGE-TEST-CRITICAL",
            sequence=999,
            category=StagingDeploymentStep.Category.OTHER,
            title="Forced critical failure",
            status=StagingDeploymentStep.Status.FAILED,
            severity=StagingDeploymentStep.Severity.CRITICAL,
        )
        dry_run.refresh_from_db()
        self.assertEqual(failed.status, StagingDeploymentStep.Status.FAILED)

    def test_artifact_generation_protected_download_and_zip_contents(self):
        dry_run = create_staging_deployment_dry_run(self.admin, self._profile(), {"title": "Archive dry run"})
        with self._fast_git_patches():
            dry_run = run_staging_deployment_dry_run(dry_run, actor=self.admin)
        before_ledger = LedgerTransaction.objects.count()
        with self._fast_git_patches():
            artifact = generate_staging_evidence_archive(dry_run, actor=self.admin)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertEqual(artifact.status, StagingReleaseArtifact.Status.COMPLETED)
        self.assertTrue(artifact.file.name.startswith("protected/staging_artifacts/"))
        with zipfile.ZipFile(artifact.file.path) as zip_file:
            names = set(zip_file.namelist())
            self.assertIn("README.txt", names)
            self.assertIn("manifest.json", names)
            self.assertIn("git_source_status.json", names)
            self.assertIn("staging_dry_run_steps.csv", names)
            joined = "\n".join(names)
            self.assertNotIn(".env", joined)
            manifest = zip_file.read("manifest.json").decode()
            self.assertIn("protected media contents", manifest)

        with self.assertRaises(Exception):
            protected_staging_artifact_download(artifact, self.member)
        file_obj = protected_staging_artifact_download(artifact, self.admin)
        self.assertTrue(file_obj)
        artifact.refresh_from_db()
        self.assertEqual(artifact.status, StagingReleaseArtifact.Status.DOWNLOADED)
        self.assertTrue(AuditLog.objects.filter(action="staging artifact downloaded").exists())

    def test_commands_seed_status_reports_and_route_matrix(self):
        call_command("seed_milestone27_demo", verbosity=0)
        call_command("seed_milestone27_demo", verbosity=0)
        self.assertEqual(StagingEnvironmentProfile.objects.filter(profile_reference="FPF-STAGE-PROFILE-LOCAL").count(), 1)
        self.assertEqual(StagingDeploymentDryRun.objects.filter(dry_run_reference="FPF-STAGE-RUN-M27-DEMO").count(), 1)

        call_command("git_source_handoff_check", stdout=StringIO())
        call_command("staging_env_template_check", stdout=StringIO())
        call_command("staging_deployment_status", stdout=StringIO())
        with self._fast_git_patches():
            call_command("staging_deployment_dry_run", "--profile", "Local Staging Dry Run", stdout=StringIO())
            latest = StagingDeploymentDryRun.objects.first()
            call_command("generate_staging_artifact", "--dry-run", latest.dry_run_reference, stdout=StringIO())
            call_command("generate_staging_artifact", "--latest", stdout=StringIO())

        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("staging_reports"), {"report_type": "dry-runs", "download": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="staging deployment report exported").exists())

        call_command("route_permission_check", stdout=StringIO())
        route_run = RoutePermissionCheckRun.objects.latest("created_at")
        paths = [row["path"] for row in route_run.results]
        self.assertIn("/staging-deployment/", paths)
        self.assertIn("/staging-deployment/profiles/", paths)
        self.assertIn("/staging-deployment/dry-runs/", paths)
        member_rows = [row for row in route_run.results if row["path"] == "/staging-deployment/" and row["role"] == "Founder Member"]
        self.assertTrue(member_rows)
        self.assertEqual(member_rows[0]["actual"], 403)
        self.assertTrue(any(row[1] == "/staging-deployment/" for row in ROUTE_PERMISSION_MATRIX))

    def test_acceptance_and_simulation_include_staging(self):
        seed_acceptance_packs(actor=self.admin, fund=self.fund)
        self.assertTrue(AcceptanceTestPack.objects.filter(title="Milestone 27 Staging Deployment Dry Run Acceptance Pack").exists())

        dry_run = StagingDeploymentDryRun.objects.create(
            dry_run_reference="FPF-STAGE-RUN-SIMTEST",
            staging_profile=self._profile(),
            title="Simulation referenced dry run",
            status=StagingDeploymentDryRun.Status.PASSED,
            overall_summary="Passed for simulation reference.",
        )
        run = create_production_simulation_run(self.admin, {"fund": self.fund, "title": "Simulation staging integration"})
        seed_default_simulation_checks(run, actor=self.admin)
        self.assertTrue(run.checks.filter(check_reference="SIM-STAGING-DRY-RUN").exists())
        self.assertEqual(dry_run.status, StagingDeploymentDryRun.Status.PASSED)

    def test_regression_routes_still_load(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("ledger_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("phase1_dashboard")).status_code, 410)
        self.assertEqual(self.client.get(reverse("global_search"), {"q": "fund"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("user_settings")).status_code, 200)
        self.assertEqual(self.client.get(reverse("production_simulation_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("deployment_hardening_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("health_check")).status_code, 200)
