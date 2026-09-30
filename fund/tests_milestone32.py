import base64
import hashlib
import json
import secrets
import tempfile
import zipfile
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, UserTwoFactor
from accounts.security import totp_code
from fund import live_access as live
from fund import local_access_windows as law
from fund.acceptance import ROUTE_PERMISSION_MATRIX
from fund.models import (
    AuditLog, BackupRecord, FounderPilotSignoff, LiveAccessVerificationCheck,
    LiveAccessVerificationRun, LocalAccessWindow, LocalAccessWindowAllowedUser,
)
from fund.tests_milestone31 import SAFE_LOCAL_ONLINE_SETTINGS


@override_settings(**SAFE_LOCAL_ONLINE_SETTINGS)
class Milestone32LivePilotTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        User = get_user_model()
        cls.founder = User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.founder.email = live.FOUNDER_EMAIL
        cls.password = secrets.token_urlsafe(32)
        cls.founder.set_password(cls.password)
        cls.founder.save()
        UserTwoFactor.objects.create(user=cls.founder, secret=base64.b32encode(secrets.token_bytes(20)).decode(),
                                    is_enabled=True, confirmed_at=timezone.now())
        cls.member = User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = User.objects.get(email="founder.member2@firstprincipalfund.local")
        cls.auditor.profile.role = Role.objects.get(name="Auditor")
        cls.auditor.profile.save()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        middleware = list(settings.MIDDLEWARE)
        if "whitenoise.middleware.WhiteNoiseMiddleware" not in middleware:
            middleware.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
        override = override_settings(MEDIA_ROOT=root / "media", PROTECTED_MEDIA_ROOT=root / "media/protected",
            BACKUP_ROOT=root / "backups", STATIC_ROOT=root / "staticfiles", MIDDLEWARE=middleware)
        override.enable()
        self.addCleanup(override.disable)
        for directory in (settings.PROTECTED_MEDIA_ROOT, settings.BACKUP_ROOT, settings.STATIC_ROOT):
            Path(directory).mkdir(parents=True, exist_ok=True)
        for asset in live.STATIC_ASSETS:
            path = Path(settings.STATIC_ROOT) / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"isolated static test fixture")
        self.profile = law.create_local_hosting_profile(self.founder)
        self.window = live.create_founder_pilot_window(self.founder, self.profile)
        self.run = live.create_live_access_verification(self.window, self.founder)

    def backup(self, phase):
        path = Path(settings.BACKUP_ROOT) / (phase + ".fixture")
        payload = b"isolated test evidence, not a database dump"
        path.write_bytes(payload)
        record = BackupRecord.objects.create(backup_reference="QA-" + phase, backup_type="database", status="verified",
            storage_location=str(path.parent), filename=path.name, checksum_sha256=hashlib.sha256(payload).hexdigest(),
            file_size_bytes=len(payload), completed_at=timezone.now(), verified_at=timezone.now())
        return law.create_backup_evidence(self.founder, self.window, phase, {"backup_record": record, "status": "verified"})

    def record(self, code, passed=True):
        return live.record_live_access_check(self.run, self.founder, code, passed, True)

    def prepare(self):
        evidence = law.create_cloudflare_access_evidence(self.founder, self.profile, {"approved_user_count": 1})
        live.attach_pilot_access_evidence(self.window, self.founder, evidence)
        self.record("access_policy")
        self.record("emergency_plan")
        self.backup("pre_window")
        self.window.refresh_from_db()
        run = live.run_live_access_preflight(self.window, self.founder)
        self.assertEqual(run.status, "passed", run.checks_json)
        return run

    def open(self):
        self.prepare()
        self.window = law.approve_local_access_window(self.window, self.founder)
        self.window = law.open_local_access_window(self.window, self.founder, True)

    def close(self, all_live_checks=True):
        if all_live_checks:
            for code, (phase, _) in live.CHECKS.items():
                if phase == "live":
                    self.record(code)
        self.window = live.begin_pilot_shutdown(self.window, self.founder)
        for code in ("tunnel_stopped", "external_unreachable", "incidents_reviewed"):
            self.record(code)
        self.backup("post_window")
        self.window = law.close_local_access_window(self.window, self.founder, True, True)

    def operator_client(self, user=None):
        user = user or self.founder
        client = Client()
        client.force_login(user)
        session = client.session
        session["otp_verified_user_id"] = user.pk
        session.save()
        return client

    def test_new_pilot_idempotent_exactly_one_user_and_historical_evidence_untouched(self):
        historical = law.create_local_access_window(self.founder, self.profile)
        historical.status = "preflight_failed"
        historical.save()
        before = list(historical.checklist_items.values())
        self.assertEqual(live.create_founder_pilot_window(self.founder, self.profile).pk, self.window.pk)
        self.assertEqual(self.window.allowed_users.count(), 1)
        self.assertTrue(live.founder_allowlist_ok(self.window))
        self.assertIsNone(self.window.approved_by_id)
        self.assertEqual(before, list(historical.checklist_items.values()))
        with self.assertRaises(ValidationError):
            live.create_live_access_verification(historical, self.founder)
        with self.assertRaises(ValidationError):
            law.add_allowed_user(self.founder, self.window, user=self.member)

    def test_missing_prerequisites_block_approval_and_accepted_risk(self):
        run = live.run_live_access_preflight(self.window, self.founder)
        self.assertEqual(run.status, "failed")
        self.assertIn("pre_window_backup", run.checks_json["live_pilot"]["failed_checks"])
        with self.assertRaises(ValidationError):
            law.approve_local_access_window(self.window, self.founder)
        with self.assertRaises(ValidationError):
            law.accept_window_risk(self.window, self.founder, "preflight", "Local-only")

    def test_settings_and_static_failures_cannot_be_waived(self):
        self.prepare()
        for name, value in [("DEBUG", True), ("SECURITY_DEVELOPMENT_2FA_BYPASS", True),
                            ("CSRF_TRUSTED_ORIGINS", []), ("SESSION_COOKIE_SECURE", False),
                            ("CSRF_COOKIE_SECURE", False), ("SECURE_PROXY_SSL_HEADER", None),
                            ("EXTERNAL_USERS_ALLOWED", True)]:
            with self.subTest(name=name), override_settings(**{name: value}):
                with self.assertRaises(ValidationError):
                    law.approve_local_access_window(self.window, self.founder)
        (Path(settings.STATIC_ROOT) / live.STATIC_ASSETS[0]).unlink()
        self.assertFalse(live.static_readiness())
        with self.assertRaises(ValidationError):
            law.approve_local_access_window(self.window, self.founder)

    def test_backup_integrity_and_access_evidence_rechecked_at_open(self):
        self.prepare()
        self.window = law.approve_local_access_window(self.window, self.founder)
        path = Path(settings.BACKUP_ROOT) / "pre_window.fixture"
        path.write_bytes(b"changed")
        with self.assertRaises(ValidationError):
            law.open_local_access_window(self.window, self.founder, True)

    def test_multiple_users_or_conflicting_window_block_preflight(self):
        self.prepare()
        LocalAccessWindowAllowedUser.objects.create(window=self.window, user=self.member, member=self.member.profile,
            email=self.member.email, allowed_reference="QA-OTHER", status="approved")
        self.assertFalse(live.live_preflight_payload(self.window)["checks"]["founder_only_allowlist"])
        other = law.create_local_access_window(self.founder, self.profile, {"status": "open"})
        self.assertFalse(live.live_preflight_payload(self.window)["checks"]["no_conflicting_window"])
        self.assertNotEqual(other.pk, self.window.pk)

    def test_operator_confirmation_required_and_preflight_does_not_fake_browser_results(self):
        with self.assertRaises(ValidationError):
            live.record_live_access_check(self.run, self.founder, "founder_otp", True, False)
        with self.assertRaises(ValidationError):
            self.record("founder_otp")
        self.prepare()
        self.assertEqual(self.run.checks.count(), 2)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, "pending")
        with self.assertRaises(ValidationError):
            live.create_founder_pilot_signoff(self.run, self.founder, True)

    def test_manual_end_to_end_records_archive_finalise_signoff(self):
        self.open()
        self.close()
        self.run = live.complete_live_access_verification(self.run, self.founder)
        self.assertEqual(self.run.status, "passed")
        archive = law.generate_local_access_window_archive(self.window, self.founder)
        self.window = law.finalise_local_access_window(self.window, self.founder)
        signoff = live.create_founder_pilot_signoff(self.run, self.founder, True)
        self.assertEqual(signoff.archive_id, archive.pk)
        self.assertEqual(live.create_founder_pilot_signoff(self.run, self.founder, True).pk, signoff.pk)
        self.assertTrue(AuditLog.objects.filter(action="founder pilot signed off").exists())
        with self.assertRaises(ValidationError):
            signoff.save()
        with self.assertRaises(ValidationError):
            FounderPilotSignoff.objects.all().delete()
        with self.assertRaises(ValidationError):
            self.run.save()

    def test_failed_check_stops_app_access_and_cannot_be_silently_corrected(self):
        self.open()
        self.record("csrf_login", False)
        self.window.refresh_from_db()
        self.assertEqual(self.window.status, "closing")
        with self.assertRaises(ValidationError):
            self.record("csrf_login", True)
        with self.assertRaises(ValidationError):
            LiveAccessVerificationCheck.objects.filter(run=self.run).update(passed=True)
        for code in ("tunnel_stopped", "external_unreachable", "incidents_reviewed"):
            self.record(code)
        self.backup("post_window")
        self.window = law.close_local_access_window(self.window, self.founder, True, True)
        self.run = live.complete_live_access_verification(self.run, self.founder)
        self.assertEqual(self.run.status, "failed")
        with self.assertRaises(ValidationError):
            live.create_founder_pilot_signoff(self.run, self.founder, True)

    def test_shutdown_and_post_backup_are_non_waivable(self):
        self.open()
        with self.assertRaises(ValidationError):
            law.close_local_access_window(self.window, self.founder, True, True)
        with self.assertRaises(ValidationError):
            self.record("external_unreachable")
        self.record("tunnel_stopped")
        self.record("external_unreachable")
        self.record("incidents_reviewed")
        law.create_backup_evidence(self.founder, self.window, "post_window", {"status": "accepted_risk"})
        with self.assertRaises(ValidationError):
            law.close_local_access_window(self.window, self.founder, True, True)

    def test_archive_omits_free_text_secrets_raw_files_and_personal_data(self):
        self.window.notes = "CF_Authorization=DO-NOT-EXPORT"
        self.window.save()
        self.window.checklist_items.first().evidence_notes = "DO-NOT-EXPORT"
        archive = law.generate_local_access_window_archive(self.window, self.founder)
        with zipfile.ZipFile(archive.archive_file.path) as bundle:
            self.assertEqual(set(bundle.namelist()), {"README.txt", "manifest.json", "verification.json"})
            content = "\n".join(bundle.read(name).decode() for name in bundle.namelist())
        self.assertNotIn("DO-NOT-EXPORT", content)
        self.assertNotIn(live.FOUNDER_EMAIL, content)
        self.assertNotIn(self.password, content)
        self.assertIn('"status": "pending"', content)
        self.assertEqual(self.client.get(reverse("local_access_window_archive_download", args=[archive.pk])).status_code, 302)
        with self.assertRaises(PermissionDenied):
            law.protected_local_access_window_archive_download(archive, self.member)

    def test_role_permissions_routes_search_and_admin_read_only(self):
        url = reverse("live_access_list")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.operator_client().get(url).status_code, 200)
        self.assertEqual(self.operator_client().get(reverse("live_access_detail", args=[self.window.pk])).status_code, 200)
        self.assertContains(self.operator_client().get(reverse("global_search"), {"q": self.run.reference}), self.run.reference)
        self.assertEqual(self.operator_client(self.member).get(url).status_code, 403)
        # Existing security policy requires Auditor TOTP; this isolated test covers authorization after verification.
        with override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True):
            auditor = self.operator_client(self.auditor)
            self.assertEqual(auditor.get(url).status_code, 200)
            self.assertEqual(auditor.post(url).status_code, 403)
        with self.assertRaises(PermissionDenied):
            live.create_founder_pilot_window(self.auditor)
        self.assertIn("live_access_verification", {row[0] for row in ROUTE_PERMISSION_MATRIX})

    def test_commands_safe_failures_and_pending_status(self):
        for command in ("live_access_verification_status", "create_founder_pilot_window"):
            output = StringIO()
            call_command(command, stdout=output)
            self.assertIn(self.window.window_reference, output.getvalue())
        with self.assertRaises(CommandError):
            call_command("run_live_access_preflight", window=self.window.window_reference, fail_on_error=True, stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("record_live_access_check", run=self.run.reference, check="access_policy", result="passed", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("create_founder_pilot_signoff", run=self.run.reference, confirmed_by_operator=True, stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("create_founder_pilot_window", actor_email=self.member.email, stdout=StringIO())

    def test_collected_static_served_under_debug_false(self):
        client = Client()
        self.assertFalse(settings.DEBUG)
        for asset in live.STATIC_ASSETS:
            response = client.get("/static/" + asset)
            self.assertEqual(response.status_code, 200, asset)
            self.assertEqual(b"".join(response.streaming_content), b"isolated static test fixture")
        self.assertEqual(client.get("/media/protected/private.pdf").status_code, 404)
        with override_settings(STATIC_ROOT=settings.MEDIA_ROOT):
            self.assertFalse(live.static_readiness())

    def test_forwarded_https_csrf_password_and_real_totp_flow_in_test_client(self):
        self.open()
        client = Client(enforce_csrf_checks=True, HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https")
        login = reverse("login")
        response = client.get(login)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.wsgi_request.is_secure())
        self.assertTrue(client.cookies[settings.CSRF_COOKIE_NAME]["secure"])
        token = client.cookies[settings.CSRF_COOKIE_NAME].value
        data = {"username": live.FOUNDER_EMAIL, "password": self.password, "csrfmiddlewaretoken": token}
        self.assertEqual(client.post(login, data, HTTP_ORIGIN="https://untrusted.invalid").status_code, 403)
        self.assertEqual(client.post(login, {"username": live.FOUNDER_EMAIL}, HTTP_ORIGIN="https://" + live.HOSTNAME).status_code, 403)
        invalid = {**data, "password": secrets.token_urlsafe(32)}
        self.assertEqual(client.post(login, invalid, HTTP_ORIGIN="https://" + live.HOSTNAME).status_code, 200)
        response = client.post(login, data, HTTP_ORIGIN="https://" + live.HOSTNAME)
        self.assertRedirects(response, reverse("security_2fa_login"), fetch_redirect_response=False)
        self.assertTrue(client.cookies[settings.SESSION_COOKIE_NAME]["secure"])
        self.assertNotIn("_auth_user_id", client.session)
        self.assertEqual(client.get(reverse("dashboard")).status_code, 403)
        self.assertRedirects(client.get(reverse("home")), reverse("security_2fa_login"), fetch_redirect_response=False)
        otp_url = reverse("security_2fa_login")
        client.get(otp_url)
        code = totp_code(self.founder.two_factor.secret)
        invalid_code = "000000" if code != "000000" else "111111"
        otp_data = {"code": invalid_code, "csrfmiddlewaretoken": client.cookies[settings.CSRF_COOKIE_NAME].value}
        self.assertEqual(client.post(otp_url, otp_data, HTTP_ORIGIN="https://" + live.HOSTNAME).status_code, 200)
        otp_data["code"] = code
        response = client.post(otp_url, otp_data, HTTP_ORIGIN="https://" + live.HOSTNAME)
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(client.get(reverse("dashboard")).status_code, 200)
        client.post(reverse("logout"), {"csrfmiddlewaretoken": client.cookies[settings.CSRF_COOKIE_NAME].value},
                    HTTP_ORIGIN="https://" + live.HOSTNAME)
        self.assertNotIn("_auth_user_id", client.session)
        self.assertEqual(client.get(reverse("dashboard")).status_code, 403)
        self.assertEqual(self.run.checks.count(), 2)  # Synthetic auth does not record manual observations.

    def test_public_hostname_denies_closed_windows_other_users_and_expired_windows(self):
        public = Client(HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https")
        self.assertEqual(public.get(reverse("login")).status_code, 503)
        self.open()
        self.assertEqual(public.post(reverse("login"), {"username": self.member.email}).status_code, 403)
        public.force_login(self.member)
        self.assertEqual(public.get(reverse("dashboard")).status_code, 403)
        self.window.planned_end_at = timezone.now() - timedelta(seconds=1)
        self.window.planned_start_at = timezone.now() - timedelta(hours=1)
        self.window.save()
        self.assertEqual(public.get(reverse("login")).status_code, 503)

    def test_required_migrations_and_2fa_confirmation_are_checked(self):
        self.prepare()
        with patch("fund.live_access.MigrationExecutor") as executor:
            executor.return_value.migration_plan.return_value = [("pending", False)]
            self.assertFalse(live.live_preflight_payload(self.window)["checks"]["migrations_applied"])
        UserTwoFactor.objects.filter(user=self.founder).update(confirmed_at=None)
        self.assertFalse(live.live_preflight_payload(self.window)["checks"]["founder_confirmed_2fa"])

    def test_backup_and_shutdown_helper_commands_validate_and_do_not_stop_tunnel(self):
        self.prepare()
        output = StringIO()
        call_command("record_founder_pilot_backup", window=self.window.window_reference,
                     backup="QA-pre_window", phase="pre_window", stdout=output)
        self.assertIn("pre_window", output.getvalue())
        with self.assertRaises(CommandError):
            call_command("record_founder_pilot_backup", window=self.window.window_reference,
                         backup="QA-pre_window", phase="post_window", stdout=StringIO())
        self.window = law.approve_local_access_window(self.window, self.founder)
        self.window = law.open_local_access_window(self.window, self.founder, True)
        output = StringIO()
        call_command("begin_founder_pilot_shutdown", window=self.window.window_reference, stdout=output)
        self.assertIn('"tunnel_stopped_by_app": false', output.getvalue())
        self.window.refresh_from_db()
        self.assertEqual(self.window.status, "closing")
        self.assertFalse(self.window.tunnel_stopped_confirmed)

    def test_failed_shutdown_can_be_appended_but_pilot_cannot_pass(self):
        self.open()
        self.record("tunnel_stopped")
        self.record("external_unreachable", False)
        with self.assertRaises(ValidationError):
            law.close_local_access_window(self.window, self.founder, True, True)
        self.record("external_unreachable", True)
        self.record("incidents_reviewed")
        self.backup("post_window")
        self.window = law.close_local_access_window(self.window, self.founder, True, True)
        run = live.complete_live_access_verification(self.run, self.founder)
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.checks.filter(code="external_unreachable").count(), 2)
        with self.assertRaises(ValidationError):
            LiveAccessVerificationRun.objects.filter(pk=run.pk).update(status="passed")

    def test_service_audit_failure_rolls_back_operator_record(self):
        before = self.run.checks.count()
        with patch("fund.live_access._event", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.record("access_policy")
        self.assertEqual(self.run.checks.count(), before)

    def test_open_portal_root_redirects_anonymous_to_login_not_dashboard(self):
        self.open()
        public = Client(HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https")
        response = public.get(reverse("home"), follow=True)
        self.assertEqual(response.redirect_chain, [(reverse("login"), 302)])
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertEqual(public.post(reverse("home")).status_code, 403)

    def test_closed_pilot_can_record_observed_live_failure_without_reopening(self):
        self.open()
        self.close(all_live_checks=False)
        old_window = (self.window.actual_opened_at, self.window.actual_closed_at)
        old_checks = list(self.run.checks.values())
        failure = self.record("styled_login", False)
        self.assertFalse(failure.passed)
        self.assertEqual(old_checks, list(self.run.checks.exclude(pk=failure.pk).values()))
        self.window.refresh_from_db()
        self.assertEqual(self.window.status, "closed")
        self.assertEqual(old_window, (self.window.actual_opened_at, self.window.actual_closed_at))
        with self.assertRaises(ValidationError):
            self.record("valid_totp", True)
        with self.assertRaises(ValidationError):
            self.record("styled_login", True)

    def test_anonymous_auth_entry_does_not_expose_private_routes_or_trust_headers(self):
        self.open()
        public = Client(HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https",
                        HTTP_CF_ACCESS_AUTHENTICATED_USER_EMAIL=live.FOUNDER_EMAIL,
                        HTTP_CF_ACCESS_JWT_ASSERTION="untrusted-test-value")
        for path in ("/dashboard/", "/my/statements/", "/member-accounts/", "/operations/",
                     "/governance/", "/ledger/", "/search/", "/admin/", "/security/2fa/setup/",
                     "/media/protected/private.pdf"):
            with self.subTest(path=path):
                self.assertEqual(public.get(path).status_code, 403)
        self.assertEqual(public.get(reverse("login")).status_code, 200)
        self.assertRedirects(public.get(reverse("security_2fa_login")), reverse("login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", public.session)

    def test_member_applicant_and_other_founder_cannot_exploit_auth_routes(self):
        self.open()
        for role, status in (("Founder Member", "active"), ("Read-Only Member", "applicant"), ("Founder Admin", "active")):
            with self.subTest(role=role, status=status):
                self.member.profile.role = Role.objects.get(name=role)
                self.member.profile.status = status
                self.member.profile.save()
                self.member.is_superuser = role == "Founder Admin"
                self.member.save()
                public = Client(HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https")
                self.assertEqual(public.post(reverse("login"), {"username": self.member.email}).status_code, 403)
                public.force_login(self.member)
                session = public.session
                session["otp_verified_user_id"] = self.member.pk
                session.save()
                for path in (reverse("home"), reverse("login"), reverse("security_2fa_login"), reverse("dashboard")):
                    self.assertEqual(public.get(path).status_code, 403)

    def test_other_pending_two_factor_identity_is_denied(self):
        self.open()
        public = Client(HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https")
        session = public.session
        session["pending_2fa_user_id"] = self.member.pk
        session.save()
        for path in (reverse("home"), reverse("login"), reverse("security_2fa_login"), reverse("dashboard")):
            self.assertEqual(public.get(path).status_code, 403)

    def test_authenticated_founder_still_requires_totp(self):
        self.open()
        public = Client(HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https")
        public.force_login(self.founder)
        self.assertRedirects(public.get(reverse("dashboard")), reverse("login"), fetch_redirect_response=False)
        self.assertNotIn("otp_verified_user_id", public.session)

    def test_no_open_window_closed_and_expired_deny_auth_entry_but_public_assets_work(self):
        public = Client(HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https")
        for path in (reverse("home"), reverse("login"), reverse("security_2fa_login")):
            self.assertEqual(public.get(path).status_code, 503)
        self.open()
        for asset in live.STATIC_ASSETS:
            response = public.get("/static/" + asset)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(b"".join(response.streaming_content))
        self.window.planned_end_at = timezone.now() - timedelta(seconds=1)
        self.window.planned_start_at = timezone.now() - timedelta(hours=1)
        self.window.save()
        self.assertEqual(public.get(reverse("home")).status_code, 503)
        self.close(all_live_checks=False)
        self.assertEqual(public.get(reverse("login")).status_code, 503)
        self.assertEqual(public.get(reverse("home")).status_code, 503)
        self.assertEqual(public.get("/health/").status_code, 200)
        response = public.get("/static/" + live.STATIC_ASSETS[0])
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b"".join(response.streaming_content))

    def test_failed_completion_command_archives_finalises_and_preserves_history(self):
        self.open()
        self.record("access_frontdoor")
        self.close(all_live_checks=False)
        timestamps = (self.window.actual_opened_at, self.window.actual_closed_at)
        old_checks = list(self.run.checks.values())
        old_decisions = list(self.window.decisions.values())
        old_backups = list(self.window.backup_evidence.values())
        old_archive = law.generate_local_access_window_archive(self.window, self.founder)
        old_archive_bytes = Path(old_archive.archive_file.path).read_bytes()
        call_command("complete_live_access_verification", run=self.run.reference, failed_check="styled_login",
                     confirmed_by_operator=True, stdout=StringIO())
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, "failed")
        self.assertEqual(old_checks, list(self.run.checks.exclude(code="styled_login").values()))
        self.assertFalse(self.run.completion_snapshot["checks"]["styled_login"])
        self.assertIn("valid_totp", self.run.completion_snapshot["pending_checks"])
        self.assertNotIn("valid_totp", self.run.completion_snapshot["checks"])
        with self.assertRaises(ValidationError):
            law.finalise_local_access_window(self.window, self.founder)
        new_archive = law.generate_local_access_window_archive(self.window, self.founder)
        self.assertNotEqual(old_archive.archive_file.name, new_archive.archive_file.name)
        self.assertEqual(old_archive_bytes, Path(old_archive.archive_file.path).read_bytes())
        with zipfile.ZipFile(new_archive.archive_file.path) as bundle:
            self.assertEqual(json.loads(bundle.read("manifest.json"))["status"], "failed")
            self.assertIn("valid_totp", json.loads(bundle.read("verification.json"))["completion"]["pending_checks"])
        self.window = law.finalise_local_access_window(self.window, self.founder)
        self.assertEqual(self.window.status, "finalised")
        self.assertEqual(timestamps, (self.window.actual_opened_at, self.window.actual_closed_at))
        self.assertEqual(old_backups, list(self.window.backup_evidence.values()))
        self.assertEqual(old_decisions, list(self.window.decisions.filter(pk__in=[d["id"] for d in old_decisions]).values()))
        with self.assertRaises(ValidationError):
            live.create_founder_pilot_signoff(self.run, self.founder, True)
        with self.assertRaises(ValidationError):
            self.record("styled_login", True)
        with self.assertRaises(ValidationError):
            live.complete_live_access_verification(self.run, self.founder)
        next_window = live.create_founder_pilot_window(self.founder, self.profile)
        self.assertNotEqual(next_window.pk, self.window.pk)
        self.assertEqual(next_window.allowed_users.count(), 1)
        self.assertIsNone(next_window.actual_opened_at)

    def test_failed_completion_requires_confirmation_authorisation_and_actual_closed_pilot(self):
        with self.assertRaises(ValidationError):
            self.record("styled_login", False)
        self.open()
        with self.assertRaises(ValidationError):
            live.complete_live_access_verification(self.run, self.founder, failed_check="styled_login", confirmed_by_operator=True)
        self.close(all_live_checks=False)
        before = self.run.checks.count()
        for options in ({"failed_check": "styled_login"},
                        {"failed_check": "access_policy", "confirmed_by_operator": True}):
            with self.assertRaises(ValidationError):
                live.complete_live_access_verification(self.run, self.founder, **options)
        for actor in (self.member, self.auditor):
            with self.assertRaises(PermissionDenied):
                live.complete_live_access_verification(self.run, actor, failed_check="styled_login", confirmed_by_operator=True)
        with self.assertRaises(CommandError):
            call_command("complete_live_access_verification", run=self.run.reference, failed_check="styled_login", stdout=StringIO())
        self.assertEqual(self.run.checks.count(), before)

    def test_failed_completion_rechecks_each_non_waivable_shutdown_prerequisite(self):
        self.open()
        codes = ("tunnel_stopped", "external_unreachable", "incidents_reviewed")
        for missing in (*codes, "post_backup"):
            with self.subTest(missing=missing), transaction.atomic():
                # Simulate an inconsistent legacy closed row in the isolated test DB.
                self.window.refresh_from_db()
                if missing != "tunnel_stopped":
                    for code in codes:
                        if code != missing:
                            self.record(code)
                if missing != "post_backup":
                    self.backup("post_window")
                self.window.status = "closed"
                self.window.save()
                before = self.run.checks.count()
                with self.assertRaises(ValidationError):
                    live.complete_live_access_verification(self.run, self.founder, failed_check="styled_login", confirmed_by_operator=True)
                self.run.refresh_from_db()
                self.assertEqual(self.run.status, "pending")
                self.assertEqual(self.run.checks.count(), before)
                transaction.set_rollback(True)

    def test_late_failure_cannot_replace_previous_pass_and_requires_live_attempt(self):
        self.open()
        self.record("styled_login", True)
        self.close(all_live_checks=False)
        with self.assertRaises(ValidationError):
            live.complete_live_access_verification(self.run, self.founder, failed_check="styled_login", confirmed_by_operator=True)
        self.assertTrue(self.run.checks.get(code="styled_login").passed)
        self.window.actual_opened_at = None
        self.window.save()
        with self.assertRaises(ValidationError):
            self.record("csrf_login", False)

    def test_failed_completion_audit_failure_rolls_back_new_observation(self):
        self.open()
        self.close(all_live_checks=False)
        before = list(self.run.checks.values())
        with patch("fund.live_access._event", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                live.complete_live_access_verification(self.run, self.founder, failed_check="styled_login", confirmed_by_operator=True)
        self.assertEqual(before, list(self.run.checks.values()))
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, "pending")

    def test_failed_completion_ui_uses_same_permissions_and_service(self):
        self.open()
        self.close(all_live_checks=False)
        url = reverse("live_access_detail", args=[self.window.pk])
        data = {"action": "complete_failed", "code": "styled_login", "confirmed_by_operator": "on"}
        self.assertEqual(self.operator_client(self.member).post(url, data).status_code, 403)
        with override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True):
            self.assertEqual(self.operator_client(self.auditor).post(url, data).status_code, 403)
        response = self.operator_client().post(url, data)
        self.assertRedirects(response, url, fetch_redirect_response=False)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, "failed")
        self.assertContains(self.operator_client().get(url), "Not recorded")
