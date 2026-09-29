# M32 Final Validation

Validation date: 2026-09-29. This report continues the existing working tree and
the approved pre-M32 baseline. No implementation was restarted or discarded.
The only file added during resumed validation is this report. No M33 work,
Cloudflare configuration, tunnel start/stop, or live browser check was performed.

## Implementation Scope

The existing M32 changes provide the Founder-only verification services, immutable
checks/signoff, UI, management commands, M31 lifecycle gates, portal-host guard,
secure local-online static serving, regression tests and operator runbook.
Normal development remains independent. Financial source modules and the original
development Compose file are unchanged. No real password or 2FA credential was
updated, printed or added to source.

Modified files:

- `README.md`
- `deployment/README.md`
- `docker-compose.local-online.yml`
- `docs/cloudflare-tunnel-local-access-window-mode.md`
- `first_principal_fund/settings.py`
- `fund/acceptance.py`
- `fund/admin.py`
- `fund/local_access_windows.py`
- `fund/middleware.py`
- `fund/models.py`
- `fund/search.py`
- `fund/urls.py`
- `templates/base.html`
- `templates/fund/local_access_windows_dashboard.html`

New files:

- `docs/founder-only-live-access-pilot.md`
- `docs/milestone32-validation-2026-09-29.md`
- `fund/live_access.py`
- `fund/live_access_views.py`
- `fund/management/commands/_live_access.py`
- `fund/management/commands/begin_founder_pilot_shutdown.py`
- `fund/management/commands/complete_live_access_verification.py`
- `fund/management/commands/create_founder_pilot_signoff.py`
- `fund/management/commands/create_founder_pilot_window.py`
- `fund/management/commands/create_live_access_verification.py`
- `fund/management/commands/live_access_verification_status.py`
- `fund/management/commands/record_founder_pilot_backup.py`
- `fund/management/commands/record_live_access_check.py`
- `fund/management/commands/run_live_access_preflight.py`
- `fund/migrations/0031_founder_live_access_verification.py`
- `fund/tests_milestone32.py`
- `templates/fund/live_access_detail.html`
- `templates/fund/live_access_list.html`

Generated test output `m32-accumulated-validation.log` is ignored. It is not source
or pilot evidence. No commit or staging operation was performed.
The final tracked-path scan found zero forbidden paths among 2,119 tracked files.
The real `.env.local_online` remains ignored; no real environment file was edited.
This is a current-tree check, not a forensic scan of all Git history.

## Static And CSRF Findings

Static root cause: the former local-online path inherited development `runserver`
and disabled WhiteNoise, without collected assets for DEBUG=False serving.
The local-online override now runs migrations and `collectstatic --noinput`, then
Gunicorn with two workers and the existing WhiteNoise/storage configuration.
Collected assets use the `local_online_static` volume at `/app/staticfiles`,
separate from protected media and backups. Both published web and database ports
bind to loopback. No insecure static mode or public protected-media alias is used.

CSRF configuration root cause: Compose `--env-file` supplies interpolation, not
automatic environment injection. The approved baseline override forwards trusted
origin, secure-cookie and proxy HTTPS settings. M32 preserves that repair and tests
forwarded HTTPS, secure cookies, rejection of missing tokens/untrusted origins,
invalid passwords, and password-to-TOTP authentication. It adds no exemption or
global 2FA bypass. The actual Cloudflare browser flow remains unverified.

A genuine anonymous DEBUG=False 404 regression was fixed in `templates/base.html`:
anonymous error pages no longer render authenticated navbar/sidebar expressions.
The protected raw-media 404 regression is covered in the M32 tests.

## Commands And Routes

Local-online startup, from the project directory with the tunnel stopped:

```powershell
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml up -d
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml exec web python manage.py local_online_settings_check --format json
```

Compose 2.24.4+ is required for port replacement. Gunicorn does not autoreload;
restart the web service after source/static changes. Normal development remains
the original `docker compose up -d` without the local-online override. Never expose
development mode through the tunnel. Do not remove persistent volumes.

Migration: `fund.0031_founder_live_access_verification`.

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python manage.py test fund.tests_milestone32 fund.tests_milestone31 fund.tests_ensure_founder_admin --keepdb --noinput
```

Added commands: `create_founder_pilot_window`, `create_live_access_verification`,
`run_live_access_preflight`, `record_live_access_check`,
`complete_live_access_verification`, `create_founder_pilot_signoff`,
`live_access_verification_status`, `begin_founder_pilot_shutdown`, and
`record_founder_pilot_backup`. Existing M31 approve/open/close/finalise/archive
commands enforce the stricter M32 gates for marked pilot windows.

Routes:

- `/local-access-windows/live-verification/`
- `/local-access-windows/live-verification/<window-id>/`

See [the operator runbook](founder-only-live-access-pilot.md) for the full command
sequence. After genuine preconditions are recorded, run:

```powershell
docker compose exec web python manage.py run_live_access_preflight --window FPF-LAW-WIN-20260929-5526A7FE --fail-on-error --format json
```

This is not presently an opening approval: actual Access policy review and a fresh
verified pre-window backup are still required. If the two-hour scheduled period
has expired, cancel the unused pilot and create a fresh one using the runbook.

## Verification Results

| Verification | Result |
| --- | --- |
| Local-online settings JSON | 15/15 passed; 0 critical failures, 0 high warnings |
| Actual web PID 1 | Gunicorn; two workers; no runserver |
| DEBUG / WhiteNoise | False / enabled in local-online runtime |
| Collected static files | 2,998 regular files, including compressed variants |
| HTTP static verification | 11/11 assets returned 200 with expected MIME types |
| Video range bytes 0-1023 | 206, exactly 1,024 bytes |
| Local login GET | 200, CSRF input present |
| Django check | Passed, no issues |
| Migration drift | No changes detected |
| Migrations | M32 migration applied; no pending migrations |
| Final focused PostgreSQL suite | 28/28 passed in 25.051s; 0 failures/errors/skips |
| Route permission matrix | 504/504 passed, including M32 list route |
| SQLite check/migrations | Passed against isolated `/tmp/fpf_m32_smoke.sqlite3` |
| SQLite focused suite | 28/28 passed in 25.299s; 0 failures/errors/skips |
| Preparation archive | Three allowlisted files; pending status; checksum verified |
| Pending portal-host login at local origin | 503, access remains closed |
| Raw archive URL at local origin | 404 |
| Anonymous protected archive download | 302 to authentication |
| Local health endpoint | 200 |

The 28 tests comprise 19 M32, six M31 and three Founder Admin tests. Expected
403/404/503 log messages are denial assertions, not failing tests. Static probes
used local HTTP; synthetic forwarded-HTTPS tests are not live Cloudflare proof.

The settings payload explicitly passed DEBUG, allowed host, trusted origin, both
secure cookies, proxy SSL header, disabled development 2FA bypass, disabled external
users, enabled local access mode, protected media, backup root, hostname, tunnel
name, Access application name and Cloudflare secret environment marker checks.

The route command was invoked through `call_command` with `fail_on_error=True` in
a rollback-only transaction in an unexposed, unchanged development-config
container. User rows, password hashes, active/staff/superuser flags and route-run
count were identical after rollback. Route fixtures use `force_login`; this is an
authorization test, not external 2FA verification. Detail/action authorization is
also covered by the focused M32 suite.

SQLite used the repository's `DATABASE_URL=sqlite:////tmp/fpf_m32_smoke.sqlite3`
fallback and `USE_SQLITE_FOR_TESTS=True` for isolated Django test databases. It was
run inside Docker, not with a separate Windows Python installation.

### Accumulated PostgreSQL Suite

The recovered earlier sequential attempt reached its 1,200-second diagnostic limit
and exited 124. It did not produce a passing final summary. Its exact test process
group was stopped; no stale test process remained.

The final bounded retry discovered 370 tests using the original development
configuration in an unexposed one-off container, with `--parallel 4 --keepdb
--noinput`. Each Django worker uses an isolated PostgreSQL test database. It does
not change the local-online service's settings or 2FA policy.

Final retry result: **INCOMPLETE / TIMEOUT**, exit 124 after 1,200 seconds. There
was no final unittest summary or reliable completed/pass count. The captured log
has no final FAIL/ERROR assertion summary, but that does not establish a full pass.
Last named activity included staging-activation permission checks and onboarding
application-detail denial checks, followed by progress dots. Parallel worker
output cannot establish which remaining test was last executing.

Only this retry's test process group was terminated. Its one-off container exited
and was removed automatically. The main web service has no remaining
`manage.py test` process, and only the intended web and healthy PostgreSQL services
remain running. No application/database service was stopped for test cleanup.

The accumulated suite's runtime remains a validation limitation requiring separate
diagnosis; this report does not claim all 370 tests passed. Neither incomplete
attempt substitutes for the final passing 28-test focused suite.

## Founder Pilot And Preparation Evidence

Prepared new window: `FPF-LAW-WIN-20260929-5526A7FE`.
Verification: `FPF-LIVE-20260929-038709C2`.

- Window status is scheduled, unapproved and unopened.
- Sole allowed application user is the existing real Founder Admin, Tendai.
- Verification status is pending; recorded manual checks: zero; signoff: none.
- No other users were enabled; global external users remain disabled.
- Existing Founder active/staff/superuser flags and confirmed 2FA are preserved.
- Old demo Founder remains inactive/non-staff/non-superuser.
- Historical M31 window `FPF-LAW-WIN-20260630-F4785E54` remains `preflight_failed`,
  unmarked as a Founder pilot and never opened; its 22 recorded blockers remain.
- No accepted-risk records or critical-gate waivers were created.

Preparation archive: `FPF-LAW-ARCHIVE-20260929-C8D80C9F`.

Container storage path:
`/app/media/protected/local_access_windows/FPF-LAW-WIN-20260929-5526A7FE.zip`

Protected download route: `/local-access-windows/archives/3/download/`.
There is no public media link.

SHA-256: `86c03847e23a38b8beb47fc4c8385f349084b98d40ee53f515348ae4fcfb1de1`.

Contents are exactly `README.txt`, `manifest.json` and `verification.json`.
Manifest status is pending; checks and completion are empty; no successful-pilot
claim is present. A new final archive is required after actual verification.

The archive builder uses explicit fixed-field allowlists, never filesystem
traversal or raw-file copying. Passwords, OTP values, TOTP secrets, Cloudflare
cookies/tokens/credentials, environment contents, database dumps, backups,
protected media, nested archives and unnecessary member data are excluded.
The generated archive passed checksum, contents, pending-state, founder-email,
secret-key and credential-marker assertions without printing secret values.

## Outstanding Manual Checks

The operator must still perform and record:

1. Actual Cloudflare Access appearance before Django and unapproved-email denial.
2. Founder email acceptance and Cloudflare OTP.
3. Styled HTTPS login, invalid password rejection and valid password without CSRF 403.
4. Django TOTP challenge, invalid-code rejection and successful valid-code login.
5. Founder identity, dashboard/navigation/search/operations/protected downloads.
6. Logout, begin application closure, manually stop the tunnel and freshly verify
   that the external hostname cannot reach Django.
7. Post-shutdown verified backup, incident review, final archive and signoff.

Automated tests do not certify any of these live observations. There is no Access
JWT signature validation in this milestone; actual Cloudflare policy and exclusive
protected ingress remain operator-verified prerequisites. Loopback origin binding
does not replace that review. No tunnel or Cloudflare API command was run.

## M32 Implementation Verdict

**READY FOR MANUAL FOUNDER PILOT**

The required settings, DEBUG=False static serving, CSRF/TOTP regression coverage,
M32/M31/Founder focused tests, migrations/checks and route matrix all pass. Critical
Founder-pilot gates remain non-waivable. The account/allowlist is restricted to
Tendai; Cloudflare secrets have not been stored. The full accumulated suite remains
incomplete as explicitly reported above.

This verdict is implementation readiness, not authorization to skip preflight or
operator prerequisites. The actual Founder pilot is **PENDING, NOT PASSED**.
No manual checks or final FounderPilotSignoff were recorded. Stop at M32.
