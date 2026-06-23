# Operational Polish And Acceptance Testing

Milestone 24 adds Phase 2 operational polish for the First Principal Fund pilot. It covers local branding, a fixed ledger route, deprecated Phase 1 navigation, acceptance packs, clean pilot dataset tooling, route permission checks, and runbook links.

Milestone 25(a) adds UI/UX refinement on top of that accepted foundation: login page polish, local login background video, clickable metrics, functional permission-aware search, per-user theme settings, permission-aware navigation cleanup, and dashboard data fixes.

It does not add new financial modules, automated repairs, destructive cleanup, source-data mutation, tax advice, investment advice, payment APIs, Open Banking, Direct Debit, production deployment changes, or real production deployment. Milestone 25(b) local Production Simulation and Local Pilot Sign-Off Pack guidance now lives in `docs/production-simulation-and-local-pilot-signoff.md`.

## Branding

The app uses local static assets only:

```text
static/images/brand/fpf_logo.png
static/images/brand/favicon-512.png
static/videos/login_background.mp4
```

The logo is used in the sidebar and authentication screens. The favicon is referenced by the base layout and authentication templates.

The sidebar background is `#7D77F5`. The active/current sidebar item uses a white background for contrast and a clear current-page state.

The login page uses the local MP4 as a fixed full-page muted, autoplaying, looping, `playsinline` background video behind the login card. The authentication panel visibly uses `#7D77F5`, the overlay keeps the form readable, and reduced-motion preferences hide the video.

The login video has no controls, uses `controlsList="nodownload noremoteplayback"`, `disablePictureInPicture`, `pointer-events: none`, and login-page context-menu suppression to prevent ordinary right-click/download UI. This is not cryptographic protection: a browser-served static video cannot be made impossible to download by a determined user with developer tools or network access.

## Milestone 25(a) UI Flow

Main routes:

- Dashboard: `/dashboard/`
- Search: `/search/`
- Settings: `/modules/settings/`
- Login: `/accounts/login/`

UI rules:

- Header search submits to `/search/` and only returns records visible to the current user.
- Ordinary members see member-safe navigation and member-facing metric destinations.
- Staff/internal module links, cards, search results, and action buttons are hidden where the user cannot access them.
- Direct URL protection remains server-side; the UI hiding is an ergonomics layer only.
- Representative metric cards use the `fpf-metric-card` pattern and link to source pages such as `/contributions/`, `/member-accounts/`, or member-scoped equivalents.
- The dashboard NAV chart uses closed `MonthlyValuation` records. No placeholder chart data is shown.
- `/modules/settings/` persists `Light`, `Dark`, or `System` theme in `accounts.UserPreference`.
- Authenticated internal pages show a floating Home button to `/dashboard/`.

## Ledger Regression

The `/ledger/` register must render fund-level transactions where `member` is empty. The template now checks whether a transaction has a member before reading member profile fields, and the Milestone 24 tests include a regression case for that route.

## Phase 1 Deprecation

The old `/phase1/` page and sidebar link are obsolete. Phase 1 readiness has been superseded by:

- Data Quality and Integrity Center: `/integrity/`
- Integrity Remediation Center: `/remediation/`
- Operational Sign-Off: `/remediation/signoff/`
- Pre-Live Readiness Gate command: `run_pre_live_readiness_gate`
- Operations runbooks: `/operations/runbooks/`
- Acceptance Center: `/acceptance/`

Legacy `/phase1/` routes return HTTP 410 so stale bookmarks fail clearly instead of silently showing obsolete workflows.

## Acceptance Center

Acceptance packs are role-based local pilot checklists. They record manual test cases, evidence, status changes, runs, decisions, audit logs, and notification events.

Main routes:

- `/acceptance/`
- `/acceptance/packs/`
- `/acceptance/packs/new/`
- `/acceptance/runs/`
- `/acceptance/reports/`
- `/acceptance/policy/`

Founder Admin, Treasurer, Secretary, and Auditor can view acceptance pages. Founder Admin, Treasurer, and Secretary can manage acceptance cases. Auditor remains read-only. Ordinary members and applicants cannot access the internal Acceptance Center.

## Commands

Run migrations:

```powershell
docker compose exec web python manage.py migrate
```

Seed all Milestone 24 demo data:

```powershell
docker compose exec web python manage.py seed_milestone24_demo
```

Seed acceptance packs only:

```powershell
docker compose exec web python manage.py seed_acceptance_packs
```

Preview clean pilot dataset changes without writing data:

```powershell
docker compose exec web python manage.py seed_clean_pilot_dataset --dry-run
```

Seed the local clean pilot dataset:

```powershell
docker compose exec web python manage.py seed_clean_pilot_dataset --fund "First Principal Fund"
```

Run route permission checks:

```powershell
docker compose exec web python manage.py route_permission_check --fail-on-error
docker compose exec web python manage.py route_permission_check --format json --export-csv
```

Show acceptance status:

```powershell
docker compose exec web python manage.py acceptance_status
```

Seed Milestone 25(a) UI polish demo records and run UI status checks:

```powershell
docker compose exec web python manage.py seed_milestone25a_demo
docker compose exec web python manage.py ui_polish_status
```

## Clean Pilot Dataset Rules

The clean pilot dataset command is for local/demo pilot preparation. It is idempotent and explicit.

It may create or update:

- Fund and currency seed records.
- Pilot roles and users.
- Member profiles and member accounts.
- Optional demo records when a documented flag is used.
- Acceptance packs and route permission check runs.

It must not delete or rewrite:

- Posted ledger transactions.
- Closed monthly valuations.
- Published statements.
- Governance records.
- Audit logs.
- Integrity issues.
- Remediation plans or sign-off records.
- Protected evidence files.

Use `--dry-run` before running a real seed. Do not use the command as a production data migration or cleanup tool.

## Manual Acceptance Workflow

1. Log in as `founder.admin@firstprincipalfund.local`.
2. Open `/acceptance/`.
3. Open `/acceptance/packs/`.
4. Start a pack and open a test case.
5. Mark the case passed, failed, blocked, or skipped.
6. Upload evidence for a case.
7. Verify or reject evidence.
8. Run `route_permission_check --fail-on-error`.
9. Open `/acceptance/reports/` and export the acceptance status view.
10. Confirm `/phase1/` returns HTTP 410.

## Manual Milestone 25(a) Workflow

1. Open `/accounts/login/` and confirm the local background video, readable login card, and absence of public-registration copy.
2. Log in as Founder Admin and open `/dashboard/`.
3. Click representative dashboard metric cards and confirm they navigate to permitted source pages.
4. Search for a member or reference from the navbar and `/search/`.
5. Log in as Founder Member and confirm staff-only navigation, cards, and search results are absent.
6. Open `/modules/settings/`, switch theme between Light, Dark, and System, then revisit `/dashboard/`.
7. Open `/ledger/` and confirm it renders.
8. Open `/phase1/` and confirm HTTP 410.

## Acceptance Meaning

Acceptance sign-off means local operational readiness evidence was recorded. It is not legal, tax, investment, regulatory, or accounting advice. It does not prove that financial treatment is correct.

Issues found during acceptance should be fixed through the owning module's controlled workflow. The acceptance layer must not silently repair source records.

## Test Commands

Docker/PostgreSQL:

```powershell
docker compose exec web python manage.py test fund.tests_milestone24
docker compose exec web python manage.py test fund.tests_milestone25a
docker compose exec web python manage.py test
```

SQLite smoke-test:

```powershell
$env:DATABASE_URL = "sqlite:///db.sqlite3"
$env:USE_SQLITE_FOR_TESTS = "True"
python manage.py check
python manage.py test fund.tests_milestone24
python manage.py test fund.tests_milestone25a
```

## Limitations

- Acceptance packs are local/manual workflow evidence, not automated browser tests.
- The login background video is a local static asset and is not externally hosted.
- Dark theme is an application-level NobleUI-compatible override, not a complete redesign of every vendor component.
- Search is intentionally conservative and permission-aware; it is not a full-text search engine.
- No real payment provider, bank integration, Open Banking, Direct Debit, SMTP provider, tax engine, legal workflow, or investment advice is introduced.
- Route checks verify expected HTTP behavior and guard against server errors; they do not replace a full penetration test.
- The legacy Phase 1 command set still exists for historical maintenance, but the active UI is the Phase 2 acceptance/remediation workflow.
- Production Simulation and Local Pilot Sign-Off Pack now live in `docs/production-simulation-and-local-pilot-signoff.md`.
