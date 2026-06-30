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
from fund.local_access_windows import (
    accept_window_risk,
    add_allowed_user,
    approve_local_access_window,
    can_manage_local_access_windows,
    can_view_local_access_windows,
    close_local_access_window,
    create_backup_evidence,
    create_cloudflare_access_evidence,
    create_local_access_window,
    create_local_hosting_profile,
    create_notification,
    finalise_local_access_window,
    generate_local_access_window_archive,
    local_online_settings_check_payload,
    open_local_access_window,
    protected_local_access_window_archive_download,
    run_local_access_window_preflight,
)
from fund.models import (
    AcceptanceTestPack,
    AuditLog,
    CloudflareAccessEvidence,
    Fund,
    LocalAccessWindow,
    LocalAccessWindowBackupEvidence,
    LocalAccessWindowDecision,
    LocalAccessWindowEvidenceArchive,
    LocalAccessWindowNotification,
    LocalAccessWindowPreflightRun,
    LocalHostingProfile,
)


SAFE_LOCAL_ONLINE_SETTINGS = {
    "DEBUG": False,
    "ALLOWED_HOSTS": ["portal.firstprincipalfund.co.uk", "localhost", "127.0.0.1", "testserver"],
    "CSRF_TRUSTED_ORIGINS": ["https://portal.firstprincipalfund.co.uk"],
    "SESSION_COOKIE_SECURE": True,
    "CSRF_COOKIE_SECURE": True,
    "SECURE_PROXY_SSL_HEADER": ("HTTP_X_FORWARDED_PROTO", "https"),
    "SECURITY_DEVELOPMENT_2FA_BYPASS": False,
    "EXTERNAL_USERS_ALLOWED": False,
    "LOCAL_ACCESS_WINDOW_MODE": True,
    "LOCAL_ACCESS_WINDOW_HOSTNAME": "portal.firstprincipalfund.co.uk",
    "LOCAL_ACCESS_WINDOW_TUNNEL_NAME": "fpf-local-access-window",
    "LOCAL_ACCESS_WINDOW_ACCESS_APP_NAME": "First Principal Fund Portal",
    "LOCAL_ACCESS_WINDOW_LOCAL_SERVICE_URL": "http://localhost:8000",
}


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone31LocalAccessWindowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m31@firstprincipalfund.local", "Auditor", "FPF-M31-A")
        cls.applicant = cls.User.objects.create_user(
            email="applicant.m31@firstprincipalfund.local",
            username="applicant.m31",
            password="Founders!2026",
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
            date_joined_fund=timezone.localdate(),
        )
        return user

    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.settings_override = override_settings(MEDIA_ROOT=self.tmpdir / "media", PROTECTED_MEDIA_ROOT=self.tmpdir / "media" / "protected", BACKUP_ROOT=self.tmpdir / "backups")
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.tmpdir, ignore_errors=True))

    def _prepared_window(self):
        profile = create_local_hosting_profile(self.admin, {"name": "M31 Test Profile"})
        evidence = create_cloudflare_access_evidence(self.admin, profile, {"approved_user_count": 1})
        window = create_local_access_window(self.admin, profile, {"title": "M31 Test Window", "cloudflare_access_evidence": evidence})
        add_allowed_user(self.admin, window, user=self.member, email=self.member.email)
        create_backup_evidence(self.admin, window, LocalAccessWindowBackupEvidence.Phase.PRE_WINDOW, {"backup_file_reference": "safe-pre-backup-reference"})
        create_notification(self.admin, window, LocalAccessWindowNotification.NotificationType.WINDOW_OPENING)
        return window

    def test_profile_access_evidence_and_settings_example_are_safe(self):
        profile = create_local_hosting_profile(self.admin, {"name": "Safe Profile", "hostname": "portal.firstprincipalfund.co.uk"})
        evidence = create_cloudflare_access_evidence(self.admin, profile, {"approved_user_count": 2})
        self.assertEqual(profile.tunnel_name, "fpf-local-access-window")
        self.assertEqual(evidence.status, CloudflareAccessEvidence.Status.VERIFIED)
        self.assertTrue(evidence.wildcard_email_rule_confirmed_absent)

        env_example = Path(".env.local_online.example")
        self.assertTrue(env_example.exists())
        text = env_example.read_text(encoding="utf-8")
        self.assertIn("LOCAL_ACCESS_WINDOW_HOSTNAME=portal.firstprincipalfund.co.uk", text)
        self.assertNotIn("CLOUDFLARE_API_TOKEN=", text)
        self.assertNotIn("TUNNEL_TOKEN=", text)

        with self.assertRaises(ValidationError):
            create_local_hosting_profile(self.admin, {"notes": "CLOUDFLARE_API_TOKEN=unsafe"})

    @override_settings(**SAFE_LOCAL_ONLINE_SETTINGS)
    def test_window_lifecycle_preflight_open_close_archive_finalise(self):
        window = self._prepared_window()
        preflight = run_local_access_window_preflight(window, actor=self.admin)
        self.assertEqual(preflight.status, LocalAccessWindowPreflightRun.Status.PASSED)

        approve_local_access_window(window, self.admin, "Approved test window.")
        window.refresh_from_db()
        self.assertEqual(window.status, LocalAccessWindow.Status.READY_TO_OPEN)

        with self.assertRaises(ValidationError):
            open_local_access_window(window, self.admin, manual_tunnel_running_confirmed=False)
        open_local_access_window(window, self.admin, manual_tunnel_running_confirmed=True)
        window.refresh_from_db()
        self.assertEqual(window.status, LocalAccessWindow.Status.OPEN)
        self.assertTrue(window.tunnel_running_confirmed)

        create_backup_evidence(self.admin, window, LocalAccessWindowBackupEvidence.Phase.POST_WINDOW, {"backup_file_reference": "safe-post-backup-reference"})
        with self.assertRaises(ValidationError):
            close_local_access_window(window, self.admin, manual_tunnel_stopped_confirmed=False, incidents_reviewed=True)
        close_local_access_window(window, self.admin, manual_tunnel_stopped_confirmed=True, incidents_reviewed=True)
        window.refresh_from_db()
        self.assertEqual(window.status, LocalAccessWindow.Status.CLOSED)
        self.assertTrue(window.tunnel_stopped_confirmed)

        archive = generate_local_access_window_archive(window, actor=self.admin)
        finalise_local_access_window(window, self.admin)
        window.refresh_from_db()
        self.assertEqual(window.status, LocalAccessWindow.Status.FINALISED)
        self.assertTrue(LocalAccessWindowDecision.objects.filter(window=window).exists())
        self.assertTrue(AuditLog.objects.filter(model_name="LocalAccessWindowEvidenceArchive", object_id=str(archive.pk)).exists())

    @override_settings(**SAFE_LOCAL_ONLINE_SETTINGS)
    def test_opening_blocks_without_required_prerequisites(self):
        profile = create_local_hosting_profile(self.admin, {"name": "Blocking Profile"})
        window = create_local_access_window(self.admin, profile, {"title": "Blocking Window"})
        window.status = LocalAccessWindow.Status.READY_TO_OPEN
        window.save(update_fields=["status", "updated_at"])
        with self.assertRaises(ValidationError):
            open_local_access_window(window, self.admin, manual_tunnel_running_confirmed=True)

        evidence = create_cloudflare_access_evidence(self.admin, profile, {"approved_user_count": 1})
        window.cloudflare_access_evidence = evidence
        window.save(update_fields=["cloudflare_access_evidence", "updated_at"])
        add_allowed_user(self.admin, window, user=self.member, email=self.member.email)
        accept_window_risk(window, self.admin, "preflight", "Accepted for test only.")
        with self.assertRaises(ValidationError):
            open_local_access_window(window, self.admin, manual_tunnel_running_confirmed=True)

        create_backup_evidence(self.admin, window, LocalAccessWindowBackupEvidence.Phase.PRE_WINDOW, {"backup_file_reference": "safe-pre-backup-reference"})
        open_local_access_window(window, self.admin, manual_tunnel_running_confirmed=True)
        window.refresh_from_db()
        self.assertEqual(window.status, LocalAccessWindow.Status.OPEN)

    def test_permissions_routes_search_acceptance_and_matrix(self):
        profile = create_local_hosting_profile(self.admin, {"name": "Searchable Local Profile"})
        window = create_local_access_window(self.admin, profile, {"title": "Searchable Local Window"})
        self.assertTrue(can_view_local_access_windows(self.admin))
        self.assertTrue(can_manage_local_access_windows(self.admin))
        self.assertTrue(can_view_local_access_windows(self.auditor))
        self.assertFalse(can_manage_local_access_windows(self.auditor))
        self.assertFalse(can_view_local_access_windows(self.member))
        self.assertFalse(can_view_local_access_windows(self.applicant))

        self.client.login(email=self.admin.email, password="Founders!2026")
        routes = [
            "local_access_windows_dashboard",
            "local_access_profile_list",
            "local_access_window_list",
            "local_access_allowed_user_list",
            "local_access_preflight_list",
            "local_access_backup_list",
            "local_access_notification_list",
            "local_access_incident_list",
            "local_access_reports",
            "local_access_runbook",
        ]
        for route in routes:
            self.assertEqual(self.client.get(reverse(route)).status_code, 200, route)
        self.assertContains(self.client.get(reverse("global_search"), {"q": profile.profile_reference}), profile.profile_reference)
        self.assertContains(self.client.get(reverse("global_search"), {"q": window.window_reference}), window.window_reference)

        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("local_access_windows_dashboard")).status_code, 403)

        self.client.logout()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("local_access_windows_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("local_access_profile_new")).status_code, 403)

        matrix_names = {row[0] for row in ROUTE_PERMISSION_MATRIX}
        self.assertIn("local_access_windows", matrix_names)
        self.assertIn("local_access_runbook", matrix_names)

        result = seed_acceptance_packs(actor=self.admin, fund=self.fund)
        self.assertGreaterEqual(result["case_created"] + result["case_updated"], 1)
        self.assertTrue(AcceptanceTestPack.objects.filter(title="Milestone 31 Cloudflare Tunnel Local Access Window Acceptance Pack").exists())

    def test_archive_excludes_secrets_and_uses_protected_download(self):
        window = self._prepared_window()
        archive = generate_local_access_window_archive(window, actor=self.admin)
        self.assertTrue(archive.archive_file)
        self.assertTrue(archive.checksum)
        self.assertIn("protected/local_access_windows/", archive.archive_file.name)

        protected_file = protected_local_access_window_archive_download(archive, self.admin)
        with zipfile.ZipFile(protected_file.path) as zip_file:
            names = set(zip_file.namelist())
            manifest = zip_file.read("manifest.json").decode("utf-8")
        self.assertIn("README.txt", names)
        self.assertIn("manifest.json", names)
        self.assertIn("local_hosting_profile_summary.json", names)
        self.assertFalse(any(name.startswith(".env") for name in names))
        self.assertFalse(any(name.endswith(".sqlite3") or name.endswith(".db") for name in names))
        self.assertFalse(any(name.endswith(".zip") for name in names))
        self.assertIn('"contains_secrets": false', manifest)
        self.assertFalse(LocalAccessWindowEvidenceArchive.objects.filter(archive_file__contains=".env").exists())

    @override_settings(**SAFE_LOCAL_ONLINE_SETTINGS)
    def test_management_commands_and_settings_check_behaviour(self):
        out = StringIO()
        call_command("seed_milestone31_demo", "--generate-archive", stdout=out)
        self.assertIn("Milestone 31 demo seeded", out.getvalue())
        self.assertTrue(LocalAccessWindowEvidenceArchive.objects.exists())

        status = StringIO()
        call_command("local_access_window_status", stdout=status)
        self.assertIn("Latest window", status.getvalue())

        settings_out = StringIO()
        call_command("local_online_settings_check", "--format", "json", stdout=settings_out)
        self.assertIn('"status": "passed"', settings_out.getvalue())

        preflight_out = StringIO()
        call_command("local_access_window_preflight", "--format", "json", stdout=preflight_out)
        self.assertIn('"tunnel_started_by_app": false', preflight_out.getvalue())

        with override_settings(DEBUG=True, SECURITY_DEVELOPMENT_2FA_BYPASS=True, LOCAL_ACCESS_WINDOW_MODE=False):
            payload = local_online_settings_check_payload()
        self.assertEqual(payload["status"], "failed")
        self.assertGreater(payload["critical_failures"], 0)

        with self.assertRaises(ValidationError):
            call_command("open_local_access_window", stdout=StringIO())
