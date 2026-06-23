from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordResetConfirmView, PasswordResetView
from django.core.exceptions import PermissionDenied
from django.db import connections
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View

from .forms import (
    EmailAuthenticationForm,
    OTPForm,
    SecurityPolicySettingForm,
    TwoFactorDisableForm,
    TwoFactorResetForm,
)
from .models import AccountLockout, LoginAttempt, SecurityPolicySetting, UserTwoFactor
from .security import (
    audit_security_event,
    confirm_two_factor,
    development_2fa_bypass_enabled,
    get_security_policy,
    get_two_factor,
    is_identifier_locked,
    is_privileged_for_2fa,
    mark_otp_verified,
    privileged_users_without_2fa,
    provisioning_uri,
    record_failed_login,
    record_successful_login,
    reset_user_two_factor,
    session_has_verified_otp,
    start_two_factor_setup,
    user_must_setup_2fa,
    user_requires_otp_at_login,
    verify_login_otp,
    verify_totp,
)


GENERIC_LOGIN_ERROR = "Login failed. Check your credentials or try again later."


def is_founder_admin(user):
    if not user or not user.is_authenticated:
        return False
    try:
        return bool(user.is_superuser or user.profile.role.name == "Founder Admin")
    except Exception:
        return bool(user.is_superuser)


def set_policy_session_expiry(request):
    policy = get_security_policy()
    request.session.set_expiry(policy.session_timeout_minutes * 60)


class SecureLoginView(View):
    template_name = "registration/login.html"

    def get(self, request):
        return render(request, self.template_name, {"form": EmailAuthenticationForm(request)})

    def post(self, request):
        identifier = (request.POST.get("username") or "").strip().lower()
        password = request.POST.get("password") or ""
        user = None
        locked = is_identifier_locked(identifier)
        if locked:
            record_failed_login(identifier, user=locked.user, reason="locked", request=request)
            messages.error(request, GENERIC_LOGIN_ERROR)
            return render(request, self.template_name, {"form": EmailAuthenticationForm(request, data=request.POST)})
        user = authenticate(request, username=identifier, password=password)
        if user is None or not user.is_active:
            existing_user = get_user_model().objects.filter(email__iexact=identifier).first()
            record_failed_login(identifier, user=existing_user, reason="invalid_credentials", request=request)
            messages.error(request, GENERIC_LOGIN_ERROR)
            return render(request, self.template_name, {"form": EmailAuthenticationForm(request, data=request.POST)})
        if user_requires_otp_at_login(user):
            request.session["pending_2fa_user_id"] = user.pk
            request.session["pending_2fa_identifier"] = identifier
            request.session.set_expiry(300)
            audit_security_event("password accepted pending 2FA", get_two_factor(user), actor=user, request=request)
            return redirect("security_2fa_login")
        login(request, user)
        mark_otp_verified(request, user) if development_2fa_bypass_enabled() else None
        set_policy_session_expiry(request)
        record_successful_login(identifier, user, request=request)
        if user_must_setup_2fa(user):
            return redirect("security_2fa_setup")
        return redirect(settings.LOGIN_REDIRECT_URL)


def two_factor_verification(request):
    return redirect("security_2fa")


def two_factor_login(request):
    user_id = request.session.get("pending_2fa_user_id")
    if not user_id:
        return redirect("login")
    user = get_object_or_404(get_user_model(), pk=user_id, is_active=True)
    form = OTPForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if verify_login_otp(request, user, form.cleaned_data["code"]):
            login(request, user)
            set_policy_session_expiry(request)
            record_successful_login(request.session.get("pending_2fa_identifier", user.email), user, request=request)
            request.session.pop("pending_2fa_user_id", None)
            request.session.pop("pending_2fa_identifier", None)
            return redirect(settings.LOGIN_REDIRECT_URL)
        record_failed_login(user.email, user=user, reason="invalid_otp", request=request)
        messages.error(request, "Invalid authentication code.")
    return render(request, "accounts/two_factor_login.html", {"page_title": "Two-Factor Login", "form": form, "user_for_otp": user})


@login_required
def security_dashboard(request):
    two_factor = get_two_factor(request.user)
    policy = get_security_policy()
    attempts = LoginAttempt.objects.filter(user=request.user)[:10]
    context = {
        "page_title": "Security",
        "two_factor": two_factor,
        "policy": policy,
        "attempts": attempts,
        "is_founder_admin": is_founder_admin(request.user),
        "must_setup_2fa": user_must_setup_2fa(request.user),
        "development_bypass": development_2fa_bypass_enabled(),
    }
    return render(request, "accounts/security_dashboard.html", context)


@login_required
def security_2fa(request):
    two_factor = get_two_factor(request.user)
    return render(
        request,
        "accounts/two_factor.html",
        {
            "page_title": "Two-Factor Authentication",
            "two_factor": two_factor,
            "must_setup_2fa": user_must_setup_2fa(request.user),
            "development_bypass": development_2fa_bypass_enabled(),
        },
    )


@login_required
def security_2fa_setup(request):
    two_factor = get_two_factor(request.user)
    if two_factor.is_enabled:
        return redirect("security_2fa")
    if not two_factor.secret:
        two_factor = start_two_factor_setup(request.user, actor=request.user, request=request)
    form = OTPForm()
    return render(
        request,
        "accounts/two_factor_setup.html",
        {
            "page_title": "Set Up Two-Factor Authentication",
            "two_factor": two_factor,
            "secret": two_factor.secret,
            "provisioning_uri": provisioning_uri(request.user, two_factor.secret),
            "form": form,
        },
    )


@login_required
def security_2fa_confirm(request):
    two_factor = get_two_factor(request.user)
    if not two_factor.secret:
        two_factor = start_two_factor_setup(request.user, actor=request.user, request=request)
    form = OTPForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            confirm_two_factor(request.user, form.cleaned_data["code"], actor=request.user, request=request)
            mark_otp_verified(request, request.user)
            messages.success(request, "Two-factor authentication is enabled.")
            return redirect("security_2fa")
        except ValueError as exc:
            messages.error(request, str(exc))
    return render(
        request,
        "accounts/two_factor_setup.html",
        {
            "page_title": "Confirm Two-Factor Authentication",
            "two_factor": two_factor,
            "secret": two_factor.secret,
            "provisioning_uri": provisioning_uri(request.user, two_factor.secret),
            "form": form,
        },
    )


@login_required
def security_2fa_disable(request):
    two_factor = get_two_factor(request.user)
    if not two_factor.is_enabled:
        return redirect("security_2fa")
    form = TwoFactorDisableForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not verify_totp(two_factor.secret, form.cleaned_data["code"]):
            messages.error(request, "Invalid authentication code.")
        else:
            from .security import disable_two_factor

            disable_two_factor(request.user, request.user, reason="User disabled 2FA.", request=request)
            request.session.pop("otp_verified_user_id", None)
            messages.success(request, "Two-factor authentication is disabled.")
            return redirect("security_2fa")
    return render(request, "accounts/two_factor_disable.html", {"page_title": "Disable 2FA", "form": form, "two_factor": two_factor})


@login_required
def security_policy(request):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can edit security policy settings.")
    policy = get_security_policy()
    form = SecurityPolicySettingForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        before = {field: getattr(policy, field) for field in form.cleaned_data}
        policy = form.save(commit=False)
        policy.updated_by = request.user
        policy.save()
        audit_security_event("security policy changed", policy, actor=request.user, request=request, before_state=before)
        messages.success(request, "Security policy updated.")
        return redirect("security_policy")
    return render(request, "accounts/security_policy.html", {"page_title": "Security Policy", "form": form, "policy": policy})


@login_required
def login_attempts(request):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can view login attempts.")
    return render(
        request,
        "accounts/login_attempts.html",
        {
            "page_title": "Login Attempts",
            "attempts": LoginAttempt.objects.select_related("user")[:200],
            "lockouts": AccountLockout.objects.select_related("user"),
        },
    )


def security_status_context():
    policy = get_security_policy()
    connection = connections["default"]
    backend_label = {
        "postgresql": "PostgreSQL",
        "sqlite": "SQLite",
    }.get(connection.vendor, connection.settings_dict["ENGINE"].rsplit(".", 1)[-1])
    warnings = []
    if settings.DEBUG:
        warnings.append("DEBUG is enabled.")
    if settings.SECRET_KEY == "dev-only-change-me":
        warnings.append("SECRET_KEY is using the development default.")
    if "*" in settings.ALLOWED_HOSTS and not settings.DEBUG:
        warnings.append("ALLOWED_HOSTS contains wildcard in non-debug mode.")
    if not settings.SESSION_COOKIE_SECURE and not settings.DEBUG:
        warnings.append("SESSION_COOKIE_SECURE is disabled in non-debug mode.")
    if not settings.CSRF_COOKIE_SECURE and not settings.DEBUG:
        warnings.append("CSRF_COOKIE_SECURE is disabled in non-debug mode.")
    if development_2fa_bypass_enabled():
        warnings.append("Development 2FA bypass is enabled.")
    if policy.secure_media_downloads and getattr(settings, "MEDIA_URL", "").startswith("/media/") and not settings.DEBUG:
        warnings.append("Ensure the web server does not expose MEDIA_ROOT directly in production.")
    return {
        "policy": policy,
        "debug": settings.DEBUG,
        "database_backend": backend_label,
        "allowed_hosts": settings.ALLOWED_HOSTS,
        "session_cookie_secure": settings.SESSION_COOKIE_SECURE,
        "csrf_cookie_secure": settings.CSRF_COOKIE_SECURE,
        "secure_ssl_redirect": settings.SECURE_SSL_REDIRECT,
        "development_bypass": development_2fa_bypass_enabled(),
        "missing_2fa_count": privileged_users_without_2fa().count(),
        "secure_media_downloads": policy.secure_media_downloads,
        "warnings": warnings,
    }


@login_required
def security_status(request):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can view security status.")
    return render(request, "accounts/security_status.html", {"page_title": "Security Status", **security_status_context()})


@login_required
def users_without_2fa(request):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can view 2FA gaps.")
    return render(
        request,
        "accounts/users_without_2fa.html",
        {"page_title": "Privileged Users Without 2FA", "users": privileged_users_without_2fa()},
    )


@login_required
def reset_2fa(request, user_id):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can reset 2FA.")
    target = get_object_or_404(get_user_model(), pk=user_id)
    form = TwoFactorResetForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            reset_user_two_factor(target, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Two-factor authentication reset.")
            return redirect("users_without_2fa")
        except (PermissionError, ValueError) as exc:
            messages.error(request, str(exc))
    return render(request, "accounts/reset_2fa.html", {"page_title": "Reset 2FA", "form": form, "target_user": target})


class SecureLogoutView(View):
    def post(self, request):
        if request.user.is_authenticated:
            audit_security_event("logout", request.user, actor=request.user, request=request)
        logout(request)
        return redirect(settings.LOGOUT_REDIRECT_URL)

    def get(self, request):
        return self.post(request)


class SecurePasswordResetView(PasswordResetView):
    template_name = "registration/password_reset_form.html"
    success_url = reverse_lazy("password_reset_done")

    def form_valid(self, form):
        audit_security_event("password reset requested", get_security_policy(), reason="Password reset form submitted.", request=self.request)
        return super().form_valid(form)


class SecurePasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "registration/password_reset_confirm.html"
    success_url = reverse_lazy("password_reset_complete")

    def form_valid(self, form):
        user = form.user
        audit_security_event("password changed", user, actor=user, request=self.request)
        return super().form_valid(form)
