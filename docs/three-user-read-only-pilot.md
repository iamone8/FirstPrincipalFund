# M33: controlled three-user read-only pilot

Implementation readiness is not a live-pilot pass. These instructions are for a
later, explicitly authorized operator session. Implementation/tests do not create
real participants/windows, send email, change Cloudflare, or operate a tunnel.
M34, deployment and public launch are out of scope.

## Architecture and scope

Internet -> Cloudflare Access -> manually operated Cloudflare Tunnel -> Django
password -> separate TOTP -> existing role/object authorization. Django never
authenticates from Cloudflare headers or JWTs. Global `EXTERNAL_USERS_ALLOWED`
remains false. Only the exact three approved existing accounts receive the narrow
open-window exception on `portal.firstprincipalfund.co.uk`.

Founder must be the legitimate M32 Founder Admin. For this isolation pilot, A and
B must be active ordinary `Founder Member` or `Read-Only Member` profiles, without
staff/superuser flags. More privileged non-Founder roles are deliberately rejected,
not demoted automatically. Prepare accounts independently through existing local
onboarding/security workflows; never share credentials. The app rejects copied
password hashes and shared TOTP secrets. Different salted hashes cannot prove that
password text differs: the separate-password attestation remains mandatory.

Five additive models in `fund/migrations/0032_three_user_read_only_pilot.py`:

| Model/table suffix (all tables start `fund_`) | Purpose |
| --- | --- |
| ThreeUserPilotRun / threeuserpilotrun | One verification run per dedicated M33 window, pending until immutable completion |
| ThreeUserPilotParticipant / threeuserpilotparticipant | Explicit Founder/A/B user and allowance FKs, role/email/readiness snapshots |
| ThreeUserAccessReview / threeuseraccessreview | Immutable exact-three-participant Access review, no bypass, separate credentials, current evidence snapshot |
| ThreeUserPilotCheck / threeuserpilotcheck | Immutable scoped observations, attempts, timestamps, operator; unreached failed-pilot observations are not performed |
| ThreeUserPilotSignoff / threeuserpilotsignoff | One immutable passing signoff linked to the protected evidence archive |

The migration changes no existing financial schema and includes no data migration.
Foreign keys are indexed; unique references, run/window and allowance links,
run/user, run/designation, run/email and run/scope/code/attempt constraints apply.
Designation is database-constrained to Founder/A/B. Exact-three completeness is
enforced atomically by services and rechecked at approval, opening and admission.

## Local preparation, not exposure

Run from the existing project folder. Back up and review the code before applying
the additive migration to the operator installation. Do not reverse it after real
M33 evidence exists: reversal drops M33 evidence tables, not a business correction.

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
```

Privately edit the existing ignored `.env.local_online` to include:

```dotenv
feature_minimal_dashboard_v2=True
SECURITY_DEVELOPMENT_2FA_BYPASS=False
EXTERNAL_USERS_ALLOWED=False
LOCAL_ACCESS_WINDOW_MODE=True
```

Use the exact lowercase environment key. It maps to
`FEATURE_MINIMAL_DASHBOARD_V2`, default false. Preserve the legacy rollback flag
outside M33; flag off blocks M33 approval/opening/admission. An `exec -e` override
only affects that command, not serving workers. With the tunnel stopped, recreate
the web service using the persistent file and both Compose profiles:

```powershell
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml up -d --no-deps --force-recreate web
docker compose exec web python manage.py local_online_settings_check --format json
```

The profile preserves loopback bindings and runs migrations/collectstatic at
startup. Never replace an existing environment file or print `compose config`
with real secrets. No new secret or real environment file is supplied by M33.

## Operator commands

All new commands accept `--actor-email <FOUNDER_EMAIL>`. Status permits existing
read-only oversight roles; all changes require an active Founder Admin.
All changes below affect pilot/evidence/audit records only, never financial data.

| Command | Purpose and safety gates |
| --- | --- |
| create_three_user_pilot | Explicit three existing emails; validates roles/uniqueness/period/conflicts; scheduled only, never approves/opens |
| three_user_pilot_status | Read-only metadata/check catalogue; no identities invented |
| record_three_user_access_review | Existing verified evidence and three explicit attestations; before approval only; 24-hour review validity covering planned end |
| record_three_user_pilot_check | Known scope/code, actual passed/failed observation, explicit operator confirmation, lifecycle gate; never auto-passes |
| record_three_user_pilot_backup | Existing verified database/full backup, path beneath backup root, SHA-256/size/freshness/phase validation |
| run_three_user_pilot_preflight | Records machine results only; `--fail-on-error`; no risk waiver and no browser passes |
| begin_three_user_pilot_shutdown | Changes open to closing; does not stop service |
| complete_three_user_pilot_verification | Closed window plus shutdown proof/post-backup; all checks required for pass; explicit late-failure support |
| create_three_user_pilot_signoff | Explicit confirmation; finalised, passed, all checks, no historical failure, current archive checksum; idempotent single signoff |

Reuse existing approve/open/close/cancel/archive/finalise commands. Always supply
`--window <WINDOW>` and `--actor-email <FOUNDER_EMAIL>` explicitly; do not rely on
their legacy latest-window/demo-actor defaults.

```powershell
docker compose exec web python manage.py create_three_user_pilot --actor-email <FOUNDER_EMAIL> --founder <FOUNDER_EMAIL> --user-a <USER_A_EMAIL> --user-b <USER_B_EMAIL>
docker compose exec web python manage.py three_user_pilot_status --run <RUN> --actor-email <FOUNDER_EMAIL>
```

Creation defaults to a two-hour period beginning now. Optional `--start`/`--end`
accept ISO-8601 timestamps with offsets; optional `--profile` selects an existing
hosting profile. Do not prepare until the accounts and local setup are ready.

## Cloudflare and preflight

Manually configure/review Access application `First Principal Fund Portal`, exact
hostname and tunnel `fpf-local-access-window`. Confirm exactly the three identities,
no wildcard/bypass, OTP and documented session duration. Record current verified
Access evidence in the existing Local Access Windows area. No credentials/OTP/
cookies belong in evidence. The new review explicitly links the three participant
records, rather than treating a count or free-text note as an identity mapping.

```powershell
docker compose exec web python manage.py record_three_user_access_review --run <RUN> --access-evidence <ACCESS_EVIDENCE> --confirmed-by-operator --no-bypass --separate-credentials --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py record_three_user_pilot_check --run <RUN> --scope shared --check access_policy --result passed --confirmed-by-operator --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py record_three_user_pilot_check --run <RUN> --scope shared --check emergency_plan --result passed --confirmed-by-operator --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py record_three_user_pilot_backup --run <RUN> --phase pre_window --backup <BACKUP> --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py run_three_user_pilot_preflight --run <RUN> --fail-on-error --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py approve_local_access_window --window <WINDOW> --actor-email <FOUNDER_EMAIL>
```

Use existing backup/verify commands from the operations runbook. The pre-window
backup must be verified, newer than pilot creation and within 24 hours. Preflight
expires after 30 minutes and is re-evaluated at approval/opening. It checks secure
local-online settings, exact profile/Access evidence, separate confirmed TOTP,
read-only mode, Dashboard V2/static assets, applied migrations, protected storage,
no conflicts, emergency plan, backups, and no failed/critical observations.
Unconfigured critical controls are not accepted risks.

## Manual external observations

These service commands are MANUAL operator commands in elevated PowerShell where
required. The application never executes them or infers external reachability
from the Windows service/process state:

```powershell
Get-Service cloudflared
Start-Service cloudflared
```

After explicit authorization and manual tunnel start:

```powershell
docker compose exec web python manage.py open_local_access_window --window <WINDOW> --confirm-tunnel-running --actor-email <FOUNDER_EMAIL>
```

Opening only records an attestation. Test fresh external browser sessions for
Founder, A and B separately. The UI/status command lists all 97 observations:
shared perimeter, per-user password/CSRF/TOTP/logout, identity, V2 HTML/source/JSON,
profit/portfolio/contribution scope, Insights, search, own downloads and A/B
cross-user negative tests. Check all observed results individually. Example:

```powershell
docker compose exec web python manage.py record_three_user_pilot_check --run <RUN> --scope user_a --check other_statement_denied --result passed --confirmed-by-operator --actor-email <FOUNDER_EMAIL>
```

Use actual other-member IDs and query parameters in both directions; wrong IDs
that merely happen not to exist are insufficient manual proof. Attempt harmless,
invalid-payload mutation requests from contribution, ledger, governance and member
administration routes, including as Founder. Expect rejection before business
logic, not a financial transaction. Never post real funds to test this restriction.

Dashboard scope is unchanged: authorized Founder financial NAV and published
period profit; ordinary members' own closed values and visible published member
gain/loss. `Not published` is valid. There is no profit donut. Member participant
details stay absent from HTML/JSON and contribution/Insights/search are scoped.

## Read-only implementation and GET side effects

The portal middleware enforces the exact open-window identities and verified OTP.
All business POST/PUT/PATCH/DELETE methods are rejected for all three, including
Founder. Only exact existing login, TOTP-login and logout authentication POSTs
are exempt. A request-scoped SQL guard rejects business writes during render,
including nested data-changing CTEs; only append-only general audit/download
audit records are permitted. CLI/local requests are unaffected. This is application
defense in depth, not a replacement for existing role permissions or database roles.

The definitive inventory below covers the write-producing read paths identified
in the M33 route audit. Tests are methods in `fund/tests_milestone33.py`; their
names below omit the common `test_` prefix. Each dedicated test compares relevant
records or complete accounts/fund business-state fingerprints before and after
the request. The PDF test also compares files and asserts the generator was not
called. This is not a claim about every future route or arbitrary SQL: the guard
also fails closed if a newly reached read path attempts a business write.

| Route/view/service | Prior side effect | M33 external behavior | Normal non-M33 behavior | Regression test |
| --- | --- | --- | --- | --- |
| Authenticated base context; `user_settings`, `/modules/settings/` | Lazy `UserPreference` creation | Existing preference or unsaved defaults, including HEAD | Existing lazy creation retained | `missing_preferences_get_and_head_do_not_create_records` |
| `my_member_account`, `/member-accounts/me/` | Missing `MemberAccount` creation via summary service | Existing account redirect or not-prepared empty view | Existing summary/account preparation retained | `missing_member_account_safe_empty_read_without_creation` |
| `monthly_close_checklist`, `/monthly-close/<id>/checklist/` | Checklist creation/refresh and associated calculations | Existing checklist only or not-prepared empty view | Existing permission-controlled refresh retained | `month_close_get_does_not_refresh_or_create_checklist` |
| `reporting_checklist_detail`, `reporting_checklist_complete`; `create_year_end_checklist` | Missing year-end checklist plus creation decision/audit | Existing checklist or unsaved defaults; no creation event | Existing get-or-create and creation event retained | `year_end_get_does_not_create_checklist_or_decisions` |
| `integrity_dashboard`, `integrity_check_list` | Seed/update integrity definitions on viewing | Read existing definitions; no seed/refresh | Existing definition preparation retained | `integrity_get_does_not_seed_or_update_definitions` |
| Policy getters for loan/loan-risk, withdrawal, distribution, membership and investment | Lazy policy initialization, sometimes creation audit | Existing policy or unsaved default; no initialization event | Existing initialization retained | `policy_get_pages_use_unsaved_defaults_without_business_writes` |
| `get_active_investment_risk_policy` | Create/activate default risk policy and audit | Unsaved fallback when absent; no approved record created | Existing default activation retained | `policy_get_pages_use_unsaved_defaults_without_business_writes` |
| Notification, export, integrity, remediation and simulation policy getters | Lazy policy initialization | Existing policy or unsaved default | Existing initialization retained | `policy_get_pages_use_unsaved_defaults_without_business_writes` |
| Statement detail -> loan-summary policy getter | Create missing loan policy | Existing/unsaved policy only | Existing loan policy initialization retained | `statement_context_without_loan_policy_is_read_only` |
| `_serve_statement_pdf` when file is absent | Generate/persist draft statement PDF for authorized staff | 403 before generator; existing authorized PDFs still download | Existing permission-controlled generation retained | `missing_statement_pdf_cannot_be_generated_by_external_get`; `statement_profile_ledger_and_protected_download_isolation` |
| `governance_scenario_seed`, `/governance/scenarios/seed/` | Seed scenario templates | Safe redirect to existing list; no seed | Existing seeding retained | `get_action_branches_neither_seed_scenarios_nor_generate_loan_schedule` |
| `loan_account_generate_schedule`, `/loans/accounts/<id>/generate-schedule/` | Generate repayment schedule | Safe redirect to account; no generation | Existing authorized generation retained | `get_action_branches_neither_seed_scenarios_nor_generate_loan_schedule` |
| `protected_export_pack_download` | Change downloaded status, actor/time and decision | Existing file plus append-only AuditLog; no status/decision update | Existing download bookkeeping retained | `existing_protected_archive_gets_only_append_audit_not_status_changes` |
| `protected_simulation_archive_download`, `protected_staging_artifact_download` | Change completed to downloaded, record actor/time | Existing file plus append-only AuditLog; no state change | Existing download bookkeeping retained | `existing_protected_archive_gets_only_append_audit_not_status_changes` |
| `protected_staging_readiness_archive_download`, `protected_blocker_closure_archive_download`, `protected_staging_deployment_archive_download` | Append module workflow download decisions | Existing file and general AuditLog only; no module decision | Existing workflow decision and audit retained | `existing_protected_archive_gets_only_append_audit_not_status_changes` |

`external_founder_read_route_matrix_no_business_writes` additionally requests every
Founder-allowed 200 route in the permission matrix and compares all accounts/fund
model data except the two explicitly permitted append-only audit tables.

Business/domain writes are frozen, not every persistence operation. The SQL guard
permits INSERT into `fund_auditlog` and `fund_localaccesswindowdecision` for existing
read/download auditing; it does not permit updating/deleting those records. M31/M33
protected window archive downloads retain this append-only audit/decision behavior,
without modifying window or accounting state. The lower-level guard test is
`read_query_guard_denies_inserts_updates_deletes_but_allows_audit`.

Security policy and confirmed TOTP must already exist before admission. Exact
login/TOTP-login/logout endpoints and session middleware retain legitimate security
writes: login attempts, lockout state, last login, OTP last-used and sessions.
`founder_password_csrf_totp_logout`, `user_a_password_csrf_totp_logout` and
`user_b_password_csrf_totp_logout` cover these exceptions independently. This is
therefore **business-read-only**, not a claim of zero database writes. No email
workflow is introduced. Local CLI and requests outside the M33 portal gate do not
enter this request-scoped guard.

## Failure, shutdown, archive and signoff

Any observed disclosure, auth bypass or successful business mutation is a critical
failure. Record failed, not passed. The app moves open to closing and gates further
portal access. Manual tunnel shutdown remains necessary. Unreached checks must not
be marked passed to finish paperwork.

```powershell
docker compose exec web python manage.py begin_three_user_pilot_shutdown --run <RUN> --actor-email <FOUNDER_EMAIL>
Stop-Service cloudflared
```

If failure already moved the window to closing, skip the begin command. The stop
command is manual and may require elevation. Now make a fresh external request:
Django must not be reachable. A cached page or FPF closed-window response is not
proof of tunnel shutdown.

```powershell
docker compose exec web python manage.py record_three_user_pilot_check --run <RUN> --scope shared --check tunnel_stopped --result passed --confirmed-by-operator --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py record_three_user_pilot_check --run <RUN> --scope shared --check external_unreachable --result passed --confirmed-by-operator --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py record_three_user_pilot_backup --run <RUN> --phase post_window --backup <BACKUP> --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py record_three_user_pilot_check --run <RUN> --scope shared --check incidents_reviewed --result passed --confirmed-by-operator --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py close_local_access_window --window <WINDOW> --confirm-tunnel-stopped --incidents-reviewed --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py complete_three_user_pilot_verification --run <RUN> --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py generate_local_access_window_archive --window <WINDOW> --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py finalise_local_access_window --window <WINDOW> --actor-email <FOUNDER_EMAIL>
docker compose exec web python manage.py create_three_user_pilot_signoff --run <RUN> --confirmed-by-operator --actor-email <FOUNDER_EMAIL>
```

The post-backup must be new and verified after the recorded successful tunnel stop;
resolve incidents before closure. If shutdown happened before recording a real live
failure, complete with `--failed-scope user_a --failed-check <ACTUAL_FAILED_CHECK>
--confirmed-by-operator` instead. This appends a current-time failure, never a
backdated pass. Failed shutdown observations may receive a later appended retry;
the original failure still prevents passing signoff. Failed pilots can archive
and finalise, then retry with a fresh window. Cancel a never-opened window using
the existing cancellation command with an explicit reason.

Archives are stored beneath
`MEDIA_ROOT/protected/local_access_windows/` and available only through protected
`/local-access-windows/archives/<id>/download/`. Exact files: `README.txt`,
`manifest.json`, `verification.json`. Fixed metadata uses internal user references,
roles, results/timestamps, backup IDs/statuses, preflight and completion metadata.
No environment files, passwords/OTP/TOTP secrets, tokens, raw files/backups/member
documents/statements or nested archives are copied. A new post-completion archive
with matching protected path/checksum is required for finalisation/signoff.

## Screens and validation

- `/local-access-windows/three-user-pilots/`
- `/local-access-windows/three-user-pilots/<id>/`
- `/local-access-windows/three-user-pilots/runbook/`

Founder manages locally. Treasurer/Secretary/Auditor have read-only oversight;
ordinary members/applicants are denied. Search and parent navigation use existing
permissions. New Django admin records are read-only; use controlled services.

```powershell
docker compose exec -e USE_SQLITE_FOR_TESTS=False web python manage.py test fund.tests_milestone33 --keepdb --noinput
docker compose exec -e USE_SQLITE_FOR_TESTS=True web python manage.py test fund.tests_milestone33 --keepdb --noinput
```

These fixtures run only in Django test databases/temporary directories. Never run
seed/demo commands on the operator database. See the dated M33 validation report
for combined regressions, reversible-schema verification, route rollback evidence,
known limitations and implementation verdict. Manual Cloudflare/browser/service
observations are still required; automated tests never populate real observations.
