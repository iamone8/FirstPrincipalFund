# PRE-M32 BASELINE VERDICT

**NO-GO. Milestone 32 implementation has not started.**

Verified on 2026-09-29 against branch `main`, commit `f871bf9`
(`Checkpoint after Milestone 31 Cloudflare local access window mode`).

The mandatory existing local-online configuration gate fails. In addition to the
known static/CSRF integration issues reserved for M32, the existing M31 access-window
mode is not enabled by the documented local-online Compose invocation. This is a
baseline configuration defect, not a newly introduced M32 regression. It is returned
to the operator for review rather than silently waived or repaired during M32.

## Results

| Area | Result |
| --- | --- |
| Repository state | Initially clean on `main`, aligned with the local `origin/main` tracking ref. No source modifications during verification. |
| Source safety | 2,116 tracked files inspected by path; zero forbidden tracked paths detected. `.env.local_online` remains ignored. The tracked example contains placeholder/development values, not real credentials. This was not a forensic scan of Git history. |
| Django check | Passed before and after the accumulated test attempt. |
| PostgreSQL | Reachable; `SELECT 1` and healthcheck passed. PostgreSQL container healthy. |
| Migrations | `migrate` succeeded with no pending migrations; `makemigrations --check --dry-run` reported no changes. Latest fund migration remains `0030_cloudflareaccessevidence_localaccesswindow_and_more`. |
| M31 focused tests | 6 passed on PostgreSQL. |
| Founder Admin command tests | 3 passed on PostgreSQL. Combined focused result: 9/9. |
| Founder Admin status | Intended Tendai Zviuya account exists, has Founder Admin profile, and is active/staff/superuser. Recognised Django PBKDF2-SHA256 password hash; enabled and confirmed 2FA. No password/hash/2FA secret printed or reset. |
| Legacy account | Preserved and disabled, with staff/superuser flags false. No demo seed command was run against the working database. |
| 2FA configuration | Existing development configuration has the global development bypass enabled. Intended local-online configuration disables it. Neither configuration was edited; development bypass must not be mistaken for a verified live 2FA flow. |
| Route permission matrix | 497/497 passed, including Founder Admin, Auditor, member/applicant and anonymous expectations. Run inside a rollback-only transaction to avoid retaining fixture accounts, password resets, member accounts or sessions. No new persistent route-check record was retained. |
| Local Access Windows | Profile and manual Access evidence exist; zero open windows; external users disabled. Latest existing window is `preflight_failed`, with 22 critical checklist blockers reported. No new approvals or passing evidence created. |
| Normal development | `docker compose up -d` succeeded independently of `.env.local_online`. Login GET 200 with CSRF input; all 11 linked local static assets returned 200, including NobleUI CSS/JS, logo, favicon and video. Protected anonymous requests redirect to login. |
| Local-online settings | FAILED: 4 critical failures and 1 high warning, detailed below. |
| Backup framework | Real database backup created and checksum verified using existing commands. No restore performed. |
| Protected media | Built-in check passed; configured media/protected/backup directories exist. Backup and window-archive downloads: anonymous 302, member 403, Founder Admin 200. Direct media/static/backup paths tested returned 404. |
| Dashboard/search/navigation | Dashboard, ledger, populated search, all 10 Local Access Windows list/centre/runbook routes, Operations and Operations Runbooks returned 200 in synthetic authenticated request checks. Role matrix also passed. |
| Full accumulated suite | 351 tests discovered. Incomplete: terminated at the explicitly announced 1,200-second diagnostic limit. No assertion failure was observed in captured output, but there was no final result and no total passed count. Last progress reached M26 tests. No stale `manage.py test` process remained afterward. |
| SQLite | Dedicated temporary SQLite database inside Docker: check passed, all migrations applied, M31 plus Founder Admin command tests passed 9/9. This does not verify the host Windows Python environment. |
| Known live-integration issues | DEBUG=False external static serving, Cloudflare HTTPS login CSRF, Cloudflare OTP flow, and Founder-only external login/TOTP remain unverified/unfixed. These are the user-declared pre-M32 issues, not new baseline regressions. |

## Local-Online Blocker Diagnosis

The ignored `.env.local_online` already contains the requested secure settings,
including `LOCAL_ACCESS_WINDOW_MODE=True`. No secrets from it were printed.
However, Compose's `--env-file` provides interpolation inputs; it does not inject
every variable into the service environment automatically. The current
`docker-compose.yml` does not forward several required settings to `web`.

The one-off container used the same Compose service definition and environment
without publishing ports or replacing the running development/test container:

```powershell
docker compose --env-file .env.local_online run --rm --no-deps web python manage.py local_online_settings_check --format json
```

| Effective check | Result |
| --- | --- |
| DEBUG false | Passed |
| Portal allowed host | Passed |
| Trusted HTTPS CSRF origin | Failed, critical |
| Secure session cookie | Failed, critical |
| Secure CSRF cookie | Failed, critical |
| Proxy HTTPS header | Failed, high |
| Development 2FA bypass disabled | Passed |
| External users disabled | Passed |
| Local Access Window mode enabled | Failed, critical |
| Protected media and backup paths | Configured and present |
| Hostname, tunnel name, Access app name | Configured |
| Cloudflare secret environment marker check | Passed |

The checker exits zero even when its payload reports failure; the payload, not just
the exit code, was used for this verdict. No bypass or accepted risk was created.

Related configuration evidence for the known M32 issues:

- `docker-compose.yml:24` explicitly defaults `DJANGO_USE_WHITENOISE` to false,
  overriding the settings module's DEBUG=False default for WhiteNoise.
- `docker-compose.yml:20` still runs Django `runserver` and does not collect static
  files on startup. This is not a deployment-safe local-online serving path.
- The CSRF trusted origins, secure-cookie settings and proxy SSL header are not
  forwarded by the Compose service environment.
- `first_principal_fund/settings.py:233` defaults access-window mode to false when
  it is not supplied. This additional M31 configuration blocker is outside the
  specifically listed static/CSRF/OTP/manual-login exceptions to the baseline gate.

These findings explain configuration defects consistent with the reported live
issues; they are not a claim that the external browser flow was reproduced or fixed.

## Commands And Evidence

Primary baseline commands executed:

```powershell
git status
git branch --show-current
git log -1 --oneline
git check-ignore -v .env.local_online
docker compose up -d
docker compose exec web python manage.py check
docker compose exec web python manage.py migrate
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python manage.py test fund.tests_milestone31 fund.tests_ensure_founder_admin --keepdb
docker compose exec web python manage.py local_access_window_status --actor-email ryanzviuya@gmail.com
docker compose exec web python manage.py protected_media_check
docker compose exec web python manage.py backup_database --actor-email ryanzviuya@gmail.com --notes "Pre-M32 baseline verification; no restore"
docker compose exec web python manage.py verify_backup --actor-email ryanzviuya@gmail.com --reference BACKUP-20260929-131103-8F218E50
docker compose exec web python manage.py test --keepdb --noinput
docker compose exec web python manage.py healthcheck
```

The existing `route_permission_check --fail-on-error` command was invoked via
`call_command` inside `transaction.atomic()` with rollback set in `finally`.
Its implementation otherwise creates/updates fixture users and member accounts in
the working database. Captured result: `497/497 route permission checks passed`.

SQLite isolation commands:

```powershell
docker compose exec -e DATABASE_URL=sqlite:////tmp/fpf_pre_m32_smoke.sqlite3 web python manage.py check
docker compose exec -e DATABASE_URL=sqlite:////tmp/fpf_pre_m32_smoke.sqlite3 web python manage.py migrate
docker compose exec -e DATABASE_URL=sqlite:////tmp/fpf_pre_m32_smoke.sqlite3 -e USE_SQLITE_FOR_TESTS=True web python manage.py test fund.tests_milestone31 fund.tests_ensure_founder_admin --keepdb --noinput
```

Protected backup evidence:

- Record: `BACKUP-20260929-131103-8F218E50` (Verified).
- Container path: `/app/backups/BACKUP-20260929-131103-8F218E50-database.dump`.
- Protected download route: `/operations/backups/54/download/`.
- SHA-256: `2ca41836c0a905147aec9891b149c045091e4610ffcbdcc38b8c43eb521a7f8c`.
- No raw backup was copied into an evidence archive or source-control directory.
- The existing Local Access Window archive contained 19 entries, README and
  manifest; no forbidden/raw backup/database/nested-archive paths were found.
  Its contents were not republished or rewritten.

## Verification Limitations And Safety

- Authenticated request probes used Django test-client sessions within rollback-only
  transactions, not the operator's password/TOTP. Browser visual verification was
  unavailable because the browser connection failed. No Cloudflare OTP or live
  Founder-only pilot sign-off was attempted or claimed.
- Early ad hoc request probes closed their own database connection while wrapped
  in a rollback transaction, producing artificial 500s. Disabling connection-lifetime
  cleanup only in the probe process resolved this; all repeated target requests
  returned 200. No application fix or authentication override was introduced.
- The full suite was terminated by identifying its exact PID/start identity and
  `manage.py test --keepdb --noinput` arguments at the 20-minute limit. A subsequent
  process scan found no remaining test process. Django check and healthcheck still
  passed. The incomplete suite is not passing evidence.
- Cloudflare evidence/profile models have no credential fields; no recognised
  credential markers were found in inspected Access evidence text. This is not a
  guarantee against every possible secret embedded in arbitrary uploaded content.
- Existing global development 2FA bypass remains true; no security settings were
  changed. Keep the tunnel stopped while operating normal development services.
- No financial history, credentials, window statuses, approvals, or published
  records were changed. Only the authorised working-database backup/verification
  records and their audit entries were intentionally added. Tests used isolated
  databases; route probes rolled back their writes.

## Next Action

Review and authorise a narrow baseline configuration repair for the existing
local-online Compose environment forwarding, then rerun the failed baseline gate.
Do not open a window on this configuration. After the baseline is accepted, resume
M32 static/CSRF hardening and its Founder-only verification layer. No M32 models,
migrations, commands, routes, pilot records, or live approval were implemented.
