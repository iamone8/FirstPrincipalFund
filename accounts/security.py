import base64
import hmac
import hashlib
import secrets
import struct
import time
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from .models import AccountLockout, LoginAttempt, SecurityPolicySetting, UserTwoFactor


PRIVILEGED_2FA_ROLES = {
    "Founder Admin",
    "Treasurer",
    "Auditor",
    "Secretary",
    "Loans Officer",
    "Investment Officer",
}


def get_security_policy():
    policy = SecurityPolicySetting.objects.first()
    if policy is None:
        policy = SecurityPolicySetting.objects.create()
    return policy


def audit_security_event(action, instance=None, actor=None, reason=None, request=None, before_state=None, after_state=None):
    from fund.models import AuditLog

    target = instance or get_security_policy()
    ip_address = request.META.get("REMOTE_ADDR") if request is not None else None
    user_agent = request.META.get("HTTP_USER_AGENT", "") if request is not None else ""
    data = after_state or {"object": str(target)}
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        model_name=target.__class__.__name__,
        object_id=str(target.pk),
        before_state=before_state,
        after_state=data,
        ip_address=ip_address,
        user_agent=user_agent,
        reason=reason,
    )


def user_role_name(user):
    if not user or not getattr(user, "is_authenticated", False):
        return None
    try:
        return user.profile.role.name
    except Exception:
        return None


def is_privileged_for_2fa(user):
    return bool(user and getattr(user, "is_authenticated", False) and (user.is_superuser or user_role_name(user) in PRIVILEGED_2FA_ROLES))


def development_2fa_bypass_enabled():
    return bool(getattr(settings, "SECURITY_DEVELOPMENT_2FA_BYPASS", False))


def get_two_factor(user):
    two_factor, _ = UserTwoFactor.objects.get_or_create(user=user)
    return two_factor


def user_has_enabled_2fa(user):
    try:
        return bool(user.two_factor.is_enabled)
    except UserTwoFactor.DoesNotExist:
        return False


def user_must_setup_2fa(user):
    if development_2fa_bypass_enabled():
        return False
    policy = get_security_policy()
    return bool(policy.require_2fa_for_privileged_roles and is_privileged_for_2fa(user) and not user_has_enabled_2fa(user))


def user_requires_otp_at_login(user):
    if development_2fa_bypass_enabled():
        return False
    return user_has_enabled_2fa(user)


def generate_totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _secret_bytes(secret):
    padding = "=" * ((8 - len(secret) % 8) % 8)
    return base64.b32decode((secret + padding).upper())


def totp_code(secret, for_time=None, interval=30, digits=6):
    for_time = int(for_time or time.time())
    counter = int(for_time // interval)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(_secret_bytes(secret), msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10**digits)).zfill(digits)


def verify_totp(secret, code, window=1):
    code = (code or "").strip().replace(" ", "")
    if not code.isdigit():
        return False
    now = int(time.time())
    for step in range(-window, window + 1):
        expected = totp_code(secret, for_time=now + (step * 30))
        if secrets.compare_digest(expected, code):
            return True
    return False


def provisioning_uri(user, secret):
    issuer = getattr(settings, "SECURITY_TOTP_ISSUER", "First Principal Fund")
    label = f"{issuer}:{user.email}"
    return f"otpauth://totp/{quote(label)}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"


def start_two_factor_setup(user, actor=None, request=None):
    two_factor = get_two_factor(user)
    two_factor.secret = generate_totp_secret()
    two_factor.is_enabled = False
    two_factor.setup_started_at = timezone.now()
    two_factor.confirmed_at = None
    two_factor.save(update_fields=["secret", "is_enabled", "setup_started_at", "confirmed_at", "updated_at"])
    audit_security_event("2FA setup started", two_factor, actor=actor or user, request=request)
    return two_factor


def confirm_two_factor(user, code, actor=None, request=None):
    two_factor = get_two_factor(user)
    if not two_factor.secret:
        raise ValueError("Start 2FA setup before confirmation.")
    if not verify_totp(two_factor.secret, code):
        raise ValueError("Invalid authentication code.")
    two_factor.is_enabled = True
    two_factor.confirmed_at = timezone.now()
    two_factor.last_used_at = timezone.now()
    two_factor.save(update_fields=["is_enabled", "confirmed_at", "last_used_at", "updated_at"])
    audit_security_event("2FA enabled", two_factor, actor=actor or user, request=request)
    return two_factor


def mark_otp_verified(request, user):
    request.session["otp_verified_user_id"] = user.pk
    request.session["otp_verified_at"] = timezone.now().isoformat()


def session_has_verified_otp(request, user):
    return request.session.get("otp_verified_user_id") == user.pk


def verify_login_otp(request, user, code):
    two_factor = get_two_factor(user)
    if not two_factor.is_enabled or not verify_totp(two_factor.secret, code):
        audit_security_event("2FA login failed", two_factor, actor=user, request=request)
        return False
    two_factor.last_used_at = timezone.now()
    two_factor.save(update_fields=["last_used_at", "updated_at"])
    mark_otp_verified(request, user)
    audit_security_event("2FA login verified", two_factor, actor=user, request=request)
    return True


def disable_two_factor(user, actor, reason="", request=None):
    two_factor = get_two_factor(user)
    before = {"is_enabled": two_factor.is_enabled, "confirmed_at": two_factor.confirmed_at.isoformat() if two_factor.confirmed_at else None}
    two_factor.secret = ""
    two_factor.is_enabled = False
    two_factor.confirmed_at = None
    two_factor.save(update_fields=["secret", "is_enabled", "confirmed_at", "updated_at"])
    audit_security_event("2FA disabled", two_factor, actor=actor, reason=reason, request=request, before_state=before)
    return two_factor


def reset_user_two_factor(user, actor, reason, request=None):
    if not reason.strip():
        raise ValueError("A reset reason is required.")
    policy = get_security_policy()
    if not policy.allow_2fa_reset_by_founder_admin:
        raise PermissionError("2FA reset by Founder Admin is disabled by policy.")
    two_factor = disable_two_factor(user, actor, reason=reason, request=request)
    two_factor.reset_by = actor
    two_factor.reset_at = timezone.now()
    two_factor.reset_reason = reason
    two_factor.save(update_fields=["reset_by", "reset_at", "reset_reason", "updated_at"])
    audit_security_event("2FA reset by admin", two_factor, actor=actor, reason=reason, request=request)
    return two_factor


def normalize_login_identifier(value):
    return (value or "").strip().lower()


def find_user_for_identifier(identifier):
    User = get_user_model()
    return User.objects.filter(email__iexact=identifier).first()


def get_lockout(identifier, user=None):
    identifier = normalize_login_identifier(identifier)
    lockout, _ = AccountLockout.objects.get_or_create(email_or_username=identifier, defaults={"user": user})
    if user and lockout.user_id != user.id:
        lockout.user = user
        lockout.save(update_fields=["user", "updated_at"])
    return lockout


def is_identifier_locked(identifier):
    identifier = normalize_login_identifier(identifier)
    lockout = AccountLockout.objects.filter(email_or_username=identifier).first()
    return lockout if lockout and lockout.is_locked else None


def record_login_attempt(identifier, user=None, success=False, failure_reason="", request=None):
    identifier = normalize_login_identifier(identifier)
    attempt = LoginAttempt.objects.create(
        email_or_username=identifier,
        user=user,
        ip_address=request.META.get("REMOTE_ADDR") if request is not None else None,
        user_agent=request.META.get("HTTP_USER_AGENT", "") if request is not None else "",
        success=success,
        failure_reason=failure_reason,
    )
    audit_security_event("successful login" if success else "failed login", attempt, actor=user, reason=failure_reason, request=request)
    return attempt


def record_failed_login(identifier, user=None, reason="invalid_credentials", request=None):
    identifier = normalize_login_identifier(identifier)
    policy = get_security_policy()
    lockout = get_lockout(identifier, user=user)
    now = timezone.now()
    lockout.failed_attempt_count += 1
    lockout.last_failed_at = now
    if lockout.failed_attempt_count >= policy.max_failed_login_attempts:
        lockout.locked_until = now + timedelta(minutes=policy.login_lockout_minutes)
    lockout.save(update_fields=["user", "failed_attempt_count", "last_failed_at", "locked_until", "updated_at"])
    record_login_attempt(identifier, user=user, success=False, failure_reason=reason, request=request)
    if lockout.is_locked:
        audit_security_event("account lockout", lockout, actor=user, reason=reason, request=request)
    return lockout


def record_successful_login(identifier, user, request=None):
    identifier = normalize_login_identifier(identifier)
    lockout = get_lockout(identifier, user=user)
    lockout.failed_attempt_count = 0
    lockout.locked_until = None
    lockout.last_failed_at = None
    lockout.save(update_fields=["user", "failed_attempt_count", "locked_until", "last_failed_at", "updated_at"])
    record_login_attempt(identifier, user=user, success=True, request=request)
    audit_security_event("successful login", user, actor=user, request=request)


def unlock_identifier(identifier, actor=None, reason=""):
    identifier = normalize_login_identifier(identifier)
    lockout = get_lockout(identifier, user=find_user_for_identifier(identifier))
    before = {
        "failed_attempt_count": lockout.failed_attempt_count,
        "locked_until": lockout.locked_until.isoformat() if lockout.locked_until else None,
    }
    lockout.failed_attempt_count = 0
    lockout.locked_until = None
    lockout.last_failed_at = None
    lockout.save(update_fields=["failed_attempt_count", "locked_until", "last_failed_at", "updated_at"])
    audit_security_event("account unlocked", lockout, actor=actor, reason=reason, before_state=before)
    return lockout


def privileged_users_without_2fa():
    User = get_user_model()
    return User.objects.filter(
        Q(profile__role__name__in=PRIVILEGED_2FA_ROLES) | Q(is_superuser=True),
        is_active=True,
    ).exclude(two_factor__is_enabled=True)
