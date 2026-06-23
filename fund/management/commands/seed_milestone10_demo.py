from datetime import date

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from accounts.models import AccountLockout, MemberProfile, Role, SecurityPolicySetting, UserTwoFactor
from accounts.security import record_failed_login, record_successful_login
from fund.models import Currency


class Command(BaseCommand):
    help = "Seed Milestone 10 security policy, login attempts, and a privileged user missing 2FA."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="Founders!2026")

    def handle(self, *args, **options):
        call_command("seed_milestone9_demo", verbosity=0)
        User = get_user_model()
        admin = User.objects.get(email="founder.admin@firstprincipalfund.local")
        gbp = Currency.objects.get(code="GBP")

        policy_defaults = {
            "require_2fa_for_privileged_roles": True,
            "allow_member_optional_2fa": True,
            "allow_2fa_reset_by_founder_admin": True,
            "session_timeout_minutes": 30,
            "max_failed_login_attempts": 5,
            "login_lockout_minutes": 15,
            "password_min_length": 12,
            "require_password_complexity": True,
            "secure_media_downloads": True,
            "production_security_warnings_enabled": True,
            "updated_by": admin,
        }
        policy = SecurityPolicySetting.objects.first()
        if policy is None:
            SecurityPolicySetting.objects.create(**policy_defaults)
        else:
            for field, value in policy_defaults.items():
                setattr(policy, field, value)
            policy.save()

        treasurer_role = Role.objects.get(name="Treasurer")
        treasurer, _ = User.objects.update_or_create(
            email="security.treasurer@firstprincipalfund.local",
            defaults={
                "username": "security_treasurer",
                "first_name": "Security",
                "last_name": "Treasurer",
                "is_staff": False,
                "is_active": True,
            },
        )
        treasurer.set_password(options["password"])
        treasurer.save(update_fields=["password", "username", "first_name", "last_name", "is_staff", "is_active"])
        MemberProfile.objects.update_or_create(
            user=treasurer,
            defaults={
                "membership_number": "FPF-M10-SEC",
                "role": treasurer_role,
                "status": MemberProfile.Status.ACTIVE,
                "default_currency": gbp,
                "date_joined_fund": date.today(),
            },
        )
        UserTwoFactor.objects.update_or_create(user=treasurer, defaults={"secret": "", "is_enabled": False})

        AccountLockout.objects.filter(email_or_username__in=["m10.failed@example.local", "locked.m10@example.local"]).delete()
        record_failed_login("m10.failed@example.local", reason="demo_invalid_credentials")
        record_failed_login("m10.failed@example.local", reason="demo_invalid_credentials")
        for _ in range(5):
            record_failed_login("locked.m10@example.local", reason="demo_lockout")
        record_successful_login(admin.email, admin)

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded Milestone 10 demo data. Development 2FA bypass is environment-controlled with SECURITY_DEVELOPMENT_2FA_BYPASS."
            )
        )
