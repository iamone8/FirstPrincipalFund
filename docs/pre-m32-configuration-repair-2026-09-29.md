# PRE-M32 BASELINE VERDICT

**GO WITH KNOWN M32 INTEGRATION ISSUES**

Verified on 2026-09-29. Milestone 32 has not started. This is approval to proceed
past the repaired configuration baseline, not approval to open a tunnel, admit
external users, or run a live pilot.

This follow-up supersedes only the configuration NO-GO in
[the earlier baseline report](pre-m32-baseline-2026-09-29.md). That report remains
historical evidence; its failed settings gate must not be read as the current
result. Its incomplete full-suite run is not passing evidence for this repair.

## Root Cause And Repair

`--env-file .env.local_online` supplies Compose interpolation inputs, not automatic
container environment injection. The base Compose service omitted the CSRF,
secure-cookie, proxy HTTPS, and local-access-mode values supported by Django.

Added `docker-compose.local-online.yml`, an explicit opt-in environment override.
It forwards the local-online settings and storage paths, normalizes existing
canonical/DJANGO aliases, and requires a privately supplied Django secret. The
override contains environment references and public/example defaults, not real
credentials. Merged Compose configuration was parsed and compared without printing
secret values: the database service, inherited environment variables, command,
ports, dependencies, build configuration, and volumes were preserved.

The base `docker-compose.yml`, Django settings/parser, settings checker, financial
code, static serving, and `.env.local_online.example` were not changed. The real
`.env.local_online` was not edited. No migrations or M32 functionality were added.

Files added/updated for this repair:

- `docker-compose.local-online.yml`
- `README.md`
- `deployment/README.md`
- `docs/cloudflare-tunnel-local-access-window-mode.md`
- `docs/pre-m32-configuration-repair-2026-09-29.md`

The earlier `docs/pre-m32-baseline-2026-09-29.md` was already untracked at the start
of this repair and has been preserved. Nothing has been committed or staged.

## Startup Commands

From the project root, with the tunnel stopped, normal development remains:

```powershell
docker compose down
docker compose up -d
docker compose exec web python manage.py check
```

Do not use `down -v`. No persistent volumes were deleted during verification.
The normal development invocation does not require `.env.local_online`.

Local-online mode requires the explicit override:

```powershell
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml up -d
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml exec web python manage.py local_online_settings_check --format json
```

Compose recreated the web container with the new environment and retained the
existing PostgreSQL service/storage. The web container was left in local-online
mode at the end of verification. No tunnel command or Cloudflare change was made.

## Effective Settings Gate

The JSON payload was inspected, not just the command's exit code:
`status=passed`, `critical_failures=0`, `high_warnings=0`.

| Check | Result |
| --- | --- |
| DEBUG false | PASS |
| Portal hostname in ALLOWED_HOSTS | PASS |
| HTTPS portal origin in CSRF_TRUSTED_ORIGINS | PASS |
| Secure session cookie | PASS |
| Secure CSRF cookie | PASS |
| Proxy header HTTP_X_FORWARDED_PROTO:https | PASS |
| Development 2FA bypass disabled | PASS |
| External users disabled | PASS |
| Local Access Window mode enabled | PASS |
| Protected media configured | PASS: `/app/media/protected`, directory exists |
| Backup path configured | PASS: `/app/backups`, directory exists |
| Hostname configured | PASS: `portal.firstprincipalfund.co.uk` |
| Tunnel name configured | PASS: `fpf-local-access-window` |
| Access application name configured | PASS: `First Principal Fund Portal` |
| Cloudflare secret environment marker check | PASS |

All 15 checks passed. No checker changes, waived checks, or accepted-risk records
were used to obtain this result.

## Regression Results

| Verification | Result |
| --- | --- |
| Normal development down/up/check | PASS; base configuration unchanged |
| Development PostgreSQL | PASS; healthy container and `SELECT 1` |
| Development health and login GET | Both HTTP 200 |
| Local-online Django check | PASS; no issues |
| `makemigrations --check --dry-run` | PASS; no changes detected |
| `migrate --check` | PASS; applied migrations current, no migration writes requested |
| Local-online PostgreSQL | PASS; PostgreSQL backend and `SELECT 1` |
| Local-online healthcheck | `ok`; health and login GET both HTTP 200 |
| Protected-media checker | PASS; existing protected-storage directories present |
| M31 plus Founder Admin PostgreSQL tests | 9/9 passed in 11.021 seconds |
| Existing route permission matrix | 497/497 passed in normal development before the mode switch |

Focused test command, run after switching to local-online mode:

```powershell
docker compose exec web python manage.py test fund.tests_milestone31 fund.tests_ensure_founder_admin --keepdb
```

Tests used the isolated PostgreSQL test database. Expected member/Auditor denial
warnings accompanied successful permission tests. Existing test-only settings
overrides were unchanged; they are not evidence of live TOTP authentication.

The route matrix uses development `force_login` fixtures without completing TOTP,
so it was run in the unchanged development environment before local-online
activation. It is an authorization regression result, not a real local-online
login/2FA test. The existing command was invoked via `call_command` with
`fail_on_error=True` inside `transaction.atomic()`, with rollback forced in
`finally`. User rows/credential values and route-run count were compared before
and after and remained identical. Fixture writes were not retained. No global
2FA override was added to run the matrix.

The full accumulated suite and SQLite smoke tests were not rerun for this narrow
configuration repair; the current passing result is the focused PostgreSQL suite.

## Window State And Safety

`local_access_window_status --actor-email ryanzviuya@gmail.com` reports:

- One existing profile and one existing window.
- No open window; the existing window is `preflight_failed`, never opened.
- External users disabled globally and on the existing window.
- 22 previously recorded critical preflight blockers remain recorded. The settings
  repair does not recalculate or clear stored workflow evidence.
- No live pilot, new window, approval, accepted risk, backup, archive, or financial
  record was created by this repair. No live preflight workflow was executed.
- Real Founder Admin active/staff/superuser flags and Founder Admin role preserved;
  the old demo admin remains inactive/non-staff/non-superuser. No real password
  reset or account update was performed.

Source safety checks found zero forbidden tracked paths among 2,116 tracked files.
`.env.local_online` remains ignored by `.gitignore:4`; the tracked example retains
placeholder/development values. No real credentials were printed or added to
source files, and no database dumps, backups, raw protected media, dependency
caches, or archives were added to Git. This is a current-tree check, not a forensic
scan of all Git history. No commit was made.

## Known M32 Integration Issues

These remain unresolved and explicitly unverified by this repair:

1. Real external DEBUG=False static-file serving.
2. Real Cloudflare HTTPS login CSRF flow.
3. Cloudflare One-Time PIN end-to-end verification.
4. Founder-only external Django login/TOTP.
5. Tunnel shutdown and external-unreachability verification.

The base service still uses `runserver` and its existing static-serving settings.
Passing the settings gate does not make that serving path deployment-safe. No
Cloudflare configuration, tunnel start/stop, external request, or live sign-off
was attempted. Stop here; M32 requires a separate authorized task.
