from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, OperationalError, ProgrammingError
from django.shortcuts import redirect
from django.urls import reverse

from .security import (
    audit_security_event,
    development_2fa_bypass_enabled,
    get_security_policy,
    session_has_verified_otp,
    user_has_enabled_2fa,
    user_must_setup_2fa,
)


class SecuritySessionMiddleware:
    """Apply policy-driven session timeout and 2FA access gates."""

    EXEMPT_PREFIXES = (
        "/accounts/login/",
        "/accounts/logout/",
        "/accounts/password-reset/",
        "/accounts/reset/",
        "/security/2fa/",
        "/join/",
        "/static/",
        "/admin/logout/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            self._apply_session_timeout(request)
            response = self._enforce_two_factor(request)
            if response is not None:
                return response
        return self.get_response(request)

    def _apply_session_timeout(self, request):
        try:
            policy = get_security_policy()
        except (DatabaseError, OperationalError, ProgrammingError):
            return
        request.session.set_expiry(policy.session_timeout_minutes * 60)

    def _is_exempt_path(self, request):
        path = request.path
        if path in {reverse("security_2fa"), reverse("security_2fa_setup"), reverse("security_2fa_confirm"), reverse("security_2fa_disable")}:
            return True
        return any(path.startswith(prefix) for prefix in self.EXEMPT_PREFIXES)

    def _enforce_two_factor(self, request):
        if development_2fa_bypass_enabled() or self._is_exempt_path(request):
            return None
        user = request.user
        try:
            if user_must_setup_2fa(user):
                audit_security_event("denied access attempt to sensitive area", user, actor=user, reason="2FA setup required", request=request)
                return redirect("security_2fa_setup")
            if user_has_enabled_2fa(user) and not session_has_verified_otp(request, user):
                audit_security_event("denied access attempt to sensitive area", user, actor=user, reason="2FA login verification required", request=request)
                return redirect(settings.LOGIN_URL)
        except (DatabaseError, OperationalError, ProgrammingError):
            return None
        except PermissionDenied:
            raise
        return None
