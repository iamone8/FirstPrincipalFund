from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from .managers import UserManager


class User(AbstractUser):
    email = models.EmailField(unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    objects = UserManager()

    def __str__(self):
        return self.get_full_name() or self.email


class Role(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True, blank=True)
    description = models.TextField(blank=True)
    is_privileged = models.BooleanField(default=False)
    is_future_ready = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class MemberProfile(models.Model):
    class Status(models.TextChoices):
        INVITED = "invited", "Invited"
        APPLICANT = "applicant", "Applicant"
        PENDING_APPROVAL = "pending_approval", "Pending Approval"
        APPROVED_NOT_ONBOARDED = "approved_not_onboarded", "Approved Not Onboarded"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        WITHDRAWN = "withdrawn", "Withdrawn"
        REJECTED = "rejected", "Rejected"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    membership_number = models.CharField(max_length=30, unique=True, null=True, blank=True)
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="profiles", null=True, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    next_of_kin = models.CharField(max_length=255, blank=True)
    nominee_beneficiary = models.CharField(max_length=255, blank=True)
    date_joined_fund = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.INVITED)
    default_currency = models.ForeignKey(
        "fund.Currency",
        on_delete=models.PROTECT,
        related_name="member_profiles",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["membership_number", "user__email"]

    def __str__(self):
        role = self.role.name if self.role else "No role"
        return f"{self.user.email} - {role}"


class UserPreference(models.Model):
    class Theme(models.TextChoices):
        LIGHT = "light", "Light"
        DARK = "dark", "Dark"
        SYSTEM = "system", "System/default"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preference")
    theme = models.CharField(max_length=20, choices=Theme.choices, default=Theme.SYSTEM)
    compact_density = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__email"]

    def __str__(self):
        return f"Preferences for {self.user.email}"


class UserTwoFactor(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="two_factor")
    secret = models.CharField(max_length=64, blank=True)
    is_enabled = models.BooleanField(default=False)
    setup_started_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    reset_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="two_factor_resets_performed",
        null=True,
        blank=True,
    )
    reset_at = models.DateTimeField(null=True, blank=True)
    reset_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__email"]

    def __str__(self):
        return f"2FA for {self.user.email}"


class LoginAttempt(models.Model):
    email_or_username = models.CharField(max_length=254)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="login_attempts", null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    success = models.BooleanField(default=False)
    failure_reason = models.CharField(max_length=160, blank=True)
    attempted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-attempted_at"]
        indexes = [
            models.Index(fields=["email_or_username", "attempted_at"]),
            models.Index(fields=["success"]),
        ]

    def __str__(self):
        status = "success" if self.success else "failed"
        return f"{self.email_or_username} - {status}"


class AccountLockout(models.Model):
    email_or_username = models.CharField(max_length=254, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="account_lockouts", null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)
    failed_attempt_count = models.PositiveIntegerField(default=0)
    last_failed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["email_or_username"]

    @property
    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def __str__(self):
        return f"{self.email_or_username} - {self.failed_attempt_count}"


class SecurityPolicySetting(models.Model):
    require_2fa_for_privileged_roles = models.BooleanField(default=True)
    allow_member_optional_2fa = models.BooleanField(default=True)
    allow_2fa_reset_by_founder_admin = models.BooleanField(default=True)
    session_timeout_minutes = models.PositiveIntegerField(default=30)
    max_failed_login_attempts = models.PositiveIntegerField(default=5)
    login_lockout_minutes = models.PositiveIntegerField(default=15)
    password_min_length = models.PositiveIntegerField(default=12)
    require_password_complexity = models.BooleanField(default=True)
    secure_media_downloads = models.BooleanField(default=True)
    production_security_warnings_enabled = models.BooleanField(default=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="updated_security_policies", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "security policy setting"
        verbose_name_plural = "security policy settings"

    def __str__(self):
        return "Security policy"
