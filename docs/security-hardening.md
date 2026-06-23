# Security Hardening

Milestone 10 adds real TOTP 2FA, login lockout, policy-driven session settings, password policy enforcement, protected sensitive downloads, security status reporting, and audit logging for security events.

## TOTP 2FA

Users can manage 2FA at `/security/2fa/`.

Setup flow:

1. Open `/security/2fa/setup/`.
2. Add the displayed setup secret or provisioning URI to an authenticator app.
3. Enter the current 6-digit TOTP code at `/security/2fa/confirm/`.
4. Once confirmed, 2FA is active for login.

Privileged roles requiring 2FA when enforcement is active:

- Founder Admin
- Treasurer
- Auditor
- Secretary
- Loans Officer
- Investment Officer

Seeded demo users remain usable in development because `SECURITY_DEVELOPMENT_2FA_BYPASS=True` by default in local/Docker development. Set it to `False` for production-like verification. This bypass is development-only and is reported by `python manage.py security_status`.

Backup/recovery codes are not implemented in Milestone 10. A Founder Admin can reset another user's 2FA from `/security/reset-2fa/<user_id>/` with a reason; the reset is audited.

## Security Policy

Founder Admins can edit policy at `/security/policy/`.

Policy fields:

- Require 2FA for privileged roles
- Allow optional member 2FA
- Allow Founder Admin 2FA reset
- Session timeout minutes
- Maximum failed login attempts
- Login lockout minutes
- Password minimum length
- Password complexity requirement
- Secure media downloads
- Production security warnings

Policy changes create audit logs.

## Login Lockout

Failed login attempts are recorded with login identifier, optional user, IP address, user agent, result, reason, and timestamp. After the configured maximum failures, the identifier is locked until the configured lockout expiry.

Unlock command:

```powershell
python manage.py unlock_user --email founder.member1@firstprincipalfund.local --reason "Manual unlock after verification"
```

Docker:

```powershell
docker compose exec web python manage.py unlock_user --email founder.member1@firstprincipalfund.local --reason "Manual unlock after verification"
```

## Password Policy

Django's common password and numeric password validators remain enabled. Milestone 10 adds an editable policy validator for minimum length and complexity. When complexity is enabled, passwords must include uppercase, lowercase, numeric, and symbol characters.

Password reset requests and successful password changes are audited.

## Session Security

Session timeout is controlled by the security policy. Production cookie and browser security settings are controlled by environment variables:

- `DJANGO_SESSION_COOKIE_SECURE`
- `DJANGO_SESSION_COOKIE_HTTPONLY`
- `DJANGO_SESSION_COOKIE_SAMESITE`
- `DJANGO_CSRF_COOKIE_SECURE`
- `DJANGO_CSRF_COOKIE_HTTPONLY`
- `DJANGO_CSRF_COOKIE_SAMESITE`
- `DJANGO_SECURE_SSL_REDIRECT`
- `DJANGO_SECURE_HSTS_SECONDS`
- `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS`
- `DJANGO_SECURE_HSTS_PRELOAD`
- `DJANGO_SECURE_REFERRER_POLICY`
- `DJANGO_SECURE_CONTENT_TYPE_NOSNIFF`
- `DJANGO_X_FRAME_OPTIONS`

Development defaults keep HTTPS-only cookies disabled unless explicitly enabled.

## Protected Downloads

Sensitive files must use Django authorization views rather than raw media URLs:

- Member statements: `/statements/<id>/download/` and `/my/statements/<id>/download/`
- Governance documents: `/governance/documents/<id>/download/`
- Bank CSV imports: `/bank/imports/<id>/download/`

Members can download only their own published statements and member-visible governance documents. Bank CSV downloads are limited to Founder Admin, Treasurer, and Auditor roles. Sensitive downloads create audit logs.

Production deployments should not expose `MEDIA_ROOT` directly. Put private media behind the Django protected download routes or a reverse-proxy/private-object-storage equivalent.

## Status Command

Run:

```powershell
python manage.py security_status
```

Docker:

```powershell
docker compose exec web python manage.py security_status
```

The command reports debug state, database backend, allowed hosts, secure cookie settings, HTTPS redirect, 2FA policy, privileged users missing 2FA, media protection, development bypass status, and warnings.

## Security Pages

- `/security/`
- `/security/2fa/`
- `/security/2fa/setup/`
- `/security/2fa/confirm/`
- `/security/2fa/disable/`
- `/security/policy/`
- `/security/login-attempts/`
- `/security/status/`
- `/security/users-without-2fa/`
- `/security/reset-2fa/<user_id>/`

## Not Implemented

Milestone 10 does not implement backup codes, WebAuthn/passkeys, actual withdrawal execution, bank transfers, payout disbursement, unit redemption, loan issuance, investments, dividend distributions, Open Banking, Direct Debit, live integrations, advanced analytics, or member communication workflows.
