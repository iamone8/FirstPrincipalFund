import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import MemberProfile, Role
from fund.services import write_audit_log


NEW_ADMIN_EMAIL = "ryanzviuya@gmail.com"
OLD_DEMO_ADMIN_EMAIL = "founder.admin@firstprincipalfund.local"
FOUNDER_ADMIN_ROLE = "Founder Admin"
PASSWORD_ENV_VAR = "FPF_FOUNDER_ADMIN_PASSWORD"


def _safe_account_state(user, profile=None):
    return {
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_active": user.is_active,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "profile_role": profile.role.name if profile and profile.role else "",
        "profile_status": profile.status if profile else "",
        "membership_number": profile.membership_number if profile else "",
    }


def _get_founder_admin_role():
    slug = slugify(FOUNDER_ADMIN_ROLE)
    role = Role.objects.filter(name=FOUNDER_ADMIN_ROLE).first() or Role.objects.filter(slug=slug).first()
    if role is None:
        return Role.objects.create(
            name=FOUNDER_ADMIN_ROLE,
            slug=slug,
            is_privileged=True,
            description="Full access to manage the fund foundation.",
        )

    changed = False
    if role.name != FOUNDER_ADMIN_ROLE:
        role.name = FOUNDER_ADMIN_ROLE
        changed = True
    if role.slug != slug:
        role.slug = slug
        changed = True
    if not role.is_privileged:
        role.is_privileged = True
        changed = True
    if not role.description:
        role.description = "Full access to manage the fund foundation."
        changed = True
    if changed:
        role.save(update_fields=["name", "slug", "is_privileged", "description", "updated_at"])
    return role


def _available_username(User, email):
    base = email.split("@", 1)[0][:140] or "founder_admin"
    username = base
    suffix = 1
    while User.objects.filter(username=username).exclude(email=email).exists():
        suffix += 1
        username = f"{base[:135]}{suffix}"
    return username


def _available_membership_number():
    preferred = "FPF-ADMIN-TZ"
    if not MemberProfile.objects.filter(membership_number=preferred).exists():
        return preferred
    return None


class Command(BaseCommand):
    help = "Create or update the real Founder Admin account and disable the old local demo admin."

    def handle(self, *args, **options):
        password = os.environ.get(PASSWORD_ENV_VAR)
        if not password:
            raise CommandError(
                f"{PASSWORD_ENV_VAR} is required. No Founder Admin password was set or changed."
            )

        User = get_user_model()
        normalized_email = User.objects.normalize_email(NEW_ADMIN_EMAIL)

        with transaction.atomic():
            role = _get_founder_admin_role()
            user, created = User.objects.get_or_create(
                email=normalized_email,
                defaults={
                    "username": _available_username(User, normalized_email),
                    "first_name": "Tendai",
                    "last_name": "Zviuya",
                    "is_active": True,
                    "is_staff": True,
                    "is_superuser": True,
                },
            )
            profile = getattr(user, "profile", None)
            before_state = _safe_account_state(user, profile)

            if not user.username:
                user.username = _available_username(User, normalized_email)
            user.first_name = "Tendai"
            user.last_name = "Zviuya"
            user.is_active = True
            user.is_staff = True
            user.is_superuser = True
            user.set_password(password)
            user.save(
                update_fields=[
                    "username",
                    "first_name",
                    "last_name",
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "password",
                ]
            )

            profile_defaults = {
                "role": role,
                "status": MemberProfile.Status.ACTIVE,
                "date_joined_fund": timezone.localdate(),
            }
            membership_number = _available_membership_number()
            if membership_number:
                profile_defaults["membership_number"] = membership_number

            profile, _profile_created = MemberProfile.objects.get_or_create(
                user=user,
                defaults=profile_defaults,
            )
            profile_changed = False
            if profile.role_id != role.id:
                profile.role = role
                profile_changed = True
            if profile.status != MemberProfile.Status.ACTIVE:
                profile.status = MemberProfile.Status.ACTIVE
                profile_changed = True
            if profile.date_joined_fund is None:
                profile.date_joined_fund = timezone.localdate()
                profile_changed = True
            if profile_changed:
                profile.save(update_fields=["role", "status", "date_joined_fund", "updated_at"])

            after_state = _safe_account_state(user, profile)
            after_state["password_updated_from_env"] = True
            write_audit_log(
                "founder admin account ensured",
                user,
                before_state=before_state,
                after_state=after_state,
                reason="ensure_founder_admin management command",
            )

            old_user = User.objects.filter(email=OLD_DEMO_ADMIN_EMAIL).first()
            old_disabled = False
            if old_user:
                old_profile = getattr(old_user, "profile", None)
                old_before_state = _safe_account_state(old_user, old_profile)
                if old_user.is_active or old_user.is_staff or old_user.is_superuser:
                    old_user.is_active = False
                    old_user.is_staff = False
                    old_user.is_superuser = False
                    old_user.save(update_fields=["is_active", "is_staff", "is_superuser"])
                    old_disabled = True
                write_audit_log(
                    "demo founder admin disabled",
                    old_user,
                    before_state=old_before_state,
                    after_state=_safe_account_state(old_user, old_profile),
                    reason="ensure_founder_admin management command",
                )

        action = "created" if created else "updated"
        self.stdout.write(self.style.SUCCESS(f"Founder Admin account {action}: {normalized_email}"))
        if old_user:
            status = "disabled" if old_disabled else "already disabled"
            self.stdout.write(f"Old demo admin account {status}: {OLD_DEMO_ADMIN_EMAIL}")
        else:
            self.stdout.write(f"Old demo admin account not found: {OLD_DEMO_ADMIN_EMAIL}")
        self.stdout.write(f"Password was read from {PASSWORD_ENV_VAR} and was not printed.")
