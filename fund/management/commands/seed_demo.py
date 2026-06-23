from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import MemberProfile, Role
from fund.models import Currency, Fund
from fund.services import ensure_member_account


ROLE_FIXTURES = [
    ("Founder Admin", True, False, "Full access to manage the fund foundation."),
    ("Founder Member", False, False, "Founder member with member dashboard access."),
    ("Treasurer", True, False, "Privileged finance operator for later contribution and close workflows."),
    ("Secretary", True, False, "Privileged governance and document operator."),
    ("Auditor", True, False, "Read-only audit role for financial records and reports."),
    ("Loans Officer", False, True, "Future role only; loans are disabled in Phase 1."),
    ("Investment Officer", False, True, "Future role only; no Milestone 14 investment write permissions by default."),
    ("Read-Only Member", False, False, "Member with read-only access."),
]

FOUNDER_USERS = [
    {
        "email": "founder.admin@firstprincipalfund.local",
        "username": "founder_admin",
        "first_name": "Founder",
        "last_name": "Admin",
        "role": "Founder Admin",
        "membership_number": "FPF-001",
        "is_staff": True,
        "is_superuser": True,
    },
    {
        "email": "founder.member1@firstprincipalfund.local",
        "username": "founder_member_1",
        "first_name": "Founder",
        "last_name": "Member One",
        "role": "Founder Member",
        "membership_number": "FPF-002",
        "is_staff": False,
        "is_superuser": False,
    },
    {
        "email": "founder.member2@firstprincipalfund.local",
        "username": "founder_member_2",
        "first_name": "Founder",
        "last_name": "Member Two",
        "role": "Founder Member",
        "membership_number": "FPF-003",
        "is_staff": False,
        "is_superuser": False,
    },
]


class Command(BaseCommand):
    help = "Seed Milestone 1 demo fund, currencies, roles, and founder users."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default="Founders!2026",
            help="Password to set for the three demo users.",
        )

    def handle(self, *args, **options):
        password = options["password"]
        gbp, _ = Currency.objects.update_or_create(
            code="GBP",
            defaults={
                "name": "Pound Sterling",
                "symbol": "GBP",
                "is_base_currency": True,
                "is_active": True,
            },
        )
        Currency.objects.update_or_create(
            code="USD",
            defaults={
                "name": "US Dollar",
                "symbol": "USD",
                "is_base_currency": False,
                "is_active": True,
            },
        )

        fund, _ = Fund.objects.update_or_create(
            name="First Principal Fund",
            defaults={
                "base_currency": gbp,
                "monthly_contribution_amount": Decimal("100.00"),
                "phase": "Phase 1",
                "current_month_status": Fund.MonthStatus.OPEN,
            },
        )

        role_map = {}
        for name, privileged, future_ready, description in ROLE_FIXTURES:
            role, _ = Role.objects.update_or_create(
                slug=slugify(name),
                defaults={
                    "name": name,
                    "is_privileged": privileged,
                    "is_future_ready": future_ready,
                    "description": description,
                },
            )
            role_map[name] = role

        User = get_user_model()
        founder_admin = None
        founder_profiles = []
        for fixture in FOUNDER_USERS:
            user, _ = User.objects.update_or_create(
                email=fixture["email"],
                defaults={
                    "username": fixture["username"],
                    "first_name": fixture["first_name"],
                    "last_name": fixture["last_name"],
                    "is_staff": fixture["is_staff"],
                    "is_superuser": fixture["is_superuser"],
                    "is_active": True,
                },
            )
            user.set_password(password)
            user.save(update_fields=["password", "username", "first_name", "last_name", "is_staff", "is_superuser", "is_active"])
            profile, _ = MemberProfile.objects.update_or_create(
                user=user,
                defaults={
                    "membership_number": fixture["membership_number"],
                    "role": role_map[fixture["role"]],
                    "status": MemberProfile.Status.ACTIVE,
                    "default_currency": gbp,
                    "date_joined_fund": timezone.localdate(),
                },
            )
            founder_profiles.append(profile)
            if fixture["role"] == "Founder Admin":
                founder_admin = user

        for profile in founder_profiles:
            ensure_member_account(profile, fund, actor=founder_admin)

        if options["verbosity"] > 0:
            self.stdout.write(self.style.SUCCESS("Seeded Milestone 1 demo data."))
            self.stdout.write(f"Fund: {fund.name}")
            self.stdout.write("Demo password for all seeded users: " + password)
