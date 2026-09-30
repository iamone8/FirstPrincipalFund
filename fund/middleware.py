from django.conf import settings
from django.db import DatabaseError
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone


class FounderPilotAccessMiddleware:
    """Gate the tunnel hostname, not normal local development/operator access."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.LOCAL_ACCESS_WINDOW_MODE or request.get_host().split(":")[0] != settings.LOCAL_ACCESS_WINDOW_HOSTNAME:
            return self.get_response(request)
        if request.path == "/health/":
            return self.get_response(request)
        from .live_access import FOUNDER_EMAIL, founder_allowlist_ok
        from .models import LocalAccessWindow
        try:
            windows = list(LocalAccessWindow.objects.filter(status="open"))
            window = windows[0] if len(windows) == 1 else None
            ready = bool(window and window.founder_pilot and window.approved_by_id
                         and window.tunnel_running_confirmed and window.actual_opened_at
                         and window.planned_start_at <= timezone.now() < window.planned_end_at
                         and founder_allowlist_ok(window))
        except DatabaseError:
            ready = False
        if not ready or settings.DEBUG or settings.SECURITY_DEVELOPMENT_2FA_BYPASS or settings.EXTERNAL_USERS_ALLOWED:
            return HttpResponse("Portal access window is closed.", status=503)
        if not request.is_secure():
            return HttpResponse("HTTPS is required.", status=400)
        allowed_id = window.allowed_users.get().user_id
        user = request.user
        pending_id = request.session.get("pending_2fa_user_id")
        if (user.is_authenticated and user.pk != allowed_id) or (pending_id and pending_id != allowed_id):
            return HttpResponse("Access denied.", status=403)
        # Access returns visitors to the portal root before Django knows their identity.
        # Redirect only this entry point; do not expose the root's dashboard target.
        if not user.is_authenticated and request.path == reverse("home") and request.method in {"GET", "HEAD"}:
            response = redirect("security_2fa_login" if pending_id else "login")
            response["Cache-Control"] = "no-store, private"
            return response
        if request.method == "POST" and request.path in {"/accounts/login/", "/admin/login/"}:
            if request.POST.get("username", "").strip().lower() != FOUNDER_EMAIL:
                return HttpResponse("Access denied.", status=403)
        if not user.is_authenticated and request.path not in {
            "/accounts/login/", "/accounts/logout/", "/security/2fa/login/",
        }:
            return HttpResponse("Access denied.", status=403)
        response = self.get_response(request)
        response["Cache-Control"] = "no-store, private"
        return response


class ProductionSecurityHeadersMiddleware:
    """Add deployment-oriented headers without requiring third-party middleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if getattr(settings, "PERMISSIONS_POLICY", ""):
            response.setdefault("Permissions-Policy", settings.PERMISSIONS_POLICY)
        if getattr(settings, "CONTENT_SECURITY_POLICY", ""):
            response.setdefault("Content-Security-Policy", settings.CONTENT_SECURITY_POLICY)
        if getattr(settings, "SECURE_CROSS_ORIGIN_OPENER_POLICY", ""):
            response.setdefault("Cross-Origin-Opener-Policy", settings.SECURE_CROSS_ORIGIN_OPENER_POLICY)
        response.setdefault("Referrer-Policy", getattr(settings, "SECURE_REFERRER_POLICY", "same-origin"))
        response.setdefault("X-Content-Type-Options", "nosniff")
        return response
