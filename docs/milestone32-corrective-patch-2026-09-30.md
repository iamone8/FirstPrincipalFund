# M32 Live-Pilot Corrective Patch

Date: 2026-09-30. Scope: the two reported M32 defects and recovery of the existing
failed pilot only. The existing edits were continued without reset or rebuild.
No M33 feature, Cloudflare change, tunnel operation or retry window was performed.

## Confirmed Root Causes

### Portal Entry

The web logs contained `Forbidden: /` during the reported pilot. Login and TOTP
routes were already allowed for anonymous requests. The missing route was the
portal root: the Founder guard returned 403 before the normal home redirect could
execute. Merely exempting the root would still redirect through the protected
dashboard, so the correction explicitly redirects anonymous GET/HEAD `/` directly
to login, or to the existing TOTP challenge for the approved pending session.

The new redirect occurs only after open-window, expiry, exact Founder allowlist,
HTTPS and other-session-identity checks. POST `/` and anonymous internal routes
remain denied. Cloudflare email/JWT headers are not trusted as Django identity.
Password authentication, CSRF middleware, secure cookies, real TOTP, disabled
development bypass and disabled general external access are unchanged.

### Failed Completion

The original phase rules only permitted live observations while a window was
open. The real operator shut down safely before reporting `styled_login = failed`.
After closure the failed observation was rejected, so the pending verification
had neither a failure nor every required passing observation. Completion therefore
refused it, and finalisation required a completed verification/current archive.

Both defects were reproduced before the implementation change: the isolated root
regression failed, and the closed-window failure-recording regression raised the
reported phase error.

## Exact Corrections

- Anonymous GET/HEAD root redirects only into the existing authentication flow.
  Anonymous private pages, non-approved logged-in users and non-approved pending
  2FA sessions remain denied. Closed/expired/no-open-window states still return 503.
- A previously unrecorded live failure can be appended during closing or after
  closure, only for a window that was actually opened. Late passes are forbidden.
  Existing observations cannot be overwritten, including earlier passing checks.
- `complete_live_access_verification --failed-check <code>
  --confirmed-by-operator` atomically appends the operator-observed failure and
  completes verification as failed. It requires an active authorized Founder,
  closed window and every existing non-waivable shutdown/backup/incident gate.
- The observation has a new recording timestamp and an audit marker
  `reported_after_open_phase`; nothing is backdated. Audit failure rolls back the
  action. Existing observations and decisions remain immutable.
- Unreached/unrecorded checks are not inserted as passing observations. Their codes
  are listed in `completion_snapshot.pending_checks`, and the completed UI displays
  `Not recorded`. Ordinary successful completion still requires all checks passed.
- The existing archive/finalisation services work after failed completion and
  preserve earlier archive records/files. Passing FounderPilotSignoff remains
  impossible for a failed run. Future pilots use new windows.
- The UI's `complete_failed` action calls the same service and permission checks.

No model/schema change or new migration is required.

## Files Changed

- `fund/middleware.py`
- `fund/live_access.py`
- `fund/live_access_views.py`
- `fund/management/commands/_live_access.py`
- `fund/tests_milestone32.py`
- `docs/founder-only-live-access-pilot.md`
- `docs/milestone32-corrective-patch-2026-09-30.md`

## Validation

| Check | Result |
| --- | --- |
| Django system check | Passed; zero issues |
| Migration drift | No changes detected |
| Combined PostgreSQL tests | 41/41 passed in 34.590s; zero failures/errors/skips |
| Standalone M32 tests | 32/32 passed in 25.926s, including 13 new regressions; zero failures/errors/skips |
| M31 / Founder Admin portion | Six / three tests, included in combined pass |
| SQLite system check / migrations | Passed; no pending migrations |
| SQLite combined tests | 41/41 passed in 33.818s; zero failures/errors/skips |
| Route permission matrix | 504/504 passed; fixture changes rolled back |
| Local-online settings JSON | 15/15 passed; zero critical failures/high warnings |
| Restarted local-online runtime | Gunicorn; DEBUG, 2FA bypass and external users all False |
| Local HTTP static assets | 11/11 returned 200 |
| Closed portal root at local origin | 503 as required; no window opened for this check |
| Current failed archive | Checksum, three-file allowlist and failed manifest verified |

The focused tests cover password-to-TOTP authentication with CSRF enforcement,
untrusted-origin/missing-token rejection, invalid credentials, successful TOTP,
logout, anonymous/private-route denials, members/applicants/other Founders, pending
non-approved sessions, no-window/closed/expiry, static assets and public health.
They also cover each shutdown prerequisite, late-failure immutability, explicit
confirmation/permissions, audit rollback, archive history, failed finalisation,
no passing signoff and fresh-pilot creation in the isolated test database.

SQLite used the repository-supported `DATABASE_URL` and `USE_SQLITE_FOR_TESTS`
fallback inside Docker. Its smoke database was `/tmp/fpf_m32_smoke.sqlite3` and
Django used an isolated test database. No Windows Python installation was required.

The route matrix ran in an unexposed development-config one-off container using
the existing force-login fixtures. Its transaction was rolled back; user rows,
password hashes, active/staff/superuser flags and route-run count were identical
afterward. This is authorization testing, not external TOTP evidence.

The accumulated PostgreSQL attempt discovered **383 tests** and hit its bounded
300-second diagnostic limit with exit 124. It is **INCOMPLETE, NOT PASSED**. The
five-minute limit was used for this narrow patch after the two prior 20-minute
attempts timed out. Last named output included M26/M27 and acceptance fixture
activity; no final unittest pass/failure summary exists. Only its own test process
group was terminated. Test output is in ignored `m32-corrective-accumulated.log`.
The diagnostic containers have exited; no stale test process remains in the main
web service. Only the intended web and healthy PostgreSQL services remain running.

No operator-database demo seed was run. Fixtures and demo seeds used by tests were
confined to isolated test databases, and the route fixtures were rolled back.

## Existing Pilot Recovery

Window: `FPF-LAW-WIN-20260929-CFB2D10C`.
Verification: `FPF-LIVE-20260929-FA69F74A`.

The following supported workflow was executed, using the operator's explicit
reported `styled_login` failure. It was not an invented browser observation:

```powershell
docker compose exec web python manage.py complete_live_access_verification --run FPF-LIVE-20260929-FA69F74A --failed-check styled_login --confirmed-by-operator
docker compose exec web python manage.py generate_local_access_window_archive --window FPF-LAW-WIN-20260929-CFB2D10C --actor-email ryanzviuya@gmail.com
docker compose exec web python manage.py finalise_local_access_window --window FPF-LAW-WIN-20260929-CFB2D10C --actor-email ryanzviuya@gmail.com
```

Commands were invoked through `call_command` inside a transaction with preservation
assertions before committing. This is now completed; do not re-run completion on
the immutable failed verification. Query status instead:

```powershell
docker compose exec web python manage.py live_access_verification_status --window FPF-LAW-WIN-20260929-CFB2D10C --format json
```

Final state:

- Window: **finalised**, never reopened.
- Verification: **failed**.
- Observations: seven earlier passing records preserved, one new failed
  `styled_login` observation; **14 checks remain unrecorded/unpassed**.
- Passing FounderPilotSignoff count: **zero**.
- Original opening: `2026-09-29T22:38:38.408653+00:00`, unchanged.
- Original closure: `2026-09-29T23:00:41.591934+00:00`, unchanged.
- Earlier checks, decisions, checklist, allowlist, backup evidence and backup
  records were compared before/after and remained identical.
- Earlier archive metadata and bytes were compared before/after and preserved.
- Other windows remained unchanged. No new retry was created.
- Ledger transactions, unit transactions, member accounts, monthly valuations,
  snapshots and statements had identical before/after fingerprints.

New archive: `FPF-LAW-ARCHIVE-20260930-224C45D0`.
Protected route: `/local-access-windows/archives/5/download/`.
Container path:
`/app/media/protected/local_access_windows/FPF-LAW-WIN-20260929-CFB2D10C_RVZGCe7.zip`.
SHA-256: `cffde0fbe65f8cf3110c2f4b67703d0a71e5870d11eb5623fb6953d053b8160f`.

Contents are exactly `README.txt`, `manifest.json` and `verification.json`.
Manifest status is failed; pending check codes remain explicit. No passwords, OTPs,
TOTP secrets, Cloudflare credentials, environment files, raw backups, databases,
protected media contents or nested archives are included.

## Retry Readiness

**READY FOR FOUNDER PILOT RETRY**

All required focused regression, migration/check, settings and route gates pass.
The accumulated suite remains incomplete as reported above. No final full-suite
pass is claimed. The web service was restarted to load the corrected guard.

The failed pilot is not a passing pilot. A fresh pilot is supported after this
finalisation; the working database currently has zero open windows and zero
unfinished Founder pilots. No retry has been created or started.

The operator must still perform a new approved/preflighted manual attempt with
current Access evidence and backup prerequisites. No critical gates were waived,
no Cloudflare settings changed, no credentials added and no tunnel started. The
patch does not claim that the external browser login/TOTP path has been retried.
The real `.env.local_online` remains ignored, no environment file was edited, and
no source commit/staging operation was performed. Stop at the M32 correction.
