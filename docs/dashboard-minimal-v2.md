# Minimal Dashboard V2

UI review checkpoint after M32, before M33. No migration, financial workflow,
authentication change, access window, tunnel action or operator seed is required.

## Flag and rollout

`feature_minimal_dashboard_v2=False` is the default environment setting. Django
exposes it as `FEATURE_MINIMAL_DASHBOARD_V2`. This reuses the existing `env_bool`
configuration pattern; there was no general feature-flag framework. The original
dashboard view path and template remain intact when the flag is off.

Direct local development, PowerShell:

```powershell
$env:feature_minimal_dashboard_v2="True"
python manage.py runserver
```

For the **existing local-online Compose profile**, preserve both Compose files
and its ignored environment file. Only after local visual review, enable with:

```powershell
$env:feature_minimal_dashboard_v2="True"
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml up -d --no-deps --force-recreate web
```

Open `/dashboard/` through the existing authorized login flow. This does not
authorize external access or bypass M31/M32. The local-online startup already
runs `collectstatic`; use the existing collectstatic process for other profiles.
Do not replace the local-online profile with the development profile for review.

Rollback immediately by setting the flag to `False` and repeating the same
profile-preserving recreate command. Direct runserver users restart the process.
No database rollback is involved. Future staging/production can use the same
environment flag only after acceptance and their normal static/process rollout.
No production deployment is performed by this change.

## Read-only contract

`fund/dashboard.py` is a presentation/query layer. It does not call account
creation/refresh helpers, performance calculation/publishing services, or any
posting workflow. Values remain `Decimal` until serialized. Base amounts always
use `Fund.base_currency`, never a member's payment-currency preference. Django
locale-aware number formatting supplies grouping and two money decimals.

| Display | Authoritative source and scope |
| --- | --- |
| Portfolio Value, financial staff | Existing `calculate_current_nav(fund)` service, including its existing ledger and approved investment treatment. Current estimate, not necessarily the last chart point. |
| My Portfolio Value, other profiles | The user's own latest `MemberMonthlySnapshot.closing_value` whose valuation is closed. The heading, basis and date distinguish this holding value from whole-fund NAV. No account is created on read. |
| NAV chart | Closed `MonthlyValuation.closing_nav` for financial staff; own closed snapshot values for other profiles. Current calendar month plus previous 11, through today. Missing valuations are null gaps, never zero or synthetic prices. |
| 1Y movement | Latest eligible closed value versus exactly the same month one year earlier; absolute difference and percentage relative to a strictly positive prior value, using Decimal and existing quantizers. Explicitly labelled as closed-value movement including cash flows, not investment return. Missing year/zero or negative base produces no invented percentage. No stale comparison outside the displayed window. |
| Total Profits | Latest published `PortfolioPerformancePeriod.total_return_amount` for financial staff, labelled Fund published result. Other profiles receive only their own published, member-visible `MemberPerformanceSummary.estimated_member_gain_loss`, labelled Your published result. Dates, basis and non-lifetime scope are explicit. Missing member publication is unavailable even when a whole-fund publication exists. Overlapping periods are never summed. |
| Participant allocation | Latest closed `MemberMonthlySnapshot.closing_value` and `closing_units` over that same valuation's `closing_units`. Snapshot values are not refreshed from today's accounts. At most six largest allocations, with View all linking to existing member accounts. |
| Aggregate allocation | Latest closed fund NAV and total units; no individual names, identifiers, values or percentages. |
| Investment | Contribution activity, not securities. Canonical `LedgerTransaction.TransactionType.CONTRIBUTION`, POSTED, INFLOW, no `reversal_of`; sum `base_amount` by transaction calendar month. Reversed originals, correction outflows, drafts, other types/funds and future dates are excluded. Zero months mean no qualifying transactions, not fabricated returns. |

The investment window is current month-to-date plus the previous 11 calendar
months. This is **remaining posted contribution inflow history**, not a net
cashflow/reversal-date report. The immutable ledger remains the detailed source.
Old contributions outside the window do not suppress the window's empty state.

## Permissions and insights

Participant visibility reuses `can_view_all_financials`: Founder Admin, Treasurer
and Auditor. The same existing helper scopes fund-level vs own financial data.
Restricted participant rows are never queried or placed in HTML, JSON or JS.
There is no new endpoint or client-side authorization. Existing direct-route
protection and profile requirements remain unchanged.

`can_create_transactions` alone enables Record contribution, linking to the
existing `/ledger/new/?transaction_type=contribution` draft workflow. Auditors
receive no mutation CTA. This page itself has no POST handler or financial action.

Insights reuse own pending/overdue document acknowledgement records, own earliest
outstanding contribution schedule, own latest published statement, latest closed
valuation, and `visible_governance_documents_for_user`. Links use the existing
route helpers. No document body, private evidence or other member's statement
is embedded. Header roles show the actual profile role, not the global role count.

## Presentation and accessibility

Five restrained panels replace the long operational tile grid in v2 only.
No M2 models, services or historical template content are removed. The sidebar,
FPFund logo, search, Home behavior, login video and theme settings are untouched.

The existing bundled ApexCharts draws a purple closed-value chart and a green
contribution sparkline. Browser numeric conversion is only for plot coordinates;
financial values and exact tooltip text come from Django. Straight lines avoid
suggesting intra-month market prices. No animations or external APIs are added.

Exact values are available in native keyboard-expandable tables, with focusable
month rows as a non-pointer alternative to hover tooltips. Accessible headings,
visible focus outlines and explicit Increase/Decrease/Gain/Loss labels avoid
color-only meaning. The main chart is withheld when fewer than two observations
exist. Values and empty states work without JS. No decorative radial allocation
is manufactured for profit data.

Desktop has a two-to-one upper split and three lower columns. Below 1200px,
lower cards reflow to two columns; below 768px, all stack. Under 360px, plot axes
are reduced, but financial values and text alternatives remain. Long values and
names wrap. Light, Dark and System use existing theme attributes.

Server query failures discard the partial context and show one generic
`Data temporarily unavailable` message; exception details are not exposed.
A total database outage can still affect the shared base context processor;
this is not a replacement for the application's existing error handling.

## Validation commands

No seed command is added. All new data fixtures are test-database-only.

```powershell
docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py makemigrations --check --dry-run
docker compose exec -T web python manage.py test fund.tests_dashboard_v2 --keepdb --noinput
docker compose exec -T -e feature_minimal_dashboard_v2=True web python manage.py test fund.tests_milestone32 fund.tests_ensure_founder_admin --keepdb --noinput
```

Older M2/M5/M16 UI fixtures assume the development 2FA setting. Scope that setting
**only to their test process**, not the running web service:

```powershell
docker compose exec -T -e SECURITY_DEVELOPMENT_2FA_BYPASS=True -e LOCAL_ACCESS_WINDOW_MODE=False web python manage.py test fund.tests_milestone2 fund.tests_milestone5 fund.tests_milestone16 --keepdb --noinput
docker compose exec -T -e USE_SQLITE_FOR_TESTS=True -e feature_minimal_dashboard_v2=True web python manage.py test fund.tests_dashboard_v2 fund.tests_milestone32 fund.tests_ensure_founder_admin --keepdb --noinput
```

Security regressions use their own secure overrides and real test TOTP devices.
The PostgreSQL test database and SQLite in-memory test database are isolated from
operator records. There is no requirement to run the full accumulated suite.
Dashboard route permissions did not change. The continuation review additionally
ran the full route matrix in a portless development one-off with v2 enabled and
transaction rollback: **504/504 passed**. Do not run its legacy fixtures under the
local-online gate: simulated external requests correctly receive 503 without a window.

## Manual visual acceptance

- Enable only for local review, then verify the existing authenticated dashboard.
- Check desktop 1440px, tablet 1024px/768px, mobile 390px and narrow mobile 320px.
- Verify the upper/lower hierarchy, numbers, wrapping, no overlap or horizontal overflow.
- Check Light, Dark and System, including system theme switching.
- Tab through header actions, View all links and data-table summaries; open tables
  with Enter and read/focus each month's exact value. Hover chart points.
- Confirm missing-month gaps, one-point/empty charts, zero, positive, negative and
  large values using only isolated test data, never operator seeds.
- As a member, inspect page source: no other participant rows or internal links.
  As Auditor, confirm visible financial summaries and no Record contribution CTA.
- Verify insights navigate to permitted existing pages, and rollback restores the
  legacy M2 panels. Verify `/ledger/` and `/phase1/` regression behavior unchanged.

Optional HTML previews can be rendered by
`test_optional_isolated_visual_preview` with `FPF_DASHBOARD_PREVIEW_DIR` set in
the **test process**. `FPF_DASHBOARD_PREVIEW_STATIC_URL` can point at a local static
asset directory for file-based review. These are static fixture previews, not
authenticated application sessions. Their navigation requires the actual app.

## Safety boundary

No accounting service/formula, permission model, financial record, M31/M32 code,
Cloudflare configuration, authentication/security behavior, migration, new pilot
user, tunnel start, access-window change, production deployment or M33 feature is
part of this checkpoint. Only dashboard-specific read-side presentation arithmetic
and the default-off UI configuration are added.

## Changed files

- `fund/dashboard.py`: read-only dashboard context, explicit fund/member scope.
- `fund/views.py`: feature-gated dispatch only; legacy dashboard body untouched.
- `templates/fund/dashboard_v2.html`: new five-panel layout and accessible text alternatives.
- `static/fund/css/dashboard-v2.css`: scoped responsive and theme styling.
- `static/fund/js/dashboard-v2.js`: adapter for existing local ApexCharts.
- `fund/tests_dashboard_v2.py`: 21 isolated tests, including optional HTML fixture export.
- `fund/tests_dashboard_v2_js.cjs`: six dependency-free chart adapter tests.
- `first_principal_fund/settings.py`: default-off environment flag.
- `docker-compose.yml`: pass through the presentation flag only.
- `.env.example`: documented default-off flag.
- `README.md`: link to this checkpoint and rollout instructions.
- `docs/dashboard-minimal-v2.md`: data contract, acceptance checklist and validation record.

## Validation record: 2026-10-05

| Check | Completed result |
| --- | --- |
| Dashboard tests, final scoped labels | PostgreSQL 21 discovered, 21 passed, 0 failed, 0 skipped |
| Dashboard + M31 + M32 + Founder Admin | PostgreSQL 62 discovered, 62 passed, 0 failed, 0 skipped; v2 enabled |
| Accounting / monthly close / performance | PostgreSQL 39 discovered, 39 passed, 0 failed, 0 skipped |
| Dashboard + nine direct M25a UI regressions | PostgreSQL 30 discovered, 30 passed; includes ledger, phase1 deprecation, search, branding and theme |
| Dashboard + M31 + M32 + Founder Admin | SQLite 62 discovered, 62 passed, 0 failed, 0 skipped; test migrations and system checks completed |
| Explicit Django check and migration drift | PostgreSQL and SQLite configurations: no issues, no changes detected |
| Route permission matrix | 504/504 passed with v2 ON; all accounts/fund model fingerprints identical after rollback |
| JavaScript | `node --check static/fund/js/dashboard-v2.js` and `node --test fund/tests_dashboard_v2_js.cjs`: 6/6 passed |
| Visual screenshots | Unavailable: browser connection failed again on continuation. No snapshots claimed as passed. |

The 62-test sets include all 32 M32 tests, six M31 tests and three Founder Admin
tests. The final 21-test PostgreSQL run additionally verifies the continuation's
explicit member/fund headings and absence of fund profit in member HTML. These
last changes were wording and assertions only; SQLite's completed 62-test result
is reused, rather than repeating its full migration setup.

SQLite commands used:

```powershell
docker compose exec -T -e USE_SQLITE_FOR_TESTS=True -e feature_minimal_dashboard_v2=True web timeout 180 python manage.py test fund.tests_dashboard_v2 fund.tests_milestone31 fund.tests_milestone32 fund.tests_ensure_founder_admin --keepdb --noinput
docker compose exec -T -e DATABASE_URL=sqlite:///:memory: web python manage.py check
docker compose exec -T -e DATABASE_URL=sqlite:///:memory: web python manage.py makemigrations --check --dry-run
```

The first legacy 93-test batch had four 2FA-redirect expectation failures under the
local-online settings. Those affected M2/M5/M16 tests then passed in the separate
39-test development-fixture run. No security code was changed to make them pass.
An optional 68-test batch including the older M25a seed/route command did not
complete within its 300-second bound: **INCOMPLETE, NOT PASSED**. Its last
meaningful position was `test_milestone25a_commands_and_route_matrix`; the matrix
reported 7/504 under the closed local-online gate. Nine direct M25a UI tests were
subsequently verified separately. The approved rollback-safe 504/504 run supersedes
that unsuccessful matrix attempt. No full accumulated 383+ suite was attempted.
`docker compose top web` confirmed no stale test processes, only Gunicorn workers.

### Rollback-safe matrix method used

A one-off `docker compose run --rm --no-deps -T` container, with no published ports,
used `first_principal_fund.settings_dev`, `DJANGO_DEBUG=True`,
`LOCAL_ACCESS_WINDOW_MODE=False`, `SECURITY_DEVELOPMENT_2FA_BYPASS=True` and
`feature_minimal_dashboard_v2=True`. The command was piped into
`timeout 180 python manage.py shell`, not run in the serving web process.

The wrapper fingerprinted every accounts/fund model's ordered field values,
called `route_permission_check --fail-on-error` with the existing Founder actor
inside `transaction.atomic()`, and unconditionally called
`transaction.set_rollback(True)` in `finally`. It then compared all fingerprints.
The existing force-login fixtures and audit records were rolled back. No model
contents were retained or changed. PostgreSQL sequence counters can advance
during rolled-back inserts; no financial or account records were changed.
The one-off was removed automatically. Running service configuration, passwords,
TOTP, access windows and Cloudflare were not changed.

### Static visual review artifacts

Test-only HTML previews were generated for Light, Dark and member views under
the local Codex visualization folder, `dashboard-v2-preview/`. They reference the
project's local static assets and contain synthetic test fixtures only. They are
not proof of browser rendering or screenshots; use the manual checklist above.
No production/operator seeds or test users were retained.

### Explicit flag proof

`DashboardLegacyFlagTests` verifies OFF selects `fund/dashboard.html`, retains M2
Status, and never calls the new service. The v2 template test verifies ON selects
`fund/dashboard_v2.html`, displays the five panels and required header, and omits
both M2 panels. Member tests additionally verify My Portfolio Value, Your published
result, own gain/loss only, and unavailable profit when no authorized member
publication exists. Enable/rollback instructions above require no migration.
