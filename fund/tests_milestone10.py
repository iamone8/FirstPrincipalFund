import shutil
import tempfile
from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import AccountLockout, LoginAttempt, MemberProfile, Role, SecurityPolicySetting
from accounts.security import (
    confirm_two_factor,
    get_security_policy,
    get_two_factor,
    start_two_factor_setup,
    totp_code,
)
from fund.models import AuditLog, BankAccount, BankStatementImport, Fund, GovernanceDocument
from fund.services import (
    approve_governance_document,
    create_bank_account,
    create_bank_statement_import,
    upload_governance_document,
)


class Milestone10SecurityTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_root)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.media_root, ignore_errors=True))

        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        self.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        self.treasurer = self._create_profile_user("treasurer.m10@firstprincipalfund.local", "Treasurer", "FPF-M10-T")
        self.auditor = self._create_profile_user("auditor.m10@firstprincipalfund.local", "Auditor", "FPF-M10-A")
        self.bank_account = create_bank_account(
            fund=self.fund,
            account_name="Security Test Account",
            bank_name="Demo Bank",
            account_type=BankAccount.AccountType.CURRENT,
            account_number_masked="****1010",
            currency=self.fund.base_currency,
            opening_balance=Decimal("0.00"),
            current_balance=Decimal("0.00"),
            actor=self.admin,
        )

    def _create_profile_user(self, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = self.User.objects.create_user(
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
            default_currency=self.fund.base_currency,
            date_joined_fund=date.today(),
        )
        return user

    def _csv_upload(self, name="security-bank.csv"):
        return SimpleUploadedFile(
            name,
            b"Date,Description,Reference,Amount,Balance\n2026-06-16,Security test,FPF,10.00,10.00\n",
            content_type="text/csv",
        )

    def _bank_import(self):
        return create_bank_statement_import(
            bank_account=self.bank_account,
            import_file=self._csv_upload(),
            original_filename="security-bank.csv",
            imported_by=self.admin,
        )

    def _document(self, visibility=GovernanceDocument.Visibility.ALL_MEMBERS, document_type=GovernanceDocument.DocumentType.PRIVACY_POLICY):
        document = upload_governance_document(
            title=f"Security Document {visibility}",
            document_type=document_type,
            version=visibility,
            file=ContentFile(b"security document", name=f"{visibility}.txt"),
            uploaded_by=self.admin,
            visibility=visibility,
        )
        return approve_governance_document(document, self.admin, reason="Security test approval")

    @override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=False)
    def test_privileged_user_without_2fa_is_redirected_to_setup(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("security_2fa_setup"), response["Location"])
        self.assertTrue(AuditLog.objects.filter(action="denied access attempt to sensitive area").exists())

    @override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=False)
    def test_non_privileged_member_can_login_without_forced_2fa(self):
        response = self.client.post(
            reverse("login"),
            {"username": self.member1.user.email, "password": "Founders!2026"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard"))

    def test_user_can_enable_totp_and_invalid_code_is_rejected(self):
        two_factor = start_two_factor_setup(self.member1.user, actor=self.member1.user)
        invalid_code = "000000" if totp_code(two_factor.secret) != "000000" else "111111"

        with self.assertRaises(ValueError):
            confirm_two_factor(self.member1.user, invalid_code, actor=self.member1.user)

        confirm_two_factor(self.member1.user, totp_code(two_factor.secret), actor=self.member1.user)
        two_factor.refresh_from_db()
        self.assertTrue(two_factor.is_enabled)
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("2FA setup started", actions)
        self.assertIn("2FA enabled", actions)

    @override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=False)
    def test_2fa_enabled_user_must_provide_otp_after_password(self):
        two_factor = start_two_factor_setup(self.admin, actor=self.admin)
        confirm_two_factor(self.admin, totp_code(two_factor.secret), actor=self.admin)

        response = self.client.post(reverse("login"), {"username": self.admin.email, "password": "Founders!2026"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("security_2fa_login"))

        response = self.client.post(reverse("security_2fa_login"), {"code": totp_code(two_factor.secret)})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard"))
        self.assertTrue(LoginAttempt.objects.filter(user=self.admin, success=True).exists())

    def test_founder_admin_can_reset_another_users_2fa_with_reason(self):
        two_factor = start_two_factor_setup(self.member1.user, actor=self.member1.user)
        confirm_two_factor(self.member1.user, totp_code(two_factor.secret), actor=self.member1.user)
        self.client.login(email=self.admin.email, password="Founders!2026")

        response = self.client.post(reverse("reset_2fa", args=[self.member1.user.pk]), {"reason": "Verified member identity by phone."})

        self.assertEqual(response.status_code, 302)
        two_factor.refresh_from_db()
        self.assertFalse(two_factor.is_enabled)
        self.assertEqual(two_factor.reset_by, self.admin)
        self.assertTrue(AuditLog.objects.filter(action="2FA reset by admin", reason="Verified member identity by phone.").exists())

    def test_login_lockout_records_attempts_and_unlock_command_resets(self):
        policy = get_security_policy()
        policy.max_failed_login_attempts = 2
        policy.login_lockout_minutes = 15
        policy.save()
        email = self.member1.user.email

        self.client.post(reverse("login"), {"username": email, "password": "wrong"})
        self.client.post(reverse("login"), {"username": email, "password": "wrong"})
        lockout = AccountLockout.objects.get(email_or_username=email)
        self.assertTrue(lockout.is_locked)
        self.assertEqual(LoginAttempt.objects.filter(email_or_username=email, success=False).count(), 2)

        response = self.client.post(reverse("login"), {"username": email, "password": "Founders!2026"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse("_auth_user_id" in self.client.session)

        call_command("unlock_user", email=email, reason="Manual verification", verbosity=0)
        lockout.refresh_from_db()
        self.assertEqual(lockout.failed_attempt_count, 0)
        self.assertIsNone(lockout.locked_until)
        self.assertTrue(AuditLog.objects.filter(action="account unlocked", reason="Manual verification").exists())

        response = self.client.post(reverse("login"), {"username": email, "password": "Founders!2026"})
        self.assertEqual(response.status_code, 302)

    def test_governance_document_download_uses_visibility_and_audit(self):
        member_document = self._document(GovernanceDocument.Visibility.ALL_MEMBERS, GovernanceDocument.DocumentType.CODE_OF_CONDUCT)
        admin_document = self._document(GovernanceDocument.Visibility.ADMINS_ONLY, GovernanceDocument.DocumentType.RISK_POLICY)

        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("governance_document_download", args=[member_document.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("governance_document_download", args=[admin_document.pk])).status_code, 403)

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("governance_document_download", args=[admin_document.pk])).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="governance document downloaded").exists())

    def test_bank_import_download_is_restricted_to_bank_view_roles(self):
        import_batch = self._bank_import()

        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("bank_import_download", args=[import_batch.pk])).status_code, 403)

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("bank_import_download", args=[import_batch.pk])).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="bank CSV downloaded", object_id=str(import_batch.pk)).exists())

    def test_security_policy_changes_are_founder_admin_only_and_audited(self):
        self.client.login(email=self.treasurer.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("security_policy")).status_code, 403)

        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.post(
            reverse("security_policy"),
            {
                "require_2fa_for_privileged_roles": "on",
                "allow_member_optional_2fa": "on",
                "allow_2fa_reset_by_founder_admin": "on",
                "session_timeout_minutes": "45",
                "max_failed_login_attempts": "4",
                "login_lockout_minutes": "20",
                "password_min_length": "14",
                "require_password_complexity": "on",
                "secure_media_downloads": "on",
                "production_security_warnings_enabled": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        policy = SecurityPolicySetting.objects.first()
        self.assertEqual(policy.session_timeout_minutes, 45)
        self.assertTrue(AuditLog.objects.filter(action="security policy changed").exists())

    def test_security_status_command_reports_warnings_and_2fa_gaps(self):
        output = StringIO()

        call_command("security_status", stdout=output)

        status = output.getvalue()
        self.assertIn("DEBUG:", status)
        self.assertIn("Privileged users without 2FA:", status)
        self.assertIn("Development 2FA bypass:", status)

    def test_password_policy_enforces_length_and_complexity(self):
        policy = get_security_policy()
        policy.password_min_length = 14
        policy.require_password_complexity = True
        policy.save()

        with self.assertRaises(ValidationError):
            validate_password("short")
        with self.assertRaises(ValidationError):
            validate_password("longenoughbutplain")
        validate_password("LongEnough!2026")

    def test_applicant_without_member_profile_cannot_access_dashboard(self):
        applicant = self.User.objects.create_user(
            email="applicant.security@firstprincipalfund.local",
            username="applicant_security",
            password="Founders!2026",
        )
        self.client.force_login(applicant)

        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)

    def test_seed_milestone10_demo_command_creates_security_data(self):
        call_command("seed_milestone10_demo", verbosity=0)

        self.assertTrue(SecurityPolicySetting.objects.exists())
        self.assertTrue(LoginAttempt.objects.filter(email_or_username="m10.failed@example.local").exists())
        self.assertTrue(self.User.objects.filter(email="security.treasurer@firstprincipalfund.local").exists())
