"""M33 fixtures are confined to Django test databases and temporary storage."""
import base64
import hashlib
import json
import logging
import secrets
import tempfile
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, transaction
from django.test import Client, TestCase, override_settings
from django.test import TransactionTestCase
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, SecurityPolicySetting, UserTwoFactor, UserPreference
from accounts.security import totp_code
from fund import live_access as live, local_access_windows as law, three_user_pilot as pilot
from fund import tests_dashboard_v2 as dashboard_fixtures
from fund import models
from fund.acceptance import ROUTE_PERMISSION_MATRIX
from fund.models import (AuditLog, BackupRecord, CloudflareAccessEvidence, ContributionSchedule,
    GovernanceDocument, LedgerTransaction, LoanPolicySetting, LocalAccessWindow, LocalAccessWindowAllowedUser,
    MemberAccount, MonthCloseChecklist, ReportingPeriod, YearEndChecklist, LoanProduct, LoanApplication,
    WithdrawalRequest, DistributionDeclaration, DistributionEntitlement,
    LocalAccessWindowPreflightRun, MemberMonthlyStatement, MemberPerformanceSummary,
    ThreeUserPilotRun, ThreeUserPilotParticipant, ThreeUserPilotCheck, ThreeUserPilotSignoff)
from fund.pilot_read_only import reject_business_write
from fund.tests_milestone31 import SAFE_LOCAL_ONLINE_SETTINGS


@override_settings(**SAFE_LOCAL_ONLINE_SETTINGS, FEATURE_MINIMAL_DASHBOARD_V2=True)
class ThreeUserPilotTests(TestCase):
    valuation = classmethod(dashboard_fixtures.DashboardV2Tests.valuation.__func__)
    contribution = classmethod(dashboard_fixtures.DashboardV2Tests.contribution.__func__)
    today = dashboard_fixtures.DashboardV2Tests.today

    @classmethod
    def setUpTestData(cls):
        dashboard_fixtures.DashboardV2Tests.setUpTestData.__func__(cls)
        cls.admin.email = live.FOUNDER_EMAIL
        cls.admin.is_staff = cls.admin.is_superuser = True
        cls.admin.save()
        cls.users = {"founder": cls.admin, "user_a": cls.member, "user_b": cls.other}
        cls.passwords = {}
        for scope, user in cls.users.items():
            cls.passwords[scope] = secrets.token_urlsafe(32)
            user.set_password(cls.passwords[scope])
            user.save()
            UserTwoFactor.objects.create(user=user, secret=base64.b32encode(secrets.token_bytes(20)).decode(),
                is_enabled=True, confirmed_at=timezone.now())
        SecurityPolicySetting.objects.get_or_create(pk=1)
        LoanPolicySetting.objects.get_or_create(fund=cls.fund)

    def setUp(self):
        previous_logging = logging.root.manager.disable
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, previous_logging)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        middleware = list(settings.MIDDLEWARE)
        if "whitenoise.middleware.WhiteNoiseMiddleware" not in middleware:
            middleware.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
        override = override_settings(MEDIA_ROOT=root / "media", PROTECTED_MEDIA_ROOT=root / "media/protected",
            BACKUP_ROOT=root / "backups", STATIC_ROOT=root / "staticfiles", MIDDLEWARE=middleware)
        override.enable()
        self.addCleanup(override.disable)
        for directory in (settings.PROTECTED_MEDIA_ROOT, settings.BACKUP_ROOT, settings.STATIC_ROOT):
            Path(directory).mkdir(parents=True, exist_ok=True)
        for asset in (*live.STATIC_ASSETS, *pilot.DASHBOARD_ASSETS):
            path = Path(settings.STATIC_ROOT) / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"isolated static fixture")
        self.profile = law.create_local_hosting_profile(self.admin)
        self.run = pilot.create_three_user_pilot(self.admin, self.users, profile=self.profile)
        self.window = self.run.window

    def record(self, code, scope="shared", result="passed"):
        return pilot.record_check(self.run, self.admin, scope, code, result, True)

    def backup(self, phase):
        reference = "QA-" + secrets.token_hex(5)
        path = Path(settings.BACKUP_ROOT) / (reference + ".fixture")
        payload = b"isolated test evidence; not an operator database dump"
        path.write_bytes(payload)
        record = BackupRecord.objects.create(backup_reference=reference, backup_type="database", status="verified",
            storage_location=str(path.parent), filename=path.name, checksum_sha256=hashlib.sha256(payload).hexdigest(),
            file_size_bytes=len(payload), completed_at=timezone.now(), verified_at=timezone.now())
        pilot.record_backup(self.run, self.admin, record, phase)
        return record

    def prepare(self):
        self.evidence = law.create_cloudflare_access_evidence(self.admin, self.profile, {"approved_user_count": 3})
        pilot.record_access_review(self.run, self.admin, self.evidence,
            confirmed_by_operator=True, no_bypass=True, separate_credentials=True)
        self.record("access_policy")
        self.record("emergency_plan")
        self.backup("pre_window")
        self.window.refresh_from_db()
        result = pilot.run_preflight(self.window, self.admin)
        self.assertEqual(result.status, "passed", result.checks_json)
        return result

    def open(self):
        self.prepare()
        self.window = law.approve_local_access_window(self.window, self.admin)
        self.window = law.open_local_access_window(self.window, self.admin, True)

    def close(self, live_checks=True, omit=None):
        if live_checks:
            for scope, code, phase, _ in pilot.required_checks():
                if phase == "live" and (scope, code) != omit:
                    self.record(code, scope)
        self.window.refresh_from_db()
        if self.window.status == "open":
            self.window = pilot.begin_shutdown(self.window, self.admin)
        for code in ("tunnel_stopped", "external_unreachable", "incidents_reviewed"):
            self.record(code)
        self.backup("post_window")
        self.window = law.close_local_access_window(self.window, self.admin, True, True)

    def public(self, user=None, **kwargs):
        client = Client(HTTP_HOST=live.HOSTNAME, HTTP_X_FORWARDED_PROTO="https", **kwargs)
        if user:
            client.force_login(user)
            session = client.session
            session["otp_verified_user_id"] = user.pk
            session.save()
        return client

    def local(self, user=None):
        client = Client()
        user = user or self.admin
        client.force_login(user)
        session = client.session
        session["otp_verified_user_id"] = user.pk
        session.save()
        return client

    def page(self, user):
        with patch("fund.dashboard.timezone.localdate", return_value=self.today):
            return self.public(user).get(reverse("dashboard"))

    def test_creation_exact_structured_users_pending_no_open_or_account_changes(self):
        self.assertEqual(set(self.run.participants.values_list("designation", flat=True)), set(pilot.DESIGNATIONS))
        self.assertEqual(self.run.participants.count(), 3)
        self.assertEqual(self.window.allowed_users.count(), 3)
        self.assertEqual(self.window.status, "scheduled")
        self.assertEqual(self.run.status, "pending")
        self.assertIsNone(self.window.approved_by_id)
        self.assertFalse(self.window.tunnel_running_confirmed)
        self.assertFalse(settings.EXTERNAL_USERS_ALLOWED)
        self.assertEqual(self.run.checks.count(), 0)
        self.assertFalse(self.window.founder_pilot)

    def test_missing_designations_duplicate_users_and_wrong_founder_rejected(self):
        variants = [{}, {"founder": self.admin, "user_a": self.member},
            {"founder": self.admin, "user_a": self.member, "user_b": self.member},
            {"founder": self.member, "user_a": self.admin, "user_b": self.other}]
        for users in variants:
            with self.subTest(users=list(users)), self.assertRaises(ValidationError):
                pilot.create_three_user_pilot(self.admin, users, profile=self.profile)

    def test_duplicate_email_and_password_records_rejected(self):
        other = get_user_model().objects.get(pk=self.other.pk)
        other.email = self.member.email.upper()
        users = {**self.users, "user_b": other}
        self.assertIn("Three unique email identities are required.", pilot._identity_errors(users))
        other.email = self.other.email
        other.password = self.member.password
        self.assertIn("Copied/shared password records are prohibited.", pilot._identity_errors(users))

    def test_inactive_unusable_and_privileged_nonfounder_rejected(self):
        for field in ("is_active", "is_staff", "is_superuser"):
            user = get_user_model().objects.get(pk=self.member.pk)
            setattr(user, field, field != "is_active")
            self.assertTrue(pilot._identity_errors({**self.users, "user_a": user}))
        user = get_user_model().objects.get(pk=self.member.pk)
        user.set_unusable_password()
        self.assertTrue(pilot._identity_errors({**self.users, "user_a": user}))
        self.member.profile.role = Role.objects.get(name="Treasurer")
        self.member.profile.save()
        self.assertFalse(pilot.participant_readiness(self.run)["passed"])

    def test_unconfirmed_disabled_or_shared_totp_rejected(self):
        UserTwoFactor.objects.filter(user=self.member).update(confirmed_at=None)
        self.assertFalse(pilot.participant_readiness(self.run)["passed"])
        UserTwoFactor.objects.filter(user=self.member).update(confirmed_at=timezone.now(), is_enabled=False)
        self.assertFalse(pilot.participant_readiness(self.run)["passed"])
        UserTwoFactor.objects.filter(user=self.member).update(is_enabled=True, secret=self.other.two_factor.secret)
        self.assertFalse(pilot.participant_readiness(self.run)["passed"])

    def test_allowlist_changes_or_additions_rejected(self):
        with self.assertRaises(ValidationError):
            law.add_allowed_user(self.admin, self.window, user=self.auditor)
        LocalAccessWindowAllowedUser.objects.filter(window=self.window, user=self.member).update(status="removed")
        self.assertFalse(pilot.participant_readiness(self.run)["passed"])

    def test_missing_controls_block_approval_and_risk_waiver(self):
        result = pilot.run_preflight(self.window, self.admin)
        failures = result.checks_json["three_user_pilot"]["failed_checks"]
        for key in ("pre_window_backup", "current_cloudflare_access", "operator_policy_and_shutdown_plan"):
            self.assertIn(key, failures)
        with self.assertRaises(ValidationError):
            law.approve_local_access_window(self.window, self.admin)
        with self.assertRaises(ValidationError):
            law.accept_window_risk(self.window, self.admin, "preflight", "No bypass")

    def test_access_requires_exact_count_no_wildcard_and_no_bypass_attestation(self):
        evidence = law.create_cloudflare_access_evidence(self.admin, self.profile, {"approved_user_count": 1})
        with self.assertRaises(ValidationError):
            pilot.record_access_review(self.run, self.admin, evidence, confirmed_by_operator=True, no_bypass=True, separate_credentials=True)
        evidence.approved_user_count = 3
        evidence.save()
        for flag in ("no_bypass", "separate_credentials", "confirmed_by_operator"):
            kwargs = dict(confirmed_by_operator=True, no_bypass=True, separate_credentials=True)
            kwargs[flag] = False
            with self.assertRaises(ValidationError):
                pilot.record_access_review(self.run, self.admin, evidence, **kwargs)
        evidence.wildcard_email_rule_confirmed_absent = False
        with self.assertRaises(ValidationError):
            evidence.save()
        with self.assertRaises(ValidationError):
            pilot.record_access_review(self.run, self.admin, evidence, confirmed_by_operator=True, no_bypass=True, separate_credentials=True)

    def test_access_snapshot_change_and_staleness_block_open(self):
        self.prepare()
        for field, value in [("application_domain", "wrong.invalid"), ("application_name", "Wrong app"),
                             ("session_duration", ""), ("approved_user_count", 4),
                             ("verified_at", timezone.now() - timedelta(days=2))]:
            original = getattr(self.evidence, field)
            CloudflareAccessEvidence.objects.filter(pk=self.evidence.pk).update(**{field: value})
            with self.subTest(field=field):
                self.assertFalse(pilot.access_ready(self.run))
            CloudflareAccessEvidence.objects.filter(pk=self.evidence.pk).update(**{field: original})

    def test_security_settings_and_v2_flag_block_approval_and_open(self):
        self.prepare()
        self.window = law.approve_local_access_window(self.window, self.admin)
        for field, value in [("FEATURE_MINIMAL_DASHBOARD_V2", False), ("DEBUG", True),
            ("SECURITY_DEVELOPMENT_2FA_BYPASS", True), ("EXTERNAL_USERS_ALLOWED", True),
            ("SESSION_COOKIE_SECURE", False), ("CSRF_COOKIE_SECURE", False),
            ("SECURE_PROXY_SSL_HEADER", None), ("CSRF_TRUSTED_ORIGINS", [])]:
            with self.subTest(field=field), override_settings(**{field: value}), self.assertRaises(ValidationError):
                law.open_local_access_window(self.window, self.admin, True)
        self.run.read_only = False
        self.run.save()
        with self.assertRaises(ValidationError):
            law.open_local_access_window(self.window, self.admin, True)

    def test_missing_dashboard_static_blocks_preflight(self):
        self.prepare()
        path = Path(settings.STATIC_ROOT) / pilot.DASHBOARD_ASSETS[0]
        path.unlink()
        self.assertFalse(pilot.preflight_payload(self.window)["checks"]["dashboard_static_ready"])

    def test_preflight_no_automatic_manual_pass_and_expiry(self):
        result = self.prepare()
        self.assertEqual(self.run.checks.count(), 2)
        LocalAccessWindowPreflightRun.objects.filter(pk=result.pk).update(created_at=timezone.now() - timedelta(minutes=31))
        with self.assertRaises(ValidationError):
            law.approve_local_access_window(self.window, self.admin)

    def test_backup_tamper_age_and_specific_record_validation(self):
        self.prepare()
        valid = self.window.backup_evidence.first().backup_record
        invalid = BackupRecord.objects.create(backup_reference="QA-MISSING", backup_type="database", status="verified",
            storage_location=str(settings.BACKUP_ROOT), filename="absent", checksum_sha256="0" * 64,
            completed_at=timezone.now(), verified_at=timezone.now())
        with self.assertRaises(ValidationError):
            pilot.record_backup(self.run, self.admin, invalid, "pre_window")
        BackupRecord.objects.filter(pk=valid.pk).update(completed_at=timezone.now() - timedelta(days=2))
        self.assertFalse(pilot.verified_backup(self.window, "pre_window"))
        BackupRecord.objects.filter(pk=valid.pk).update(completed_at=timezone.now(), verified_at=timezone.now())
        (Path(valid.storage_location) / valid.filename).write_bytes(b"tampered fixture")
        self.assertFalse(pilot.verified_backup(self.window, "pre_window"))

    def test_period_conflicts_and_manual_open_confirmation(self):
        self.prepare()
        with self.assertRaises(ValidationError):
            pilot.create_three_user_pilot(self.admin, self.users, profile=self.profile)
        self.window = law.approve_local_access_window(self.window, self.admin)
        with self.assertRaises(ValidationError):
            law.open_local_access_window(self.window, self.admin, False)
        self.window.planned_start_at = timezone.now() + timedelta(minutes=10)
        self.window.save()
        with self.assertRaises(ValidationError):
            law.open_local_access_window(self.window, self.admin, True)
        self.window.planned_end_at = timezone.now() - timedelta(seconds=1)
        LocalAccessWindow.objects.filter(pk=self.window.pk).update(planned_end_at=self.window.planned_end_at)
        self.assertFalse(pilot.preflight_payload(self.window)["checks"]["scheduled_period"])

    def test_anonymous_entry_headers_and_wrong_identity_never_authenticate(self):
        self.assertEqual(self.public().get(reverse("login")).status_code, 503)
        self.open()
        client = self.public()
        self.assertRedirects(client.get("/"), reverse("login"), fetch_redirect_response=False)
        self.assertEqual(client.get(reverse("dashboard"), HTTP_CF_ACCESS_AUTHENTICATED_USER_EMAIL=self.admin.email).status_code, 403)
        self.assertEqual(client.post(reverse("login"), {"username": self.auditor.email}).status_code, 403)
        self.assertEqual(self.public(self.auditor).get(reverse("dashboard")).status_code, 403)
        self.assertEqual(client.get(reverse("login"), HTTP_X_FORWARDED_PROTO="http").status_code, 400)

    def _authentication(self, scope):
        self.open()
        user = self.users[scope]
        client = self.public(enforce_csrf_checks=True)
        url = reverse("login")
        self.assertEqual(client.get(url).status_code, 200)
        token = client.cookies[settings.CSRF_COOKIE_NAME].value
        origin = {"HTTP_ORIGIN": "https://" + live.HOSTNAME}
        data = {"username": user.email, "password": self.passwords[scope], "csrfmiddlewaretoken": token}
        self.assertEqual(client.post(url, data, HTTP_ORIGIN="https://wrong.invalid").status_code, 403)
        self.assertEqual(client.post(url, {"username": user.email}, **origin).status_code, 403)
        self.assertEqual(client.post(url, {**data, "password": secrets.token_urlsafe()}, **origin).status_code, 200)
        self.assertRedirects(client.post(url, data, **origin), reverse("security_2fa_login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", client.session)
        self.assertEqual(client.get(reverse("dashboard")).status_code, 403)
        code = totp_code(user.two_factor.secret)
        otp = {"code": "000000" if code != "000000" else "111111", "csrfmiddlewaretoken": client.cookies[settings.CSRF_COOKIE_NAME].value}
        self.assertEqual(client.post(reverse("security_2fa_login"), otp, **origin).status_code, 200)
        otp["code"] = code
        self.assertRedirects(client.post(reverse("security_2fa_login"), otp, **origin), reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(client.get(reverse("dashboard")).status_code, 200)
        self.assertEqual(int(client.session["_auth_user_id"]), user.pk)
        self.assertTrue(client.cookies[settings.SESSION_COOKIE_NAME]["secure"])
        client.post(reverse("logout"), {"csrfmiddlewaretoken": client.cookies[settings.CSRF_COOKIE_NAME].value}, **origin)
        self.assertNotIn("_auth_user_id", client.session)
        self.assertEqual(self.run.checks.count(), 2)

    def test_founder_password_csrf_totp_logout(self):
        self._authentication("founder")

    def test_user_a_password_csrf_totp_logout(self):
        self._authentication("user_a")

    def test_user_b_password_csrf_totp_logout(self):
        self._authentication("user_b")

    def test_force_login_without_verified_totp_is_not_sufficient(self):
        self.open()
        client = self.public()
        client.force_login(self.member)
        self.assertEqual(client.get(reverse("dashboard")).status_code, 302)
        self.assertEqual(client.get(reverse("three_user_pilot_list")).status_code, 302)

    def test_all_three_users_denied_all_business_write_methods(self):
        self.open()
        paths = ["/ledger/new/", "/ledger/1/post/", "/ledger/1/reverse/", "/contributions/1/record-payment/",
            "/bank/imports/upload/", "/bank/lines/1/match-ledger/", "/monthly-close/1/close/", "/statements/1/publish/",
            "/withdrawal-executions/1/execute/", "/investments/transactions/1/post/", "/loans/applications/new/",
            "/distributions/declarations/1/post/", "/governance/documents/new/", "/members/new/",
            "/onboarding/", "/security/", "/operations/backups/", "/admin/accounts/user/1/change/",
            reverse("three_user_pilot_detail", args=[self.run.pk])]
        before = list(LedgerTransaction.objects.values())
        for user in self.users.values():
            client = self.public(user)
            for method in ("POST", "PUT", "PATCH", "DELETE"):
                for path in paths:
                    with self.subTest(user=user.pk, method=method, path=path):
                        response = client.generic(method, path)
                        self.assertEqual(response.status_code, 403)
                        self.assertIn(b"read-only", response.content.lower())
        self.assertEqual(before, list(LedgerTransaction.objects.values()))

    def test_read_query_guard_denies_inserts_updates_deletes_but_allows_audit(self):
        with connection.execute_wrapper(reject_business_write):
            self.assertEqual(get_user_model().objects.count(), 6)
            for action in (lambda: get_user_model().objects.filter(pk=self.member.pk).update(first_name="Blocked"),
                           lambda: Role.objects.create(name="Blocked"), lambda: connection.cursor().execute('DELETE FROM "accounts_role" WHERE 1=0')):
                with self.assertRaises(PermissionDenied), transaction.atomic():
                    action()
            AuditLog.objects.create(action="M33 isolated read audit", model_name="test", object_id="1")

    def test_founder_dashboard_authoritative_scope_and_readonly_cta(self):
        self.open()
        response = self.page(self.admin)
        self.assertContains(response, "GBP 320.00")
        self.assertContains(response, "GBP 83.46")
        self.assertContains(response, self.other.get_full_name())
        self.assertContains(response, "Read-only pilot")
        self.assertEqual(response.context["portfolio"]["value"], Decimal("320"))
        with patch("fund.dashboard.timezone.localdate", return_value=date(2030, 1, 5)):
            self.assertNotContains(self.public(self.admin).get(reverse("dashboard")), "Record contribution")
            self.assertContains(self.local().get(reverse("dashboard")), "Record contribution")

    def _member_dashboard(self, user, other, value, profit, months):
        self.open()
        response = self.page(user)
        self.assertContains(response, "My Portfolio Value")
        self.assertContains(response, "GBP " + value)
        self.assertContains(response, "GBP " + profit)
        self.assertNotContains(response, "GBP 320.00")
        self.assertNotContains(response, "GBP 83.46")
        self.assertNotContains(response, other.get_full_name())
        self.assertNotContains(response, other.email)
        self.assertEqual(response.context["portfolio"]["participants"], [])
        self.assertEqual(response.context["portfolio"]["value"], Decimal(value))
        payload = response.context["chart_data"]
        self.assertNotIn(other.get_full_name(), json.dumps(payload, default=str))
        self.assertEqual([row["value"] for row in payload["contributions"][-3:]], [Decimal(x) for x in months])
        self.assertEqual(payload["nav"][-2]["value"], Decimal(value))
        self.assertNotContains(response, 'href="/monthly-close/')
        self.assertContains(response, 'href="/my/contributions/')

    def test_user_a_dashboard_html_and_chart_isolation(self):
        self._member_dashboard(self.member, self.other, "500.00", "33.38", ("0", "200", "40"))

    def test_user_b_dashboard_html_and_chart_isolation(self):
        self._member_dashboard(self.other, self.member, "750.00", "50.08", ("80", "0", "0"))

    def test_unpublished_profit_is_valid_not_fabricated_or_fund_fallback(self):
        self.open()
        MemberPerformanceSummary.objects.filter(member__in=[self.member.profile, self.other.profile]).update(member_visible=False)
        for user in (self.member, self.other):
            response = self.page(user)
            self.assertContains(response, "Not published")
            self.assertIsNone(response.context["portfolio"]["total_profit"])
            self.assertNotContains(response, "GBP 83.46")

    def test_insights_and_search_scope_both_directions(self):
        schedules = {}
        for user, amount in ((self.member, "61.23"), (self.other, "92.34")):
            schedules[user.pk] = ContributionSchedule.objects.create(fund=self.fund, member=user.profile,
                due_month=date(2026, 10, 1), due_date=date(2026, 10, 28), currency=self.currency,
                amount_outstanding=Decimal(amount))
        GovernanceDocument.objects.create(title="QA Private Operations Only", document_type="constitution", version="1",
            status="current", is_current=True, visibility="admins_only", uploaded_by=self.admin)
        self.open()
        for user, other, amount, hidden in ((self.member, self.other, "61.23", "92.34"), (self.other, self.member, "92.34", "61.23")):
            client = self.public(user)
            response = self.page(user)
            self.assertContains(response, amount)
            self.assertNotContains(response, hidden)
            self.assertNotContains(response, "QA Private Operations Only")
            for term in (other.email, self.run.reference, "QA Private Operations Only"):
                response = client.get(reverse("global_search"), {"q": term})
                self.assertEqual(response.status_code, 200)
                # Search may echo its query, but must not return unauthorized result links.
                self.assertFalse(response.context["results"])
            self.assertIn(client.get(reverse("contribution_schedule_detail", args=[schedules[other.pk].pk])).status_code, (403, 404))

    def test_statement_profile_ledger_and_protected_download_isolation(self):
        statements = {}
        for user in (self.member, self.other):
            record = MemberMonthlyStatement.objects.create(fund=self.fund, member=user.profile,
                monthly_valuation=self.latest, member_snapshot=self.latest.member_snapshots.get(member=user.profile),
                year=2026, month=9, statement_reference="QA-STMT-" + str(user.pk))
            record.pdf_file.save("qa.pdf", ContentFile(b"%PDF-1.4 isolated fixture"), save=False)
            record.status = "published"
            record.save()
            statements[user.pk] = record
        self.open()
        for user, other in ((self.member, self.other), (self.other, self.member)):
            client = self.public(user)
            for name in ("my_statement_detail", "my_statement_download"):
                self.assertEqual(client.get(reverse(name, args=[statements[user.pk].pk])).status_code, 200)
                self.assertIn(client.get(reverse(name, args=[statements[other.pk].pk])).status_code, (403, 404))
            other_account = MemberAccount.objects.get(member=other.profile, fund=self.fund)
            self.assertIn(client.get(reverse("member_account_detail", args=[other_account.pk])).status_code, (403, 404))
            ledger = LedgerTransaction.objects.filter(member=other.profile).first()
            self.assertIn(client.get(reverse("ledger_detail", args=[ledger.pk])).status_code, (403, 404))
            self.assertEqual(client.get("/media/" + statements[other.pk].pdf_file.name).status_code, 404)
            self.assertIn(client.get("/admin/").status_code, (302, 403))
            response = client.get(reverse("my_member_account"), {"member": other.profile.pk, "user_id": other.pk}, follow=True)
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, other.email)

    def test_missing_statement_pdf_cannot_be_generated_by_external_get(self):
        record = MemberMonthlyStatement.objects.create(fund=self.fund, member=self.member.profile,
            monthly_valuation=self.latest, member_snapshot=self.latest.member_snapshots.get(member=self.member.profile),
            year=2026, month=9, statement_reference="QA-NO-PDF")
        self.open()
        before = list(MemberMonthlyStatement.objects.values())
        before_files = sorted(str(path) for path in Path(settings.MEDIA_ROOT).rglob("*"))
        with patch("fund.views.save_statement_pdf") as generate:
            self.assertEqual(self.public(self.admin).get(reverse("statement_download", args=[record.pk])).status_code, 403)
            generate.assert_not_called()
        self.assertEqual(before, list(MemberMonthlyStatement.objects.values()))
        self.assertEqual(before_files, sorted(str(path) for path in Path(settings.MEDIA_ROOT).rglob("*")))

    def test_expired_closed_flag_disabled_and_no_window_fail_closed(self):
        self.open()
        with override_settings(FEATURE_MINIMAL_DASHBOARD_V2=False):
            self.assertEqual(self.public(self.member).get(reverse("dashboard")).status_code, 503)
        LocalAccessWindow.objects.filter(pk=self.window.pk).update(planned_end_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.public().get(reverse("login")).status_code, 503)
        LocalAccessWindow.objects.filter(pk=self.window.pk).update(status="closed")
        self.assertEqual(self.public().get("/").status_code, 503)

    def test_local_operator_and_legacy_dashboard_remain_available(self):
        self.open()
        response = self.local().post(reverse("three_user_pilot_detail", args=[self.run.pk]), {"action": "shutdown"})
        self.assertEqual(response.status_code, 302)
        self.window.refresh_from_db()
        self.assertEqual(self.window.status, "closing")
        with override_settings(FEATURE_MINIMAL_DASHBOARD_V2=False):
            response = self.local().get(reverse("dashboard"))
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, "fund/dashboard.html")

    def test_manual_observations_require_phase_confirmation_and_immutability(self):
        with self.assertRaises(ValidationError):
            pilot.record_check(self.run, self.admin, "shared", "access_policy", "passed")
        with self.assertRaises(ValidationError):
            self.record("dashboard_v2", "user_a")
        record = self.record("access_policy")
        for action in (lambda: record.delete(), lambda: record.save(),
                       lambda: ThreeUserPilotCheck.objects.filter(pk=record.pk).update(result="failed"),
                       lambda: ThreeUserPilotParticipant.objects.all().delete(),
                       lambda: self.record("access_policy")):
            with self.assertRaises(ValidationError):
                action()

    def test_full_success_archive_finalise_and_single_immutable_signoff(self):
        self.open()
        self.close()
        self.run = pilot.complete_verification(self.run, self.admin)
        self.assertEqual(self.run.status, "passed")
        self.assertEqual(self.run.checks.count(), len(pilot.required_checks()))
        archive = law.generate_local_access_window_archive(self.window, self.admin)
        self.window = law.finalise_local_access_window(self.window, self.admin)
        signoff = pilot.create_signoff(self.run, self.admin, True)
        self.assertEqual(pilot.create_signoff(self.run, self.admin, True).pk, signoff.pk)
        output = StringIO()
        call_command("create_three_user_pilot_signoff", run=self.run.reference, confirmed_by_operator=True, stdout=output)
        self.assertIn(signoff.reference, output.getvalue())
        for record in (signoff, self.run):
            with self.assertRaises(ValidationError):
                record.save()
            with self.assertRaises(ValidationError):
                type(record).objects.filter(pk=record.pk).update(reference="altered")
        self.assertEqual(signoff.archive_id, archive.pk)

    def test_all_shared_user_and_isolation_observations_required(self):
        self.open()
        self.close(live_checks=False)
        with self.assertRaises(ValidationError):
            pilot.complete_verification(self.run, self.admin)
        self.assertEqual(self.run.status, "pending")
        with self.assertRaises(ValidationError):
            self.record("dashboard_v2", "user_b")
        required = {(scope, code) for scope, code, _, _ in pilot.required_checks()}
        for scope in pilot.DESIGNATIONS:
            self.assertIn((scope, "dashboard_v2"), required)
        self.assertIn(("user_a", "other_document_denied"), required)
        self.assertIn(("user_b", "other_dashboard_hidden"), required)

    def test_single_missing_isolation_observation_prevents_pass(self):
        self.open()
        self.close(omit=("user_b", "other_search_hidden"))
        with self.assertRaises(ValidationError):
            pilot.complete_verification(self.run, self.admin)

    def test_failure_safe_shutdown_unperformed_archive_finalise_no_signoff_retry(self):
        self.open()
        self.record("other_statement_denied", "user_a", "failed")
        self.window.refresh_from_db()
        self.assertEqual(self.window.status, "closing")
        self.assertEqual(self.public().get(reverse("login")).status_code, 503)
        self.close(live_checks=False)
        self.run = pilot.complete_verification(self.run, self.admin)
        self.assertEqual(self.run.status, "failed")
        self.assertTrue(self.run.checks.filter(result="not_performed").exists())
        law.generate_local_access_window_archive(self.window, self.admin)
        self.window = law.finalise_local_access_window(self.window, self.admin)
        with self.assertRaises(ValidationError):
            pilot.create_signoff(self.run, self.admin, True)
        fresh = pilot.create_three_user_pilot(self.admin, self.users, profile=self.profile)
        self.assertNotEqual(fresh.pk, self.run.pk)
        self.assertEqual(fresh.checks.count(), 0)

    def test_late_failure_after_shutdown_no_late_pass_or_overwrite(self):
        self.open()
        self.close(live_checks=False)
        completed = pilot.complete_verification(self.run, self.admin, failed_scope="user_b",
            failed_check="other_profile_denied", confirmed_by_operator=True)
        self.assertEqual(completed.status, "failed")
        with self.assertRaises(ValidationError):
            self.record("other_profile_denied", "user_b", "passed")

    def test_shutdown_failure_retry_preserves_failure_and_requires_new_backup(self):
        self.open()
        self.record("tunnel_stopped")
        self.record("external_unreachable", result="failed")
        self.record("external_unreachable", result="passed")
        with self.assertRaises(ValidationError):
            law.close_local_access_window(self.window, self.admin, True, True)
        self.record("incidents_reviewed")
        with self.assertRaises(ValidationError):
            law.close_local_access_window(self.window, self.admin, True, True)
        self.backup("post_window")
        self.window = law.close_local_access_window(self.window, self.admin, True, True)
        self.assertEqual(pilot.complete_verification(self.run, self.admin).status, "failed")
        self.assertEqual(self.run.checks.filter(code="external_unreachable").count(), 2)

    def test_incidents_and_backup_before_stop_cannot_bypass_closure(self):
        self.open()
        with self.assertRaises(ValidationError):
            self.backup("post_window")
        with self.assertRaises(ValidationError):
            self.record("external_unreachable")
        self.record("tunnel_stopped")
        self.record("external_unreachable")
        self.record("incidents_reviewed")
        self.backup("post_window")
        law.create_incident(self.admin, self.window, {"title": "Unresolved QA incident", "severity": "critical"})
        with self.assertRaises(ValidationError):
            law.close_local_access_window(self.window, self.admin, True, True)

    def test_archive_allowlist_no_secrets_pii_or_raw_files_and_checksum_enforced(self):
        self.open()
        self.close(live_checks=False)
        self.run = pilot.complete_verification(self.run, self.admin, failed_scope="shared", failed_check="https", confirmed_by_operator=True)
        archive = law.generate_local_access_window_archive(self.window, self.admin)
        with zipfile.ZipFile(archive.archive_file.path) as bundle:
            self.assertEqual(set(bundle.namelist()), {"README.txt", "manifest.json", "verification.json"})
            body = "\n".join(bundle.read(name).decode() for name in bundle.namelist())
            for user in self.users.values():
                self.assertNotIn(user.email, body)
                self.assertNotIn(user.two_factor.secret, body)
            self.assertNotIn("isolated test evidence", body)
            self.assertNotIn(".env", body)
        Path(archive.archive_file.path).write_bytes(b"tampered test archive")
        with self.assertRaises(ValidationError):
            law.finalise_local_access_window(self.window, self.admin)

    def test_operator_routes_readonly_oversight_member_denial_matrix_search(self):
        detail = reverse("three_user_pilot_detail", args=[self.run.pk])
        page = self.local().get(detail)
        for user in self.users.values():
            self.assertNotContains(page, user.password)
            self.assertNotContains(page, user.two_factor.secret)
        for user in (self.admin, self.auditor, self.treasurer, self.secretary):
            with override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True):
                client = self.local(user)
                for name in ("three_user_pilot_list", "three_user_pilot_runbook"):
                    self.assertEqual(client.get(reverse(name)).status_code, 200)
                self.assertEqual(client.get(detail).status_code, 200)
                if user != self.admin:
                    self.assertEqual(client.post(detail, {"action": "preflight"}).status_code, 403)
        for user in (self.member, self.other):
            self.assertEqual(self.local(user).get(detail).status_code, 403)
        self.assertIn("three_user_pilots", {row[0] for row in ROUTE_PERMISSION_MATRIX})
        self.assertIn("three_user_pilot_runbook", {row[0] for row in ROUTE_PERMISSION_MATRIX})
        response = self.local().get(reverse("global_search"), {"q": self.run.reference})
        self.assertContains(response, detail)

    def test_command_behavior_pending_status_missing_identity_and_denial(self):
        output = StringIO()
        call_command("three_user_pilot_status", run=self.run.reference, stdout=output)
        self.assertIn(self.run.reference, output.getvalue())
        self.assertIn('"verification_status": "pending"', output.getvalue())
        for command, args in [
            ("create_three_user_pilot", dict(founder=self.admin.email, user_a="missing@example.invalid", user_b=self.other.email)),
            ("run_three_user_pilot_preflight", dict(run=self.run.reference, fail_on_error=True)),
            ("record_three_user_pilot_check", dict(run=self.run.reference, scope="shared", check="access_policy", result="passed")),
            ("create_three_user_pilot_signoff", dict(run=self.run.reference, confirmed_by_operator=True)),
            ("begin_three_user_pilot_shutdown", dict(run=self.run.reference)),
            ("run_three_user_pilot_preflight", dict(run=self.run.reference, actor_email=self.auditor.email))]:
            with self.subTest(command=command), self.assertRaises(CommandError):
                call_command(command, stdout=StringIO(), **args)
        self.assertEqual(get_user_model().objects.count(), 6)
        self.window.refresh_from_db()
        self.assertEqual(self.window.status, "scheduled")

    def test_audit_failure_rolls_back_observation(self):
        before = self.run.checks.count()
        with patch("fund.live_access._event", side_effect=RuntimeError("isolated audit failure")), self.assertRaises(RuntimeError):
            self.record("access_policy")
        self.assertEqual(before, self.run.checks.count())

    def test_historical_m31_m32_evidence_never_attached_or_rewritten(self):
        historical = law.create_local_access_window(self.admin, self.profile, {"status": "finalised"})
        historical.founder_pilot = True
        historical.save()
        before = list(historical.decisions.values())
        with self.assertRaises(ValidationError):
            pilot._run(historical)
        self.record("access_policy")
        self.assertEqual(before, list(historical.decisions.values()))

    def test_static_and_protected_media_under_debug_false(self):
        for asset in (*live.STATIC_ASSETS, *pilot.DASHBOARD_ASSETS):
            response = Client().get("/static/" + asset)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"isolated static fixture")
        self.assertEqual(Client().get("/media/protected/secret.pdf").status_code, 404)

    def business_state(self):
        result = {}
        for app in ("accounts", "fund"):
            for model in apps.get_app_config(app).get_models():
                if model.__name__ in {"AuditLog", "LocalAccessWindowDecision"}:
                    continue
                result[model._meta.label] = hashlib.sha256(json.dumps(list(model.objects.order_by("pk").values()),
                    default=str, sort_keys=True).encode()).hexdigest()
        return result

    def test_external_founder_read_route_matrix_no_business_writes(self):
        self.open()
        client = self.public(self.admin)
        before = self.business_state()
        for _, path, roles in ROUTE_PERMISSION_MATRIX:
            if 200 not in roles.get("Founder Admin", []):
                continue
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200, path)
        self.assertEqual(before, self.business_state())

    def test_missing_preferences_get_and_head_do_not_create_records(self):
        self.open()
        client = self.public(self.member)
        UserPreference.objects.filter(user=self.member).delete()
        before = list(UserPreference.objects.values())
        for path in (reverse("dashboard"), reverse("user_settings")):
            for method in (client.get, client.head):
                self.assertEqual(method(path).status_code, 200)
        self.assertEqual(before, list(UserPreference.objects.values()))

    def test_missing_member_account_safe_empty_read_without_creation(self):
        self.open()
        client = self.public(self.admin)
        self.assertFalse(MemberAccount.objects.filter(member=self.admin.profile).exists())
        before = list(MemberAccount.objects.values())
        response = client.get(reverse("my_member_account"))
        self.assertContains(response, "Member account not yet prepared")
        self.assertEqual(before, list(MemberAccount.objects.values()))

    def test_month_close_get_does_not_refresh_or_create_checklist(self):
        self.open()
        client = self.public(self.admin)
        before = self.business_state()
        with patch("fund.views.refresh_month_close_checklist") as refresh:
            response = client.get(reverse("monthly_close_checklist", args=[self.latest.pk]))
            self.assertContains(response, "Checklist not yet prepared")
            refresh.assert_not_called()
        self.assertEqual(before, self.business_state())
        checklist = MonthCloseChecklist.objects.create(monthly_valuation=self.latest)
        before = self.business_state()
        with patch("fund.views.refresh_month_close_checklist") as refresh:
            self.assertEqual(client.get(reverse("monthly_close_checklist", args=[self.latest.pk])).status_code, 200)
            refresh.assert_not_called()
        self.assertEqual(before, self.business_state())

    def test_year_end_get_does_not_create_checklist_or_decisions(self):
        period = ReportingPeriod.objects.create(fund=self.fund, period_reference="QA-READ-PERIOD", title="QA period",
            start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), base_currency=self.currency)
        self.open()
        client = self.public(self.admin)
        before = self.business_state()
        for name in ("reporting_checklist_detail", "reporting_checklist_complete"):
            self.assertEqual(client.get(reverse(name, args=[period.pk])).status_code, 200)
        self.assertEqual(before, self.business_state())
        self.assertFalse(YearEndChecklist.objects.filter(reporting_period=period).exists())

    def test_statement_context_without_loan_policy_is_read_only(self):
        record = MemberMonthlyStatement.objects.create(fund=self.fund, member=self.member.profile,
            monthly_valuation=self.latest, member_snapshot=self.latest.member_snapshots.get(member=self.member.profile),
            year=2026, month=9, statement_reference="QA-READ-STMT", status="published")
        LoanPolicySetting.objects.all().delete()
        self.open()
        client = self.public(self.member)
        before = self.business_state()
        self.assertEqual(client.get(reverse("my_statement_detail", args=[record.pk])).status_code, 200)
        self.assertEqual(before, self.business_state())
        self.assertFalse(LoanPolicySetting.objects.exists())

    def test_broader_module_object_isolation_both_directions(self):
        product = LoanProduct.objects.create(fund=self.fund, product_reference="QA-PRODUCT", name="QA product",
            currency=self.currency, maximum_amount=Decimal("100"))
        declaration = DistributionDeclaration.objects.create(fund=self.fund, declaration_reference="QA-DIST", title="QA allocation",
            eligibility_date=self.today, total_distribution_amount=Decimal("50"), currency=self.currency)
        records = {}
        for user in (self.member, self.other):
            withdrawal = WithdrawalRequest.objects.create(member=user.profile, fund=self.fund, request_reference="QA-WD-" + str(user.pk),
                request_type="partial_amount", requested_amount=Decimal("25"), reason="Isolated QA")
            loan = LoanApplication.objects.create(fund=self.fund, application_reference="QA-LOAN-" + str(user.pk),
                applicant_member=user.profile, applicant_user=user, loan_product=product, requested_amount=Decimal("50"),
                currency=self.currency, requested_term_months=2, proposed_purpose="Isolated QA")
            distribution = DistributionEntitlement.objects.create(distribution_declaration=declaration,
                entitlement_reference="QA-ENT-" + str(user.pk), member=user.profile, user=user, currency=self.currency, status="posted")
            records[user.pk] = [("my_withdrawal_detail", withdrawal.pk), ("my_loan_application_detail", loan.pk), ("my_distribution_detail", distribution.pk)]
        private = GovernanceDocument.objects.create(title="QA Internal Governance", document_type="constitution", version="1",
            status="current", is_current=True, visibility="admins_only", uploaded_by=self.admin)
        self.open()
        for user, other in ((self.member, self.other), (self.other, self.member)):
            client = self.public(user)
            for name, pk in records[other.pk]:
                with self.subTest(user=user.pk, route=name):
                    self.assertIn(client.get(reverse(name, args=[pk])).status_code, (403, 404))
            for name in ("governance_document_detail", "governance_document_download"):
                self.assertIn(client.get(reverse(name, args=[private.pk])).status_code, (403, 404))
            self.assertIn(client.get(reverse("investment_transaction_list")).status_code, (403, 404))

    def test_access_substitution_after_approval_is_rejected(self):
        self.prepare()
        self.window = law.approve_local_access_window(self.window, self.admin)
        evidence = law.create_cloudflare_access_evidence(self.admin, self.profile, {"approved_user_count": 3})
        with self.assertRaises(ValidationError):
            pilot.record_access_review(self.run, self.admin, evidence, confirmed_by_operator=True, no_bypass=True, separate_credentials=True)
        self.window.refresh_from_db()
        self.assertEqual(self.window.cloudflare_access_evidence_id, self.evidence.pk)

    def test_archive_path_traversal_rejected_without_reading_external_file(self):
        self.open()
        self.close()
        self.run = pilot.complete_verification(self.run, self.admin)
        archive = law.generate_local_access_window_archive(self.window, self.admin)
        type(archive).objects.filter(pk=archive.pk).update(archive_file="../escape.zip")
        from django.core.exceptions import SuspiciousFileOperation
        with self.assertRaises((ValidationError, PermissionDenied, SuspiciousFileOperation)):
            pilot.require_archive(self.window)

    def test_integrity_get_does_not_seed_or_update_definitions(self):
        self.open()
        client = self.public(self.admin)
        before = self.business_state()
        with patch("fund.views.seed_integrity_check_definitions") as seed:
            for name in ("integrity_dashboard", "integrity_check_list"):
                self.assertEqual(client.get(reverse(name)).status_code, 200)
            seed.assert_not_called()
        self.assertEqual(before, self.business_state())

    def test_policy_get_pages_use_unsaved_defaults_without_business_writes(self):
        LoanPolicySetting.objects.all().delete()
        self.open()
        client = self.public(self.admin)
        before = self.business_state()
        names = ("loan_policy", "loan_risk_policy", "investment_policy", "investment_risk_policy",
                 "distribution_policy", "withdrawal_policy", "membership_policy", "notification_policy",
                 "reporting_policy", "integrity_policy", "remediation_policy", "production_simulation_policy")
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(client.get(reverse(name)).status_code, 200)
        self.assertEqual(before, self.business_state())

    def test_existing_protected_archive_gets_only_append_audit_not_status_changes(self):
        period = ReportingPeriod.objects.create(fund=self.fund, period_reference="QA-DOWNLOAD-PERIOD", title="QA period",
            start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), base_currency=self.currency)
        server = models.StagingServerProfile.objects.create(profile_reference="QA-SERVER", name="QA server")
        objects = [
            (models.SimulationEvidenceArchive.objects.create(archive_reference="QA-SIM", title="QA", status="completed"), "file", "simulation_archive_download"),
            (models.StagingReleaseArtifact.objects.create(artifact_reference="QA-STAGE", title="QA", status="completed"), "file", "staging_artifact_download"),
            (models.StagingReadinessPack.objects.create(pack_reference="QA-READY", title="QA"), "evidence_archive", "staging_readiness_pack_archive_download"),
            (models.ReadinessBlockerClosurePlan.objects.create(plan_reference="QA-CLOSURE", title="QA"), "evidence_archive", "readiness_closure_plan_archive_download"),
            (models.StagingDeploymentRehearsal.objects.create(rehearsal_reference="QA-REHEARSAL", staging_server_profile=server, title="QA"), "evidence_archive", "staging_rehearsal_archive_download"),
        ]
        for obj, field, _ in objects:
            getattr(obj, field).save("qa.fixture", ContentFile(b"isolated download fixture"), save=True)
        path = Path(settings.PROTECTED_MEDIA_ROOT) / "qa-pack.fixture"
        path.write_bytes(b"isolated download fixture")
        export = models.ExportPack.objects.create(reporting_period=period, fund=self.fund, pack_reference="QA-EXPORT",
            pack_type="accountant_pack", title="QA", status="completed", file=str(path), filename=path.name)
        self.open()
        client = self.public(self.admin)
        for obj, _, name in [*objects, (export, "file", "reporting_export_pack_download")]:
            with self.subTest(name=name):
                before = self.business_state()
                response = client.get(reverse(name, args=[obj.pk]))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(b"".join(response.streaming_content), b"isolated download fixture")
                self.assertEqual(before, self.business_state())

    def test_get_action_branches_neither_seed_scenarios_nor_generate_loan_schedule(self):
        product = LoanProduct.objects.create(fund=self.fund, product_reference="QA-GET-PRODUCT", name="QA product",
            currency=self.currency, maximum_amount=Decimal("100"))
        account = models.LoanAccount.objects.create(loan_reference="QA-GET-LOAN", fund=self.fund, member=self.member.profile,
            user=self.member, loan_product=product, principal_amount=Decimal("50"), currency=self.currency, term_months=2,
            total_repayable_amount=Decimal("50"), outstanding_principal=Decimal("50"), outstanding_total=Decimal("50"))
        self.open()
        client = self.public(self.admin)
        for name, args, helper in (("governance_scenario_seed", [], "seed_scenario_templates"),
                                   ("loan_account_generate_schedule", [account.pk], "generate_loan_repayment_schedule")):
            before = self.business_state()
            with patch("fund.views." + helper) as write:
                response = client.get(reverse(name, args=args), follow=True)
                self.assertEqual(response.status_code, 200)
                write.assert_not_called()
            self.assertEqual(before, self.business_state())

    def test_commands_create_only_and_manual_evidence_workflow(self):
        law.cancel_local_access_window(self.window, self.admin, "Isolated command test")
        before_users = list(get_user_model().objects.values())
        output = StringIO()
        call_command("create_three_user_pilot", founder=self.admin.email, user_a=self.member.email,
                     user_b=self.other.email, stdout=output)
        self.run = ThreeUserPilotRun.objects.get(reference=json.loads(output.getvalue())["run"])
        self.window = self.run.window
        self.assertEqual(self.window.status, "scheduled")
        self.assertEqual(before_users, list(get_user_model().objects.values()))
        evidence = law.create_cloudflare_access_evidence(self.admin, self.profile, {"approved_user_count": 3})
        call_command("record_three_user_access_review", run=self.run.reference, access_evidence=evidence.evidence_reference,
                     confirmed_by_operator=True, no_bypass=True, separate_credentials=True, stdout=StringIO())
        for code in ("access_policy", "emergency_plan"):
            call_command("record_three_user_pilot_check", run=self.run.reference, scope="shared", check=code,
                         result="passed", confirmed_by_operator=True, stdout=StringIO())
        record = self.backup("pre_window")
        call_command("record_three_user_pilot_backup", run=self.run.reference, backup=record.backup_reference,
                     phase="pre_window", stdout=StringIO())
        call_command("run_three_user_pilot_preflight", run=self.run.reference, fail_on_error=True, stdout=StringIO())
        self.window = law.approve_local_access_window(self.window, self.admin)
        self.window = law.open_local_access_window(self.window, self.admin, True)
        call_command("begin_three_user_pilot_shutdown", run=self.run.reference, stdout=StringIO())
        self.close(live_checks=False)
        call_command("complete_three_user_pilot_verification", run=self.run.reference, failed_scope="user_a",
                     failed_check="other_search_hidden", confirmed_by_operator=True, stdout=StringIO())
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, "failed")


class ThreeUserMigrationTests(TransactionTestCase):
    def test_additive_migration_reverses_and_reapplies_in_test_database_only(self):
        expected = {"fund_threeuserpilotrun", "fund_threeuserpilotparticipant", "fund_threeuserpilotcheck",
                    "fund_threeuseraccessreview", "fund_threeuserpilotsignoff"}
        existing = set(connection.introspection.table_names())
        self.assertTrue(expected.issubset(existing))
        try:
            MigrationExecutor(connection).migrate([("fund", "0031_founder_live_access_verification")])
            self.assertEqual(set(connection.introspection.table_names()), existing - expected)
        finally:
            MigrationExecutor(connection).migrate([("fund", "0032_three_user_read_only_pilot")])
        self.assertEqual(set(connection.introspection.table_names()), existing)
