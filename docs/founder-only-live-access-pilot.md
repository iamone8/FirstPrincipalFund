# Founder-Only Live Access Pilot (M32)

This is a manual operator pilot for `ryanzviuya@gmail.com` only. It is not a public
launch or an approval for the other two future users. No command contacts
Cloudflare, starts/stops a tunnel, sends a payment, or modifies financial records.
Automated/synthetic test results never mark manual observations as passed.

## Local-Online Serving

From the project root, with the tunnel stopped:

```powershell
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml up -d
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml exec web python manage.py local_online_settings_check --format json
```

The override runs migrations, `collectstatic --noinput`, then Gunicorn with
WhiteNoise enabled. Collected static files live in the `local_online_static`
Docker volume at `/app/staticfiles`, not the protected media volume. The storage
backend and the existing NobleUI/logo/favicon/video assets are reused.
`STATIC_ROOT` must remain `/app/staticfiles` for this volume mapping.
No `runserver --insecure`, DEBUG enabling, public media alias, or CSRF exemption
is used. Restart after changing code/static assets; Gunicorn does not autoreload.

The local-online web and database host ports bind to `127.0.0.1` only. This avoids
LAN clients bypassing Access or spoofing the trusted HTTPS header at the origin.
Cloudflared must be operated manually on the host with the existing local service
URL `http://localhost:8000`. Compose's `!override` port replacement requires Compose
2.24.4 or newer (the verified local version supports it). Do not expose these ports
or add router forwarding. This task does not configure Cloudflare or a VPS.

The original static failure was disabled WhiteNoise plus no collected files under
DEBUG=False. The original CSRF configuration defect was missing forwarded trusted
origins/secure-cookie/proxy settings; the approved baseline fixed those. M32 retains
that configuration and tests trusted HTTPS requests, missing CSRF tokens, untrusted
origins, secure cookies, password rejection and TOTP. Any remaining real Cloudflare
CSRF symptom must be observed manually; synthetic checks do not prove the external
proxy's actual behavior. Do not trust a proxy that preserves a client-supplied
`X-Forwarded-Proto` without setting its own authoritative value.

References: [WhiteNoise Django integration](https://whitenoise.readthedocs.io/en/stable/django.html),
[Django proxy HTTPS settings](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header),
[Compose replacement semantics](https://docs.docker.com/reference/compose-file/merge/#replace-value).

Normal development remains `docker compose up -d`, without the local-online file.
To switch back, ensure the tunnel is stopped, run `docker compose down` (never
`down -v`) and then `docker compose up -d`. Never expose development mode online.
Secure cookies mean plain HTTP localhost is not the live browser-login test.

## Records And Permissions

- `LocalAccessWindow.founder_pilot` identifies new M32 windows; historical M31
  failed windows and their checklist/preflight evidence are not reused or repaired.
- `LiveAccessVerificationRun` stores a pending/completed run for each new pilot.
- `LiveAccessVerificationCheck` stores fixed operator attestations and timestamps.
  Evidence is append-only. Failed live checks require a new pilot, not an overwrite.
- `FounderPilotSignoff` is immutable and requires passed verification, documented
  closure, a current checksum-verified archive and a finalised window.
- Founder Admin manages the workflow. Treasurer/Secretary/Auditor may read it;
  Auditor cannot mutate it. Members/applicants have no access.
- The portal hostname admits only the single allowed Founder during an approved,
  manually opened pilot within its planned period. Closed/closing/expired windows
  deny application access. Other authenticated users and pending 2FA sessions are
  denied. The health endpoint and public static assets are not private evidence.
- The exact application allowlist is a second gate, not a replacement for Cloudflare
  Access. This milestone does not independently validate Access JWT signatures.

Routes: `/local-access-windows/live-verification/` and
`/local-access-windows/live-verification/<window-id>/`. Entry is available from the
Local Access Windows centre, with search, admin read-only records and route-matrix
coverage. Forms and commands use the same service-layer gates.

## Prepare Without Opening

Use the existing active hosting profile. Do not rerun demo seeds against the real
operator database. Commands default to the real Founder actor; other authorized
operators can explicitly supply `--actor-email`.

```powershell
docker compose exec web python manage.py create_founder_pilot_window
docker compose exec web python manage.py live_access_verification_status --format json
```

Creation is idempotent while an unfinished pilot exists. It creates exactly one
allowed application user, but does NOT approve/open the window or certify Access.
The initial planned duration is two hours. Cancel an unused/expired pilot through
the existing M31 cancel workflow and create a fresh one; do not edit old evidence.
Use returned references below, never a historical M31 reference.

The operator must review Cloudflare configuration outside the app: exact Founder
email only, OTP enabled, no wildcard/bypass policies or alternate public ingress.
Record actual policy evidence via the existing Access evidence form, with approved
user count exactly one. Do not claim that this configuration review proves browser
OTP. Evidence can be prepared through local development with the tunnel stopped;
then recreate local-online mode before checks/opening.

```powershell
docker compose exec web python manage.py create_live_access_verification --window <WINDOW> --access-evidence <ACCESS-EVIDENCE>
```

Only after the operator has actually reviewed policy and the emergency shutdown
plan, record `access_policy` and `emergency_plan` with the command pattern below.
All observations require `--confirmed-by-operator`; no evidence text/credentials
are accepted. Do not batch-mark checks without performing them.

```powershell
docker compose exec web python manage.py record_live_access_check --run <RUN> --check <CHECK-CODE> --result passed --confirmed-by-operator
```

Take a new protected database/full backup through the existing Operations workflow.
Verify it using the existing command and explicitly link its reference:

```powershell
docker compose exec web python manage.py backup_database --actor-email ryanzviuya@gmail.com
docker compose exec web python manage.py verify_backup --actor-email ryanzviuya@gmail.com --reference <BACKUP>
docker compose exec web python manage.py record_founder_pilot_backup --window <WINDOW> --phase pre_window --backup <BACKUP>
docker compose exec web python manage.py run_live_access_preflight --window <WINDOW> --fail-on-error --format json
```

Preflight requires all secure local-online settings, exact hostname, database,
applied migrations, collected static assets/WhiteNoise, separate available
protected media, confirmed Founder 2FA, one permitted Founder, matching Access
evidence and operator policy review, emergency checklist, current verified backup
with matching protected-file checksum, valid planned period, and no other open or
closing window. Backup must be newer than pilot creation and no more than 24 hours
old at opening. Passing preflight expires after 30 minutes; opening rechecks current
conditions. There is no accepted-risk bypass for the Founder pilot.

## Approve And Open Manually

After all prerequisites pass:

```powershell
docker compose exec web python manage.py approve_local_access_window --window <WINDOW> --actor-email ryanzviuya@gmail.com
```

The operator then starts the existing tunnel manually. Access must already protect
the hostname. Before app opening, a successfully Access-authenticated visitor sees
the app's closed-window response; this is intentional. Confirm actual tunnel state:

```powershell
docker compose exec web python manage.py open_local_access_window --window <WINDOW> --actor-email ryanzviuya@gmail.com --confirm-tunnel-running
```

This records manual confirmation only. `EXTERNAL_USERS_ALLOWED` remains False;
the sole permitted user is the internal Founder, not additional external members.

## Operator Browser Checklist

Use a clean browser session and `https://portal.firstprincipalfund.co.uk`.
Record each result only after observing it. Use `--result failed` for failures;
critical failures move an open pilot to closing and deny further portal access.
Stop the tunnel manually on any security failure. Do not test destructive financial
operations. Screenshots/browser logs must not be uploaded to these records.

| Check code | Manual observation |
| --- | --- |
| `access_frontdoor` | Cloudflare Access appears before Django. |
| `unapproved_denied` | An unapproved identity is denied. |
| `founder_otp` | Founder identity completes Cloudflare One-Time PIN before Django. |
| `styled_login` | Complete login CSS, JS, logo, favicon, background/video. |
| `https` | Browser uses the exact HTTPS portal hostname. |
| `invalid_password` | Invalid password safely rejected. |
| `csrf_login` | Correct password POST has no CSRF 403 and advances to TOTP. |
| `totp_challenge` | TOTP challenge appears. |
| `invalid_totp` | Invalid TOTP rejected. |
| `valid_totp` | Valid TOTP accepted, dashboard reached. |
| `founder_identity` | Correct Founder Admin identity/role. |
| `dashboard_navigation` | Dashboard, sidebar and authenticated assets work. |
| `search` | Permission-aware search works. |
| `operations` | Local Access Windows and protected operations pages load. |
| `protected_download` | Authorized download works; anonymous access is denied. |
| `no_proxy_errors` | No unexpected proxy 403/500 or broken assets. |
| `logout` | Django logout/session behavior is correct. |

## Shutdown, Archive And Signoff

Begin closing application access, then manually stop the tunnel immediately:

```powershell
docker compose exec web python manage.py begin_founder_pilot_shutdown --window <WINDOW>
```

No command stops cloudflared. The operator must perform the physical stop and make
a fresh external request that demonstrates the hostname cannot reach local Django.
A cached page or merely the app's closed-window response is not proof of tunnel
shutdown. Record `tunnel_stopped`, then `external_unreachable`; these cannot be
waived. Failed shutdown observations remain immutable; a later successful shutdown
observation can be appended to allow safe closure, but that pilot cannot be signed
off as passed. If the tunnel cannot be stopped, take manual emergency action and
leave verification failed/pending rather than inventing success.

After the recorded stop, take and verify a post-window backup via Operations and
link it with `record_founder_pilot_backup --window <WINDOW> --phase post_window
--backup <BACKUP>`. Review/resolve all incidents and record `incidents_reviewed`.
Use CLI locally after shutdown, since the external portal is now unavailable.

```powershell
docker compose exec web python manage.py close_local_access_window --window <WINDOW> --actor-email ryanzviuya@gmail.com --confirm-tunnel-stopped --incidents-reviewed
docker compose exec web python manage.py complete_live_access_verification --run <RUN>
docker compose exec web python manage.py generate_local_access_window_archive --window <WINDOW> --actor-email ryanzviuya@gmail.com
docker compose exec web python manage.py finalise_local_access_window --window <WINDOW> --actor-email ryanzviuya@gmail.com
docker compose exec web python manage.py create_founder_pilot_signoff --run <RUN> --confirmed-by-operator
```

All required checks must be operator-recorded and passed for successful completion.
A failed pilot may be safely closed/completed/archived/finalised, but cannot receive
a passing signoff. New attempts use new windows. No historical check is changed.

The M31 protected download route serves the archive from
`/app/media/protected/local_access_windows/`. For M32 it contains exactly
`README.txt`, `manifest.json`, `verification.json`: fixed attestations, timestamps,
status, completion snapshot and minimal preflight/backup status. It never traverses
directories or copies raw files. Free-text notes, account emails, credentials,
passwords, OTPs, TOTP secrets, cookies, API tokens, tunnel credentials, env contents,
database dumps, backups, raw protected media and nested archives are excluded.
Signoff references the final archive checksum and stays a separate immutable record.

## Regression Commands

```powershell
docker compose exec web python manage.py test fund.tests_milestone32 --keepdb
docker compose exec web python manage.py test fund.tests_milestone31 fund.tests_ensure_founder_admin --keepdb
```

Run route authorization fixtures in the unchanged development environment, inside
a rollback-only transaction, as in the pre-M32 baseline. They use `force_login`,
not real TOTP. Expected total after the new list route is 504 role/route checks.
Never treat synthetic authorization or HTTPS tests as a real Cloudflare pilot pass.
No M33 functionality, additional users, automatic Cloudflare control or automatic
financial activity is included.
