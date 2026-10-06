# Milestone 33 validation

## Pre-M33 baseline

PRE-M33 BASELINE: GO

Before source edits, `main` was clean at
`8885afc5a23331ed18347365e7069e8dae20df50` (Add minimal investment dashboard v2).
`git ls-remote origin refs/heads/main` confirmed the same remote commit.

- Django check: no issues. Migration drift: no changes.
- PostgreSQL: 62/62 Dashboard V2, M31, M32 and Founder Admin tests passed.
- SQLite: the same 62/62 passed in the isolated test database.
- PostgreSQL legacy M10/M2/M5/M16 security, accounting, close and performance:
  52/52 passed with their expected development fixture settings. Real TOTP tests
  retain their own secure overrides. Four M10 fixture expectations initially
  failed under local-online defaults; the serving configuration was not weakened.
- Rollback-safe route matrix: 504/504. A portless one-off development container
  wrapped the matrix in `transaction.atomic()` with unconditional rollback.
  All accounts/fund model contents matched before/after. Sequence increments on
  rolled-back inserts do not represent persisted financial/account records.
- Local-online settings: passed, zero critical failures and zero high warnings.
- Dashboard V2 and collected M32 static readiness: enabled/passed.
- No open window; no unfinished Founder window. Successful October 4 M32 window
  remains finalised, verification passed, one signoff. Failed September 29 window
  remains finalised/failed. The separate cancelled, never-opened attempt retains
  its historical pending verification; it is not an unfinished active pilot.
- Global external users: false; development 2FA bypass: false. No tunnel/service
  control code was found in the M31/M32 access services.
- Tracked-path scan: no real environment files, database/dump files, protected
  media, backups, exports, dependency caches, archives or private-key paths.
  Common credential/private-key pattern scan returned no matches. This is a
  targeted source check, not a guarantee against all possible secret formats.

Operator accounts/fund aggregate model digest before changes:
`ec58d1ab558e25f9f9926e396a5106b47d841841b6c44a148b90b298ea4b6d78`.
No record contents or credentials are included in this report.

## Accepted dashboard contract

The Django flag is `FEATURE_MINIMAL_DASHBOARD_V2`, mapped from the case-sensitive
environment variable `feature_minimal_dashboard_v2`, default false. The running
local-online web process resolved it true at baseline. Legacy rollback remains.

Financial staff Portfolio Value uses `calculate_current_nav`; ordinary profiles
use their own closed `MemberMonthlySnapshot.closing_value`. Total Profits is the
latest published non-future `PortfolioPerformancePeriod.total_return_amount` for
authorized financial viewers, otherwise only the user's visible published
`MemberPerformanceSummary.estimated_member_gain_loss`. No profit chart exists.

`can_view_all_financials` (Founder Admin, Treasurer, Auditor) controls participant
disclosure. Other members receive the accepted aggregate allocation presentation,
not private participant rows. Contribution history is canonical posted unreversed
inflow ledger contributions, fund-wide only for authorized roles and otherwise
own-member only. Insights use own acknowledgements/schedules/statements and
permission-filtered governance documents/routes. No accounting formula changes
are planned for M33.

## Implementation validation

Final review: 2026-10-06 (Europe/London). The filename retains the implementation
and test date. This is implementation readiness only, not a successful real pilot.
No real M33 users, window, Access policy or live signoff were created.

### Architecture and migration

M33 extends the existing M31 window and M32 manual-evidence services. It adds
structured participants, an exact-three-identity Access review, immutable scoped
observations, protected metadata archive and one passing signoff. It neither
authenticates from Cloudflare headers nor manages Cloudflare or the Windows service.
All workflow mutations are local Founder-admin operations using controlled services.

Migration: `fund/migrations/0032_three_user_read_only_pilot.py`, dependent on
`0031_founder_live_access_verification` and the swappable user model.

| Model | Exact table | Purpose |
| --- | --- | --- |
| ThreeUserPilotRun | fund_threeuserpilotrun | One dedicated window/run; immutable after completion |
| ThreeUserPilotParticipant | fund_threeuserpilotparticipant | Founder/A/B linked to existing account and allowance, with identity/role/readiness snapshots |
| ThreeUserAccessReview | fund_threeuseraccessreview | Immutable explicit three-participant review, Access evidence snapshot, expiry and attestations |
| ThreeUserPilotCheck | fund_threeuserpilotcheck | Immutable per-scope observations, attempts, result, actor/time |
| ThreeUserPilotSignoff | fund_threeuserpilotsignoff | One immutable passing signoff linked to protected archive |

Exactly five CreateModel operations and five constraints on the new tables only:
`m33_unique_user`, `m33_unique_designation`, `m33_unique_email`,
`m33_designation_valid`, `m33_unique_observation`. Primary keys, unique references,
one-to-one run/window, participant/allowance and signoff/run links, and indexed
foreign keys are also generated by Django. No existing financial/accounting
model schema is changed; no data migration exists.

`ThreeUserMigrationTests.test_additive_migration_reverses_and_reapplies_in_test_database_only`
passed on PostgreSQL and SQLite. It confirms the five tables exist, reverses to
0031, asserts the table set is exactly the prior set minus those five, reapplies
0032 in a finally block, and asserts the original complete table set. No operator
database was used for destructive reversal testing. A separate fresh in-memory
SQLite migration/check pass confirmed all migrations applied and no pending drift.

The operator database intentionally has **not** retained migration 0032 and has
no M33 tables. The route matrix temporarily applied the additive schema within
an unconditional rollback transaction; both data and schema rollback were
verified. Operator rollout/migration/restart remains a later manual prerequisite.

### Identity, evidence and lifecycle

- Exactly three distinct existing users/emails: the legitimate M32 Founder Admin,
  one User A and one User B. A/B must be ordinary Founder Member or Read-Only Member
  profiles, not staff/superusers. Active profiles, usable non-copied password
  records and independently confirmed enabled TOTP are required. No account is
  automatically created, invited, demoted or given a password.
- Unique DB constraints support atomic creation; approval/opening/admission
  recheck actual current users, roles, allowances and confirmed devices.
- `ThreeUserAccessReview` explicitly links all three participants to current
  verified Access evidence for the exact profile, hostname and application.
  Count three, exact-email/no-wildcard policy, OTP, session duration, no-bypass
  and separate-credential attestations are required. Snapshot/24-hour validity
  checks detect changes; substitution after approval is rejected. No API is used.
- Preflight must be passing and younger than 30 minutes; controls are re-evaluated
  at approval/open. Dashboard V2, secure local-online settings, storage, migration,
  composition, emergency plan, verified checksum/freshness-backed backup and no
  failed observations are mandatory. Critical controls cannot be waived.
- There are 97 mandatory manual observations: 12 shared, 23 for each of the three
  users, and eight additional cross-user isolation checks each for A and B.
  No machine preflight marks a browser observation passed.
- Failed live observations close admission by moving open to closing. Shutdown
  attempts append evidence without overwriting failures. Even a later successful
  shutdown cannot convert a failed pilot into a passing one. Late failure is
  supported after shutdown; late passing evidence is rejected.
- Closure requires recorded manual tunnel stop, fresh external unreachability,
  a verified new post-stop backup and resolved/reviewed incidents. Failed pilots
  may archive/finalise with unreached observations recorded as not performed;
  they cannot sign off. A fresh pilot can follow finalisation.
- Successful signoff requires finalised/passed verification, every mandatory
  observation, no historical failure and a valid post-completion archive. The
  single signoff is immutable and repeated creation is idempotent.

### Dashboard and object isolation

No Dashboard V2 accounting formula, chart dataset, profit semantics or layout was
redesigned. The old dashboard remains available with the feature flag off outside
M33. `test_security_settings_and_v2_flag_block_approval_and_open` proves flag-off
blocks preflight/approval/opening, flag-on permits that gate;
`test_expired_closed_flag_disabled_and_no_window_fail_closed` also checks serving
admission. `test_local_operator_and_legacy_dashboard_remain_available` proves the
local legacy fallback and local operational mutation still work.

The isolated fixture has deliberately different values. Founder sees authorized
fund NAV GBP 320.00 and published fund profit GBP 83.46 plus permitted participant
details. A sees only own closed value GBP 500.00, own published gain GBP 33.38 and
monthly contributions [0, 200, 40]. B independently sees GBP 750.00, GBP 50.08 and
[80, 0, 0]. These are test values, never operator data. Unpublished member gain
displays Not published without substituting zero or fund profit.

`test_founder_dashboard_authoritative_scope_and_readonly_cta`,
`test_user_a_dashboard_html_and_chart_isolation`,
`test_user_b_dashboard_html_and_chart_isolation`, and
`test_unpublished_profit_is_valid_not_fabricated_or_fund_fallback` assert this scope.
Restricted participant names/emails, fund values/profit and contribution values
are absent from member HTML and serialized chart data. The rendered HTML includes
the embedded JSON/JavaScript payload; server context assertions verify the chart
series independently. No browser screenshot or JavaScript execution is claimed.

`test_insights_and_search_scope_both_directions`,
`test_statement_profile_ledger_and_protected_download_isolation`, and
`test_broader_module_object_isolation_both_directions` exercise A-to-B and B-to-A:
member-account/profile IDs, ignored malicious query parameters, ledger/contribution
schedules, own/other statements and protected PDFs, private governance documents,
search results, withdrawals, loan applications, distribution entitlements, admin
and internal investment pages. Unauthorized direct responses are 403/404 (or
the established admin redirect), not other-user data. Search may echo the user's
own query but returns no unauthorized result links. The existing 21 Dashboard V2
tests also passed unchanged in both combined runs.

### Business-read-only boundary and GET inventory

`FounderPilotAccessMiddleware` identifies a request by enabled local-access-window
mode and normalized host matching the configured portal hostname. For exactly
one open M33 window it checks current time, approval, manual tunnel-running
confirmation, exact participants/Access evidence, pending read-only run, no failed
observation, V2 enabled and secure settings. Existing password and verified TOTP
session remain required; asserted Cloudflare identity headers do not authenticate.

All three identities, including Founder, are subject to the external write freeze.
POST/PUT/PATCH/DELETE and other non-read methods are rejected before business views.
Only POSTs to the exact existing login, TOTP-login and logout paths are exempt.
Safe read methods enter a ContextVar and default-database SQL execution guard.
Known GET write branches render safely or refuse file generation before effects.
The guard rejects other business SQL mutations, including nested DML in SELECT
CTEs. It is defense in depth for existing application SQL, not a database security
role or a general arbitrary-SQL sandbox. No second database alias is configured.

The complete route/service/prior-effect/M33/non-M33/test inventory is maintained
in [the runbook's GET side-effect section](three-user-read-only-pilot.md#read-only-implementation-and-get-side-effects).
It covers preferences, 12 policy pages/helpers, missing member account, month-close
and year-end checklists, statement loan summary/PDF generation, Integrity definition
refresh, scenario seeding, loan schedule generation, export/simulation/staging
download status and readiness/closure/activation download decisions. Dedicated
before/after database tests and the Founder read-route sweep passed on both DBs.
The PDF test also proves unchanged files and an uncalled generator.

This is **business-read-only**, not zero persistence. INSERT-only general AuditLog
and M31 window download decisions remain permitted. Auth endpoints/session handling
retain login attempts/lockout/last-login/OTP-last-used/session changes. These are
security/audit writes, not financial or operational status mutations. Existing
normal local/CLI behavior is retained; the guard is request-scoped and removed
in finally blocks. No financial posting or automated repair was added.

`test_all_three_users_denied_all_business_write_methods` executes 228 crafted
requests: three identities x four methods x 19 targets, including ledger create/
post/reverse, contribution payment, bank import/match, close, statement publish,
withdrawal execution, investment post, loan application, distribution post,
governance/member creation, onboarding, security, backups, Django user admin and
the M33 operator action page. Separate tests exercise real CSRF/password/TOTP/logout
for each identity and rejected low-level inserts/updates/deletes.

### Commands, UI and archives

Nine new commands (plus shared private command base):

| Command | Purpose / gate |
| --- | --- |
| create_three_user_pilot | Existing explicit identities, composition/period/conflicts; creates scheduled evidence only |
| three_user_pilot_status | Read-only pilot metadata and checklist |
| record_three_user_access_review | Current exact-three Access review; explicit operator/no-bypass/separate-credentials confirmations |
| record_three_user_pilot_check | Known scope/code and actual result; operator confirmation and lifecycle gate |
| record_three_user_pilot_backup | Link verified, fresh database/full backup under protected root with matching hash/size |
| run_three_user_pilot_preflight | Machine checks only; records results, supports fail-on-error |
| begin_three_user_pilot_shutdown | Open to closing only; no service operation |
| complete_three_user_pilot_verification | Closed window, all pass or immutable failure/unreached evidence |
| create_three_user_pilot_signoff | Explicit confirmation, successful/finalised run, checksum-valid archive, unique immutable signoff |

All changes affect only pilot/evidence/audit records; status is read-only. Founder
permissions are required for changes. Existing M31 approve/open/close/cancel/
archive/finalise commands reuse the M33 gates. Exact arguments, safety gates and
manual examples with placeholders are in the runbook; no real lifecycle command
was executed. All nine new commands were exercised in isolated tests.

New routes: `/local-access-windows/three-user-pilots/`,
`/local-access-windows/three-user-pilots/<id>/`, and
`/local-access-windows/three-user-pilots/runbook/`. Parent navigation/search/admin
and permission-matrix integration use existing role controls. Founder manages
locally; Treasurer/Secretary/Auditor oversight is read-only. Ordinary members and
applicants cannot enter the operator center. Rendered response tests verify users,
designations, roles, TOTP readiness, Access/V2/read-only status, preflight, checks,
backups, shutdown, archive and signoff without exposing secrets. Browser screenshot
verification was not performed; external browser review remains manual.

Test-only archives contain exactly `README.txt`, `manifest.json`,
`verification.json`: fixed metadata, internal participant IDs/roles, scoped
observations, review/preflight/backup references and completion status. They exclude
emails and unnecessary PII, passwords/OTP/TOTP secrets, Cloudflare credentials,
environment files, dumps, raw backups/media/statements and nested archives. No
recursive source/file collection takes place. Tampering and path traversal tests
pass. Storage: `MEDIA_ROOT/protected/local_access_windows/`; download through
`/local-access-windows/archives/<id>/download/` with existing permissions.
No operator M33 archive was generated. Historical M31/M32 evidence is not reused
or rewritten by M33 and remained fingerprint-identical.

### Test results

| Validation | Discovered | Passed | Failed | Errors | Skipped | Duration/result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Dedicated M33, accepted result | 59 | 59 | 0 | 0 | 0 | Also included in both combined selections |
| PostgreSQL combined focused | 198 | 198 | 0 | 0 | 0 | 275.254 seconds, exit 0 |
| SQLite combined focused | 198 | 198 | 0 | 0 | 0 | 242.004 seconds, exit 0 |
| Expanded rollback route matrix | 518 | 518 | 0 | 0 | 0 | Dynamic expected count 518, previous baseline 504 |
| Accumulated PostgreSQL attempt | 463 | Unknown | Unknown | Unknown | Unknown | INCOMPLETE, NOT PASSED; exit 1, no final runner summary |

Combined module breakdown: M33 59, Dashboard V2 21, M32 32, M31 6, Founder Admin 3,
M10/M2/M5/M16 legacy security/accounting/month-close/performance 52, M9 onboarding
21, accounts 4. Test-only development defaults are supplied for legacy fixtures;
M33/M31/M32 and real TOTP tests retain their own secure class/method overrides.
The serving configuration was not changed.

The final commands were:

```text
docker compose exec -T -e USE_SQLITE_FOR_TESTS=False -e SECURITY_DEVELOPMENT_2FA_BYPASS=True -e LOCAL_ACCESS_WINDOW_MODE=False -e feature_minimal_dashboard_v2=False web timeout 360 python manage.py test fund.tests_milestone33 fund.tests_dashboard_v2 fund.tests_milestone32 fund.tests_milestone31 fund.tests_ensure_founder_admin fund.tests_milestone10 fund.tests_milestone9 fund.tests_milestone2 fund.tests_milestone5 fund.tests_milestone16 accounts.tests --keepdb --noinput
docker compose exec -T -e USE_SQLITE_FOR_TESTS=True -e SECURITY_DEVELOPMENT_2FA_BYPASS=True -e LOCAL_ACCESS_WINDOW_MODE=False -e feature_minimal_dashboard_v2=False web timeout 420 python manage.py test fund.tests_milestone33 fund.tests_dashboard_v2 fund.tests_milestone32 fund.tests_milestone31 fund.tests_ensure_founder_admin fund.tests_milestone10 fund.tests_milestone9 fund.tests_milestone2 fund.tests_milestone5 fund.tests_milestone16 accounts.tests --keepdb --noinput
```

Earlier development iterations are not counted as passes: the 44-test drafts
initially had one failure/11 errors, then one failure; the 53-test iteration had
one Integrity GET-side-effect failure; the 57-test iteration had three incorrect
fixture URL-name errors; the first 59-test iteration had one incorrect fixture
LoanAccount field error. Those defects/fixtures were corrected before the final
198-test PostgreSQL and SQLite passes. No application source changed afterward;
only final documentation was completed.

The single accumulated attempt used PostgreSQL, the same legacy fixture defaults,
`--keepdb --noinput --verbosity 2` and a configured 360-second bound. It discovered
463 tests. The last named test was
`fund.tests_milestone24.Milestone24OperationalPolishTests.test_acceptance_commands_and_reports`;
its final log line suggested the existing route check. There is no final test
summary. The execution tool returned exit 1, not timeout's usual 124, so elapsed
duration/timeout as the cause cannot be confirmed. This is **INCOMPLETE, NOT PASSED**,
not 463 passes and not a diagnosed application regression. `/proc` inspection
confirmed no remaining `manage.py test` process. No second accumulated attempt
was made. The log is `/tmp/m33-full-suite.log` inside the web container, not source.

Migration reverse/reapply ran as the final TransactionTestCase on both focused
backends. Additional fresh `DATABASE_URL=sqlite:///:memory:` / development-settings
validation ran `migrate`, `check`, `makemigrations --check --dry-run` and inspected
the migration plan: M33 applied, all migrations applied, no changes detected,
no system issues. No PostgreSQL-only M33 feature was skipped or masked on SQLite;
PostgreSQL remains the intended environment (SQLite does not prove row-lock behavior).

### Security, route rollback and operator safety

Final Django check: zero issues. Migration drift: no changes detected.
Local-online settings: passed with zero critical failures and zero high warnings.
DEBUG false; secure session/CSRF cookies; HTTPS trusted origin and proxy header;
development TOTP bypass false; global external users false; protected-media and
backup paths present; configured Cloudflare secret environment checks passed.
Dashboard V2 true and M32 plus Dashboard V2 collected assets ready.
Compose reports web `127.0.0.1:8000` and database `127.0.0.1:5432` only, database
healthy. No serving settings, environment files or Compose files changed.

Expanded matrix expected count was computed from `ROUTE_PERMISSION_MATRIX`, not
hard-coded to 504. Two additional routes x seven roles added 14 checks: 518/518.
It ran in a portless one-off process, with additive M33 schema and fixtures inside
an unconditional transaction rollback. `ROLLBACK_VERIFIED` and
`SCHEMA_ROLLBACK_VERIFIED` both true. Before/after operator digest identical:

```text
ec58d1ab558e25f9f9926e396a5106b47d841841b6c44a148b90b298ea4b6d78
```

Final 2026-10-06 read-only fingerprint repeated the baseline across all existing
accounts/fund models (new M33 tables absent): exact same digest. Thus no measured
user/profile, invitation, ledger/balance, valuation, statement, historical
evidence/signoff or other persisted operator domain record changed. There are
zero open windows, zero unfinished Founder windows, one existing M32 signoff;
the passed/finalised, failed/finalised and never-opened cancelled histories retain
their previous statuses. No real M33 pilot or participants exist. No real users or
invitations were created, no operator demo seed or email send was run, no window
approved/opened, no Cloudflare configuration changed, no cloudflared service
command executed. No global external-user enablement, M34 or deployment occurred.

### Source handoff

Branch remains `main` at the accepted baseline commit; changes are uncommitted,
unstaged and unpushed. Final status: 23 modified tracked files and 21 expected new
source/doc/template files. No unintended generated file was added to source.
`git diff --stat` for tracked files: 23 files, 297 insertions, 34 deletions; new
untracked files are not included by that Git command. `git diff --check` passed.

Modified files:

```text
README.md
deployment/README.md
fund/acceptance.py
fund/admin.py
fund/context_processors.py
fund/integrity.py
fund/local_access_windows.py
fund/middleware.py
fund/models.py
fund/production_simulation.py
fund/readiness_closure.py
fund/remediation.py
fund/reporting.py
fund/search.py
fund/services.py
fund/staging_activation.py
fund/staging_deployment.py
fund/staging_readiness.py
fund/ui.py
fund/urls.py
fund/views.py
templates/base.html
templates/fund/local_access_windows_dashboard.html
```

New files:

```text
docs/milestone33-validation-2026-10-05.md
docs/three-user-read-only-pilot.md
fund/management/commands/_three_user_pilot.py
fund/management/commands/begin_three_user_pilot_shutdown.py
fund/management/commands/complete_three_user_pilot_verification.py
fund/management/commands/create_three_user_pilot.py
fund/management/commands/create_three_user_pilot_signoff.py
fund/management/commands/record_three_user_access_review.py
fund/management/commands/record_three_user_pilot_backup.py
fund/management/commands/record_three_user_pilot_check.py
fund/management/commands/run_three_user_pilot_preflight.py
fund/management/commands/three_user_pilot_status.py
fund/migrations/0032_three_user_read_only_pilot.py
fund/pilot_read_only.py
fund/tests_milestone33.py
fund/three_user_pilot.py
fund/three_user_pilot_views.py
templates/fund/pilot_read_unavailable.html
templates/fund/three_user_pilot_detail.html
templates/fund/three_user_pilot_list.html
templates/fund/three_user_pilot_runbook.html
```

Existing ignored files remain ignored: `.env.local_online`, dependency/virtualenv
caches, Python bytecode, `db.sqlite3`, protected media/backups/exports/staticfiles
and prior M32 validation logs. Tests used isolated test DBs and temporary files;
the fresh SQLite check used memory only. No real secret/environment file was
edited or printed. The tracked forbidden-path scan found zero matches and
environment/settings/Compose diff found zero changes. This is a targeted check,
not a claim that every conceivable secret format has been independently audited.

### Remaining manual prerequisites and limitations

1. Review the uncommitted source and back up locally; apply migration 0032 and
   recreate serving workers with the tunnel stopped, following the runbook. The
   operator installation was deliberately not rolled forward in this task.
2. Independently prepare the actual A/B accounts, roles, separate passwords and
   TOTP using existing workflows. No real A/B identities were supplied here.
3. Persist/reconfirm V2 and secure local-online settings; manually review current
   exact-three-identity Access policy, OTP/session duration/no-bypass evidence.
4. Create the real scheduled pilot only with explicit operator authorization,
   produce a fresh verified pre-backup and passing preflight, then manually
   approve/start/open. App evidence is an operator attestation, not independent
   Cloudflare proof. Different salted password hashes alone cannot prove different
   plaintext passwords; operator separate-credential attestation is required.
5. Perform all 97 real browser observations, negative tests and shutdown/post-backup/
   incident review; archive/finalise/sign off only when appropriate. Windows
   service commands are documented manual actions, never application automation.
6. The full accumulated suite is incomplete; only the exact passing selections
   and matrix above are claimed. Real browser screenshots, Cloudflare OTP,
   external reachability and Windows service operation are not verified by these
   automated tests. No critical readiness waiver or accepted-risk record was made.

READY FOR M33 MANUAL THREE-USER PILOT
