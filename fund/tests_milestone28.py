import shutil
import tempfile
import zipfile
from datetime import timedelta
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
    RoutePermissionCheckRun,
    SourceHandoffSnapshot,
    StagingReadinessBlocker,
    StagingReadinessDecision,
    StagingReadinessPack,
)
import fund.staging_readiness as staging_readiness_module
from fund.staging_readiness import (
    accept_readiness_blocker_risk,
    can_manage_staging_readiness,
    can_view_staging_readiness,
    check_large_static_asset_decision,
    create_or_update_readiness_blocker,
    create_source_handoff_snapshot,
    create_staging_readiness_pack,
    defer_readiness_blocker,
    generate_staging_readiness_pack,
    protected_staging_readiness_archive_download,
    resolve_readiness_blocker,
    run_staging_readiness_gate,
    scan_staging_readiness_blockers,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone28StagingReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m28@firstprincipalfund.local", "Auditor", "FPF-M28-A")
        cls.treasurer = cls._create_profile_user("treasurer.m28@firstprincipalfund.local", "Treasurer", "FPF-M28-T")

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

    def _source_result(self, *, status="warning", forbidden=None, dirty=False):
        return {
            "status": status,
            "branch": "main",
            "commit": "abc123",
            "remote_origin": "https://github.com/example/first-principal-fund.git",
            "remote_is_github": True,
            "working_tree_summary": "clean" if not dirty else "1 tracked file modified",
            "working_tree_dirty": dirty,
            "forbidden_files": forbidden or [],
            "large_files": [
                {
                    "path": "static/videos/login_background.mp4",
                    "size_bytes": 68 * 1024 * 1024,
                    "severity": "warning",
                    "message": "Above GitHub normal browser warning threshold",
                }
            ],
            "missing_required_files": [],
            "failures": ["Forbidden tracked files detected."] if forbidden else [],
            "warnings": ["Large static file warning retained for test."],
            "example_env_files_allowed": [".env.example", ".env.production.example", ".env.staging.example"],
            "tracked_file_count": 20,
        }

    def _readiness_patches(self, result=None):
        return patch.multiple(
            staging_readiness_module,
            validate_git_source_handoff=lambda: result or self._source_result(),
            detect_large_static_files=lambda paths=None: [
                {
                    "path": "static/videos/login_background.mp4",
                    "size_bytes": 68 * 1024 * 1024,
                    "severity": "warning",
                    "message": "Above GitHub normal browser warning threshold",
                }
            ],
        )

    def test_permissions_routes_search_and_auditor_read_only(self):
        self.assertTrue(can_view_staging_readiness(self.admin))
        self.assertTrue(can_view_staging_readiness(self.auditor))
        self.assertTrue(can_manage_staging_readiness(self.admin))
        self.assertFalse(can_manage_staging_readiness(self.auditor))
        self.assertFalse(can_view_staging_readiness(self.member))

        blocker, _ = create_or_update_readiness_blocker(
            blocker_reference="FPF-READY-TEST-SEARCH",
            source=StagingReadinessBlocker.Source.OTHER,
            title="Searchable readiness blocker",
            description="Staging readiness search test.",
            actor=self.admin,
        )

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_readiness_dashboard")).status_code, 200)
        self.assertContains(self.client.get(reverse("dashboard")), "Staging Readiness")
        response = self.client.get(reverse("global_search"), {"q": blocker.blocker_reference})
        self.assertContains(response, "Staging Readiness")
        self.client.logout()

        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_readiness_dashboard")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard")), "Staging Readiness")
        response = self.client.get(reverse("global_search"), {"q": blocker.blocker_reference})
        self.assertNotContains(response, "Staging Readiness")
        self.client.logout()

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_readiness_dashboard")).status_code, 200)
        self.assertNotContains(self.client.get(reverse("staging_readiness_dashboard")), "Run Scan")
        self.assertEqual(self.client.get(reverse("staging_readiness_source_handoff_new")).status_code, 403)

    def test_source_snapshot_and_blocker_lifecycle_are_auditable(self):
        before_ledger = LedgerTransaction.objects.count()
        with self._readiness_patches():
            snapshot = create_source_handoff_snapshot(self.admin, notes="test snapshot")
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertEqual(snapshot.status, SourceHandoffSnapshot.Status.PASSED_WITH_WARNINGS)
        self.assertEqual(snapshot.large_static_files_count, 1)
        self.assertTrue(StagingReadinessDecision.objects.filter(source_snapshot=snapshot).exists())

        blocker, created = create_or_update_readiness_blocker(
            blocker_reference="FPF-READY-LIFECYCLE",
            source=StagingReadinessBlocker.Source.OTHER,
            title="Lifecycle blocker",
            description="Lifecycle test",
            severity=StagingReadinessBlocker.Severity.HIGH,
            remediation_plan="Resolve through readiness workflow.",
            actor=self.admin,
        )
        self.assertTrue(created)
        accepted = accept_readiness_blocker_risk(blocker, self.admin, "Accepted for local test only.", expires_at=timezone.now() + timedelta(days=1))
        self.assertEqual(accepted.status, StagingReadinessBlocker.Status.ACCEPTED_RISK)
        deferred = defer_readiness_blocker(accepted, self.admin, "Deferred for regression test.", expires_at=timezone.now() + timedelta(days=1))
        self.assertEqual(deferred.status, StagingReadinessBlocker.Status.DEFERRED)
        resolved = resolve_readiness_blocker(deferred, self.admin, "Resolved by test evidence.", evidence_reference="TEST-EVIDENCE")
        self.assertEqual(resolved.status, StagingReadinessBlocker.Status.RESOLVED)
        self.assertTrue(StagingReadinessDecision.objects.filter(blocker=resolved).count() >= 4)
        self.assertTrue(AuditLog.objects.filter(action__icontains="staging readiness blocker").exists())

    def test_scan_and_large_static_asset_decision_do_not_mutate_financial_records(self):
        before_ledger = LedgerTransaction.objects.count()
        with self._readiness_patches(self._source_result(status="failed", forbidden=[".env"])):
            result = scan_staging_readiness_blockers(actor=self.admin)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertGreaterEqual(result["open_critical_count"], 1)
        self.assertTrue(StagingReadinessBlocker.objects.filter(blocker_reference="FPF-READY-GIT-FORBIDDEN").exists())

        with self._readiness_patches():
            decision = check_large_static_asset_decision(actor=self.admin, decision="keep_in_git", reason="Keep in Git for local test.")
        self.assertEqual(decision.status, StagingReadinessBlocker.Status.RESOLVED)
        self.assertIn("decision=keep_in_git", decision.evidence_reference)

    def test_pack_archive_is_protected_and_excludes_sensitive_paths(self):
        with self._readiness_patches():
            create_source_handoff_snapshot(self.admin)
        blocker, _ = create_or_update_readiness_blocker(
            blocker_reference="FPF-READY-PACK-WARNING",
            source=StagingReadinessBlocker.Source.OTHER,
            title="Pack warning blocker",
            severity=StagingReadinessBlocker.Severity.WARNING,
            actor=self.admin,
        )
        resolve_readiness_blocker(blocker, self.admin, "Resolved for archive test.")
        pack = create_staging_readiness_pack(self.admin, title="Archive readiness pack")
        with self._readiness_patches():
            pack = generate_staging_readiness_pack(pack, actor=self.admin, generate_archive=True)
        self.assertTrue(pack.evidence_archive.name.startswith("protected/staging_readiness/"))
        self.assertTrue(pack.evidence_archive_checksum_sha256)
        with zipfile.ZipFile(pack.evidence_archive.path) as zip_file:
            names = set(zip_file.namelist())
            self.assertIn("README.txt", names)
            self.assertIn("manifest.json", names)
            self.assertIn("source_handoff_snapshot.json", names)
            self.assertIn("large_static_asset_decision.json", names)
            self.assertIn("staging_readiness_blockers.csv", names)
            joined = "\n".join(names)
            self.assertNotIn(".env", joined)
            manifest = zip_file.read("manifest.json").decode()
            self.assertIn("member-sensitive data", manifest)

        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_readiness_pack_archive_download", args=[pack.pk])).status_code, 403)
        self.client.logout()
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("staging_readiness_pack_archive_download", args=[pack.pk])).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="staging readiness evidence archive downloaded").exists())

    def test_pack_approval_blocks_open_critical_gate(self):
        create_or_update_readiness_blocker(
            blocker_reference="FPF-READY-CRITICAL-GATE",
            source=StagingReadinessBlocker.Source.OTHER,
            title="Critical gate blocker",
            severity=StagingReadinessBlocker.Severity.CRITICAL,
            actor=self.admin,
        )
        pack = create_staging_readiness_pack(self.admin, title="Gate pack")
        with self._readiness_patches():
            pack = generate_staging_readiness_pack(pack, actor=self.admin)
        self.assertEqual(pack.status, StagingReadinessPack.Status.FAILED)
        gate = run_staging_readiness_gate(fail_on_critical=True)
        self.assertEqual(gate["status"], "failed")

    def test_commands_seed_reports_and_route_matrix(self):
        with self._readiness_patches():
            call_command("seed_milestone28_demo", stdout=StringIO())
            call_command("staging_readiness_status", stdout=StringIO())
            call_command("source_handoff_snapshot", stdout=StringIO())
            call_command("staging_readiness_scan", stdout=StringIO())
            call_command("large_static_asset_decision", "--decision", "keep_in_git", stdout=StringIO())
            call_command("generate_staging_readiness_pack", "--generate-archive", stdout=StringIO())
            call_command("staging_readiness_gate", stdout=StringIO())

        self.assertTrue(SourceHandoffSnapshot.objects.exists())
        self.assertTrue(StagingReadinessPack.objects.exists())
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("staging_readiness_reports"), {"report_type": "blockers", "download": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="staging readiness report exported").exists())

        seed_acceptance_packs(actor=self.admin, fund=self.fund)
        self.assertTrue(AcceptanceTestPack.objects.filter(title="Milestone 28 Staging Readiness Acceptance Pack").exists())

        call_command("route_permission_check", stdout=StringIO())
        route_run = RoutePermissionCheckRun.objects.latest("created_at")
        paths = [row["path"] for row in route_run.results]
        self.assertIn("/staging-readiness/", paths)
        self.assertIn("/staging-readiness/source-handoff/", paths)
        member_rows = [row for row in route_run.results if row["path"] == "/staging-readiness/" and row["role"] == "Founder Member"]
        self.assertTrue(member_rows)
        self.assertEqual(member_rows[0]["actual"], 403)
        self.assertTrue(any(row[1] == "/staging-readiness/" for row in ROUTE_PERMISSION_MATRIX))

    def test_regression_routes_still_load(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("ledger_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("phase1_dashboard")).status_code, 410)
        self.assertEqual(self.client.get(reverse("staging_deployment_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("deployment_hardening_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("production_simulation_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_readiness_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_readiness_blocker_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_readiness_source_handoff")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_readiness_pack_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_readiness_reports")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staging_readiness_runbook")).status_code, 200)
