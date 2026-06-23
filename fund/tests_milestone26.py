import importlib
import os
import shutil
import sys
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.deployment_hardening import (
    can_manage_deployment_hardening,
    can_view_deployment_hardening,
    check_admin_url_hardening,
    check_email_smtp_settings,
    check_protected_media_configuration,
    create_production_preflight_check,
    redact_env_value,
    run_production_preflight_check,
)
from fund.models import (
    AuditLog,
    Fund,
    ProductionHardeningDecision,
    ProductionPreflightCheck,
    ProductionPreflightItem,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone26DeploymentHardeningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m26@firstprincipalfund.local", "Auditor", "FPF-M26-A")
        cls.treasurer = cls._create_profile_user("treasurer.m26@firstprincipalfund.local", "Treasurer", "FPF-M26-T")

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
        self.addCleanup(lambda: shutil.rmtree(self.tmpdir, ignore_errors=True))

    def _prod_env(self):
        return {
            "DJANGO_SETTINGS_MODULE": "first_principal_fund.settings_prod",
            "SECRET_KEY": "x" * 64,
            "DATABASE_URL": "postgresql://fpf_user:db-password@db:5432/first_principal_fund",
            "ALLOWED_HOSTS": "app.example.com",
            "CSRF_TRUSTED_ORIGINS": "https://app.example.com",
            "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "EMAIL_HOST": "smtp.example.com",
            "EMAIL_PORT": "587",
            "EMAIL_HOST_USER": "smtp-user",
            "EMAIL_HOST_PASSWORD": "smtp-password",
            "DEFAULT_FROM_EMAIL": "no-reply@example.com",
            "SERVER_EMAIL": "server@example.com",
            "ADMIN_EMAILS": "admin@example.com",
            "PROTECTED_MEDIA_ROOT": str(self.tmpdir / "media" / "protected"),
            "BACKUP_ROOT": str(self.tmpdir / "backups"),
            "STATIC_ROOT": str(self.tmpdir / "staticfiles"),
            "MEDIA_ROOT": str(self.tmpdir / "media"),
            "SECURE_SSL_REDIRECT": "True",
            "SECURE_HSTS_SECONDS": "31536000",
            "SECURE_HSTS_INCLUDE_SUBDOMAINS": "True",
            "SECURE_HSTS_PRELOAD": "False",
            "SECURITY_DEVELOPMENT_2FA_BYPASS": "False",
        }

    def test_production_settings_fail_fast_and_secure_defaults(self):
        sys.modules.pop("first_principal_fund.settings_prod", None)
        with patch.dict(os.environ, {"SECRET_KEY": ""}, clear=False):
            with self.assertRaises(ImproperlyConfigured):
                importlib.import_module("first_principal_fund.settings_prod")

        sys.modules.pop("first_principal_fund.settings_prod", None)
        with patch.dict(os.environ, self._prod_env(), clear=False):
            module = importlib.import_module("first_principal_fund.settings_prod")
            self.assertFalse(module.DEBUG)
            self.assertEqual(module.SECRET_KEY, "x" * 64)
            self.assertTrue(module.SESSION_COOKIE_SECURE)
            self.assertTrue(module.CSRF_COOKIE_SECURE)
            self.assertFalse(module.SECURITY_DEVELOPMENT_2FA_BYPASS)
            self.assertEqual(module.EMAIL_BACKEND, "django.core.mail.backends.smtp.EmailBackend")
        sys.modules.pop("first_principal_fund.settings_prod", None)

    def test_preflight_creates_items_redacts_secrets_and_blocks_critical(self):
        self.assertTrue(can_view_deployment_hardening(self.admin))
        self.assertTrue(can_view_deployment_hardening(self.auditor))
        self.assertTrue(can_manage_deployment_hardening(self.admin))
        self.assertFalse(can_manage_deployment_hardening(self.auditor))
        self.assertFalse(can_view_deployment_hardening(self.member))

        check = create_production_preflight_check(self.admin, fund=self.fund)
        run_production_preflight_check(check, actor=self.admin)
        check.refresh_from_db()
        self.assertTrue(check.items.exists())
        self.assertEqual(check.status, ProductionPreflightCheck.Status.FAILED)
        self.assertTrue(check.items.filter(status=ProductionPreflightItem.Status.FAILED, severity=ProductionPreflightItem.Severity.CRITICAL).exists())
        self.assertNotIn("dev-only-change-me", "\n".join(check.items.values_list("actual_result", flat=True)))
        self.assertEqual(redact_env_value("SECRET_KEY", "abc"), "***redacted***")
        self.assertTrue(ProductionHardeningDecision.objects.filter(preflight_check=check).exists())

    def test_permissions_routes_search_and_auditor_read_only(self):
        check = create_production_preflight_check(self.admin, fund=self.fund)
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("deployment_hardening_dashboard")).status_code, 200)
        self.assertContains(self.client.get(reverse("dashboard")), "Production Preflight")
        response = self.client.get(reverse("global_search"), {"q": check.check_reference})
        self.assertContains(response, "Deployment Hardening")
        self.client.logout()

        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("deployment_hardening_dashboard")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard")), "Production Preflight")
        response = self.client.get(reverse("global_search"), {"q": check.check_reference})
        self.assertNotContains(response, "Deployment Hardening")
        self.client.logout()

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("deployment_hardening_dashboard")).status_code, 200)
        self.assertNotContains(self.client.get(reverse("deployment_hardening_dashboard")), "New Preflight")
        self.assertEqual(self.client.get(reverse("production_preflight_new")).status_code, 403)

    def test_healthcheck_safe_json_and_regression_routes(self):
        response = self.client.get(reverse("health_check"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("status", payload)
        self.assertIn("database", payload)
        self.assertNotIn("SECRET_KEY", response.content.decode())
        self.assertNotIn("DATABASE_URL", response.content.decode())

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("ledger_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("phase1_dashboard")).status_code, 410)
        self.assertEqual(self.client.get(reverse("global_search"), {"q": "fund"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("user_settings")).status_code, 200)
        self.assertEqual(self.client.get(reverse("production_simulation_dashboard")).status_code, 200)

    def test_static_assets_protected_media_and_admin_url_checks(self):
        static_root = Path(__file__).resolve().parents[1] / "static"
        self.assertTrue((static_root / "images" / "brand" / "fpf_logo.png").exists())
        self.assertTrue((static_root / "images" / "brand" / "favicon-512.png").exists())
        self.assertTrue((static_root / "videos" / "login_background.mp4").exists())

        with override_settings(MEDIA_ROOT=self.tmpdir / "media", STATIC_ROOT=self.tmpdir / "static", PROTECTED_MEDIA_ROOT=self.tmpdir / "media" / "protected-missing"):
            result = check_protected_media_configuration()
            self.assertEqual(result["status"], ProductionPreflightItem.Status.WARNING)

        with override_settings(ADMIN_URL_PATH="admin/"):
            self.assertEqual(check_admin_url_hardening()["status"], ProductionPreflightItem.Status.WARNING)
        with override_settings(ADMIN_URL_PATH="private-admin/"):
            self.assertEqual(check_admin_url_hardening()["status"], ProductionPreflightItem.Status.PASSED)

    def test_email_preflight_validates_without_sending_by_default(self):
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"):
            result = check_email_smtp_settings(env={})
            self.assertEqual(result["status"], ProductionPreflightItem.Status.FAILED)

        call_command("email_preflight", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("email_preflight", "--send-test", stdout=StringIO())

    def test_commands_and_reports_run_and_audit(self):
        call_command("seed_milestone26_demo", verbosity=0)
        call_command("seed_milestone26_demo", verbosity=0)
        self.assertEqual(ProductionPreflightCheck.objects.filter(check_reference="FPF-PREFLIGHT-M26-DEMO").count(), 1)

        call_command("production_settings_check", stdout=StringIO())
        call_command("protected_media_check", stdout=StringIO())
        call_command("deployment_hardening_status", stdout=StringIO())
        call_command("production_preflight", stdout=StringIO())

        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("deployment_hardening_reports"), {"report_type": "runs", "download": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="production hardening report exported").exists())

        call_command("route_permission_check", stdout=StringIO())
        from fund.models import RoutePermissionCheckRun

        route_run = RoutePermissionCheckRun.objects.latest("created_at")
        paths = [row["path"] for row in route_run.results]
        self.assertIn("/health/", paths)
        self.assertIn("/deployment-hardening/", paths)
