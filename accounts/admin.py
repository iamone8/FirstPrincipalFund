from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AccountLockout, LoginAttempt, MemberProfile, Role, SecurityPolicySetting, User, UserPreference, UserTwoFactor


@admin.register(User)
class FirstPrincipalUserAdmin(UserAdmin):
    model = User
    list_display = ("email", "username", "first_name", "last_name", "is_staff", "is_active")
    list_filter = ("is_staff", "is_active", "is_superuser")
    ordering = ("email",)
    search_fields = ("email", "username", "first_name", "last_name")
    fieldsets = UserAdmin.fieldsets
    add_fieldsets = UserAdmin.add_fieldsets


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_privileged", "is_future_ready")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(MemberProfile)
class MemberProfileAdmin(admin.ModelAdmin):
    list_display = ("membership_number", "user", "role", "status", "default_currency", "date_joined_fund")
    list_filter = ("role", "status", "default_currency")
    search_fields = ("membership_number", "user__email", "user__first_name", "user__last_name")


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "theme", "compact_density", "updated_at")
    list_filter = ("theme", "compact_density")
    search_fields = ("user__email", "user__first_name", "user__last_name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(UserTwoFactor)
class UserTwoFactorAdmin(admin.ModelAdmin):
    list_display = ("user", "is_enabled", "confirmed_at", "last_used_at", "reset_by", "reset_at")
    list_filter = ("is_enabled",)
    search_fields = ("user__email",)
    readonly_fields = ("secret", "created_at", "updated_at", "last_used_at", "confirmed_at", "reset_at")


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ("email_or_username", "user", "success", "failure_reason", "ip_address", "attempted_at")
    list_filter = ("success", "failure_reason", "attempted_at")
    search_fields = ("email_or_username", "user__email", "ip_address")
    readonly_fields = ("email_or_username", "user", "ip_address", "user_agent", "success", "failure_reason", "attempted_at")


@admin.register(AccountLockout)
class AccountLockoutAdmin(admin.ModelAdmin):
    list_display = ("email_or_username", "user", "failed_attempt_count", "locked_until", "last_failed_at")
    search_fields = ("email_or_username", "user__email")
    readonly_fields = ("updated_at",)


@admin.register(SecurityPolicySetting)
class SecurityPolicySettingAdmin(admin.ModelAdmin):
    list_display = ("require_2fa_for_privileged_roles", "session_timeout_minutes", "max_failed_login_attempts", "secure_media_downloads", "updated_at")
    readonly_fields = ("created_at", "updated_at")
