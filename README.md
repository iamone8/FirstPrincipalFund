# First Principal Fund

## M33 Three-User Read-Only Pilot

M33 extends the existing Local Access Windows area with controlled three-user
preparation, external read-only admission, per-user observations and protected
signoff evidence. It does not create/open a real pilot or operate Cloudflare.
See the [operator runbook](docs/three-user-read-only-pilot.md) and
[validation report](docs/milestone33-validation-2026-10-05.md). Dashboard V2 must
be enabled for M33; local legacy rollback remains available.

## Dashboard V2 Review Checkpoint

The optional minimal dashboard is controlled by `feature_minimal_dashboard_v2`
(default `False`). The original dashboard remains the default. See
[Dashboard v2](docs/dashboard-minimal-v2.md) for data sources, permissions,
isolated test commands, visual acceptance, and safe enable/rollback instructions.
This presentation-only checkpoint does not implement Milestone 33 or open an access window.

Milestone 1 through Milestone 29 foundation for a private founder-led savings club portal. The app now includes the Django/NobleUI shell, immutable ledger, member account, unit transaction, audit log primitives, monthly contribution scheduling workflows, bank CSV import/reconciliation foundation, monthly valuation/month-close foundation, member monthly statement/PDF workflow, withdrawal request logging/approval foundation, controlled withdrawal execution/unit redemption/payment evidence workflow, governance/document evidence foundation, invite-only member onboarding foundation, security hardening with real TOTP 2FA, backup/export/disaster-recovery readiness, final Phase 1 live-pilot readiness tooling, manual investment tracking foundation, investment risk controls, portfolio performance reporting, notification/email workflow foundation, manual/off-system loan module foundation, loan arrears/guarantor exposure/restructure/write-off control foundation, member distribution/profit allocation recording foundation, tax-supporting accountant/auditor/member export pack foundation, a read-only Data Quality and Integrity Center, an Integrity Remediation and Operational Sign-Off Center, the Phase 2 operational polish/acceptance testing layer, Milestone 25(a) UI/UX refinement, Milestone 25(b) local production simulation/sign-off pack, Milestone 26 production deployment hardening readiness, Milestone 27 local staging deployment dry run/GitHub source handoff readiness, Milestone 28 staging readiness blocker resolution/clean source handoff pack, and Milestone 29 critical readiness blocker closure with internal staging go/no-go approval.

## Milestone Scope

Implemented:

- Django project `first_principal_fund`
- Apps: `accounts` and `fund`
- Database selection through `DATABASE_URL`
- Quick local SQLite smoke-test setup
- Docker Compose PostgreSQL setup for the main development path
- NobleUI assets copied into `static/nobleui`
- NobleUI base layout, branded sidebar/navbar, footer, login, logout, password reset, and real TOTP 2FA pages
- Local First Principal Fund logo and favicon assets in Django static files
- Custom email-login user model
- Role and member profile model
- Fund model with default name `First Principal Fund`
- Currency model with GBP default and USD available
- Dashboard shell with placeholder cards and module placeholders
- Seed command for demo fund, currencies, roles, and three founder users
- Member accounts linked to profiles and funds
- Immutable ledger transactions with draft, posted, and reversed states
- Unit/share accounting for posted contributions
- Audit logs for ledger, unit, and member account actions
- Service-layer accounting functions for posting, reversal, NAV, and unit issuance
- NobleUI ledger, member account, and audit log pages
- Monthly contribution schedules for active members
- Admin/Treasurer schedule generation and payment recording workflows
- Partial, paid, missed, waived, cancelled, and overpaid contribution status tracking
- Member-facing contribution history and current-month status pages
- Basic contribution reports with CSV export
- Bank account model with masked account details
- Bank CSV upload, manual column mapping, preview, duplicate detection, and import
- Bank statement line matching to posted ledger transactions
- Bank-line-driven contribution payment creation through existing ledger and contribution services
- Monthly reconciliation records with difference calculation, lock/unlock, discrepancy, and override audit flows
- Basic bank statement and reconciliation CSV reports
- Monthly valuation records with NAV, unit movement, and official unit price calculations
- Member monthly snapshots for future statements
- Month-close checklist with contribution, bank, reconciliation, ledger, audit, and snapshot checks
- Founder Admin close, override, reopen, and cancellation flows with audit logs
- Monthly close CSV reports
- Member monthly statements generated only from closed valuations and member snapshots
- Statement PDF generation, publication, member-only downloads, voiding, regeneration, audit logs, and basic CSV statement reports
- Withdrawal policy settings
- Withdrawal request records based only on closed monthly valuations and member monthly snapshots
- Withdrawal estimate, submit, review, request-info, approve, reject, cancel, expire, and payout-pending placeholder workflows
- Immutable withdrawal decision records and audit logs
- Member-only withdrawal request views and staff withdrawal request reports
- Controlled withdrawal execution records for approved/payout-pending withdrawal requests
- Final withdrawal calculation from closed valuation/snapshot data unless governance-approved manual basis is used
- Unit redemption, withdrawal ledger posting, payment evidence upload/verification, completion, cancellation, and reversal-safe correction workflow
- Immutable withdrawal execution decision timeline and protected payment evidence downloads
- Withdrawal execution policy settings, reports, demo seed command, and read-only reconciliation command
- Investment policy settings, assets, draft/review/approval/posting workflow, holdings, valuations, monthly investment snapshots, protected evidence downloads, reports, demo seed command, and read-only reconciliation command
- Investment purchases/sales/income/fees are recorded manually/off-system and posted through immutable ledger services only after explicit review/approval/posting
- Approved investment valuations affect holdings and future NAV/monthly close values without rewriting closed valuations or published statements
- Governance document versioning with file hashes, visibility, approval, current/superseded status, and audit logs
- Member acknowledgement requirements with timestamped acknowledgement text, waiver, overdue marking, and member-only completion
- Governance decisions, meeting records, scenario tests, scenario templates, and governance CSV reports
- Invite-only member invitations with secure unique tokens, expiry, cancellation, and placeholder send/copy-link workflow
- Membership applications with applicant-only status views, Founder Admin approval/rejection, immutable application decisions, and audit logs
- Approved application conversion to user/profile/member account without creating financial transactions
- Onboarding checklists with required governance acknowledgement assignment, readiness checks, completion, and CSV reports
- Membership policy settings for invitation expiry, source-of-funds, required acknowledgements, role defaults, and Phase 1 share limits
- Real TOTP 2FA setup, confirmation, login verification, status, disable, and Founder Admin reset with audit logs
- Security policy settings for privileged-role 2FA, session timeout, login lockout, password policy, media protection, and production warnings
- Login attempt tracking, account/email lockout, manual unlock command, and security status command
- Protected download routes for statement PDFs, governance document files, and bank import CSV files
- Applicant dashboard blocking and security audit logs for login, logout, password reset, 2FA, policy, lockout, and sensitive download events
- Backup records, restore test records, and protected data export records
- Database, media, and full backup service-layer functions with checksums and audit logs
- Protected operations pages for backups, restore tests, exports, status, and backup policy
- Operations management commands for backup, verification, export, cleanup, status, and demo seeding
- Production environment example, production Compose template, and disaster recovery documentation
- Phase 1 readiness checks, pilot runbook steps, pilot issue tracking, and reset run records
- Safe live-pilot preparation dry-run and conservative confirmed reset foundation
- Idempotent three-founder pilot setup command
- Read-only Phase 1 workflow check command and Phase 1 CSV acceptance reports
- Historical Phase 1 readiness dashboard and runbook/issue/admin pages, now deprecated behind HTTP 410 routes
- Notification templates, queued messages, member preferences, policy settings, immutable notification event logs, local Django email backend support, outbox send/retry/cancel actions, reminder commands, and notification CSV reports
- Non-blocking workflow notification hooks for invitations, onboarding status, governance acknowledgements, statements, withdrawals, payment evidence, operations warnings, investment valuation/risk review, and performance report publication
- Loan policy settings, products, applications, guarantors, immutable loan decisions, loan accounts, disbursement evidence, repayment schedules, repayments, protected evidence downloads, CSV loan reports, demo seed command, and reconciliation command
- Loan approvals do not post ledger entries or send money; explicit manual/off-system disbursement and repayment posting actions use immutable ledger services
- Loan reversals create correction ledger records and immutable decision/audit history rather than deleting or editing posted records
- Loan arrears records, guarantor exposure records, repayment reminders, collection notes, restructure requests, write-off requests, immutable loan-control decisions, loan-control CSV reports, month-close checklist integration, member statement loan-control summaries, demo seed command, and reconciliation command
- Loan-control approval is separate from implementation/posting; write-off posting uses immutable ledger services and reversals create correction records
- Member distribution/profit allocation policy settings, declarations, entitlement calculation, approval/review workflow, manual/off-system payment evidence, protected evidence downloads, immutable decisions, CSV reports, demo seed command, and reconciliation command
- Distribution approval and entitlement calculation do not post ledger entries; explicit posting uses immutable ledger services and reversal corrections retain the original records
- Distribution records do not redeem member units, do not send money automatically, and do not classify payments as legal dividends unless policy/governance explicitly configures that terminology
- Data Quality and Integrity Center with policy settings, run history, check definitions, issue lifecycle, immutable issue decisions, CSV reports, notification hooks, demo seed command, read-only reconciliation command, and configurable workflow blocking for unresolved critical issues
- Integrity checks are read-only against financial source data; fixes happen through controlled module workflows, not automatic repair
- Integrity Remediation Center with policy settings, remediation plans, issue links, tasks, protected evidence, reviews, exceptions, immutable remediation decisions, SLA/ageing support, pre-live readiness gates, operational sign-off checklists, CSV reports, notification hooks, and demo/status commands
- Remediation and sign-off workflows do not repair source records automatically, do not mutate posted ledger transactions, and do not rewrite closed valuations or published statements
- Phase 2 Acceptance Center with role-based acceptance packs, test cases, evidence uploads, decision history, run history, reports, and command-line route matrix checks
- Clean local pilot dataset seeding that is explicit, idempotent, and limited to documented demo/pilot records
- `/ledger/` fund-level transaction rendering regression test
- Deprecated `/phase1/` routes returning HTTP 410, with sidebar navigation replaced by Integrity Center, Remediation Center, Operational Sign-Off, and Acceptance Center links
- Milestone 25(a) UI refinement with local login background video, readable login card overlay, FPFund sidebar branding, permission-aware navigation, functional permission-aware global search, clickable representative metric cards, floating Home button, real closed-valuation NAV chart data, per-user Light/Dark/System theme preference, and UI polish status checks
- Milestone 25(b) local Production Simulation Center with simulation runs, read-only readiness checks, role-based pilot sign-off packs, protected evidence archives with README/manifest, internal go/no-go decisions, CSV reports, route/search/sidebar/dashboard integration, and demo/status commands
- Milestone 26 production deployment hardening with fail-fast production settings, production env validation, preflight records/items/decisions, `/health/`, SMTP/protected-media/settings preflight commands, production Docker Compose readiness, safe backup/restore script examples, Deployment Hardening Center, route matrix/acceptance integration, and production simulation evidence integration
- Milestone 27 staging deployment dry-run and GitHub source handoff workflow with forbidden tracked file detection, large static asset warnings, staging environment profiles, staging dry-run steps, protected staging evidence archives, CSV reports, management commands, route matrix/acceptance integration, Deployment Hardening integration, and Production Simulation integration
- Milestone 28 staging readiness blocker resolution with persistent readiness blockers, source handoff snapshots, explicit large login-video decision recording, protected readiness evidence archives, readiness gate command, CSV reports, route matrix/acceptance integration, and Staging Readiness Center
- Milestone 29 critical readiness blocker closure with blocker classification, closure plans/items, accepted-risk expiry, deferral handling, protected closure evidence archives, readiness gate reruns, internal staging go/no-go approval, CSV reports, commands, route matrix/acceptance integration, and Readiness Closure Center
- Dockerfile, Docker Compose, and basic tests

Intentionally not implemented yet:

- Public registration, real SMTP provider integration, SMS/WhatsApp/push notifications, advanced marketing automation, automatic contribution schedule creation from onboarding, Excel statement packs, automated repairs, destructive cleanup, automated withdrawal payments, bank transfers, payout disbursement APIs, automated distribution payments, automated loan payouts, automated bank collections, automatic contribution deductions for loans, credit bureau integrations, external affordability checks, external debt collection, legal enforcement automation, automated penalty charging without policy approval, automated brokerage integrations, live market feeds, trading APIs, robo-advisory, legal dividend advice/classification, automated withholding tax, Open Banking, Direct Debit, live bank integrations, actual VPS/cloud deployment, staging/prod server provisioning, DNS changes, SSL automation, tax reporting, tax advice, investment advice, AI decision-making, advanced analytics, automatic destructive restore, backup encryption key management, and backup/recovery codes.

## Demo Accounts

After running `python manage.py seed_demo`, all three demo users use:

```text
Founders!2026
```

Emails:

- `founder.admin@firstprincipalfund.local`
- `founder.member1@firstprincipalfund.local`
- `founder.member2@firstprincipalfund.local`

Milestone 10 keeps seeded demo users usable in development by default with `SECURITY_DEVELOPMENT_2FA_BYPASS=True`. Set `SECURITY_DEVELOPMENT_2FA_BYPASS=False` for production-like testing so privileged users must complete TOTP setup. See `docs/security-hardening.md`.

## Development Email

Milestone 17 does not require a real SMTP provider. The default development backend prints email content to the Django console:

```env
APP_BASE_URL=http://localhost:8000
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=no-reply@firstprincipalfund.local
SERVER_EMAIL=no-reply@firstprincipalfund.local
```

To write local email files instead:

```env
EMAIL_BACKEND=django.core.mail.backends.filebased.EmailBackend
EMAIL_FILE_PATH=sent_emails
```

Docker Compose passes these settings into the web container. See `docs/notification-email-workflow.md`.

## Milestone 2 Accounting Model

Milestone 2 uses an immutable ledger and unit/share model:

- Draft ledger transactions can be edited.
- Posted ledger transactions cannot be edited or deleted.
- Corrections are made by creating reversal transactions.
- Contributions are posted as inflows and issue units.
- Expenses are posted as outflows and reduce NAV without issuing units.
- NAV is calculated as posted/reversed ledger inflows minus posted/reversed ledger outflows.
- The initial unit price is `1.000000` when no units exist.
- Later unit price is `current NAV / total active units`.

All money and unit calculations use Python `Decimal`, not floats.

Core service functions live in `fund/services.py`:

- `create_draft_transaction(...)`
- `post_transaction(...)`
- `reverse_transaction(...)`
- `create_contribution_transaction(...)`
- `calculate_current_unit_price(fund)`
- `issue_units_for_contribution(...)`
- `get_member_account_summary(member, fund)`

## Milestone 3 Contribution Schedules

Milestone 3 adds a `ContributionSchedule` model that records what each active member owes for a fund/month. Schedules are generated separately from money movement. Actual payments still become posted ledger contribution transactions through the Milestone 2 service layer, which then issues units and updates member accounts.

See `docs/contribution-workflow.md` for the focused Treasurer/Admin and member workflow notes.

Schedule statuses:

- `pending`: no linked posted payment.
- `partial`: linked posted payments are greater than zero but less than expected.
- `paid`: linked posted payments are at least the expected amount.
- `missed`: due date has passed and the schedule is still pending or partial.
- `waived`: authorised exception with a required reason.
- `cancelled`: created in error or not required, with a required reason.

Overpayments are shown on the schedule, but they are not automatically carried to future schedules in Milestone 3.

Core contribution service functions live in `fund/services.py`:

- `generate_monthly_contribution_schedules(...)`
- `generate_schedule_for_member(...)`
- `recalculate_contribution_schedule_status(...)`
- `link_contribution_to_schedule(...)`
- `record_contribution_from_schedule(...)`
- `mark_overdue_schedules(...)`
- `waive_contribution_schedule(...)`
- `cancel_contribution_schedule(...)`

## Milestone 4 Bank Import And Reconciliation

Milestone 4 adds bank CSV import and reconciliation records without changing immutable ledger rules. Imported bank lines are stored as evidence only. They do not create ledger transactions, issue units, or change contribution schedules until a Founder Admin or Treasurer explicitly confirms a match or payment action.

See `docs/bank-import-and-reconciliation.md` for the focused import, matching, and reconciliation workflow notes.

CSV import supports these columns:

- Required: transaction date, description, amount.
- Optional: reference, value date, balance, currency.

The upload flow is:

1. Upload the CSV at `/bank/imports/upload/`.
2. Map CSV columns manually.
3. Preview valid, invalid, and duplicate rows.
4. Import valid rows. Duplicate rows are stored and marked `duplicate`; invalid rows are skipped safely.
5. Open `/bank/lines/` to manually match, ignore, or mark duplicates.

Bank line matching options:

- Match to an existing posted ledger transaction.
- Create a posted contribution from a positive bank line by choosing a contribution schedule. This uses existing Milestone 2 and 3 services, issues units, links the schedule, and writes audit logs.
- Ignore a bank line with a reason.
- Mark a bank line duplicate of another line.

Reconciliation compares a bank account's closing bank balance to the fund-level posted ledger cash balance for the month. Founder Admin can override a non-zero difference with a reason; Treasurer cannot. Locked reconciliations cannot be edited until a Founder Admin unlocks them with a reason.

## Milestone 5 Monthly Close And Valuation

Milestone 5 adds a controlled month-end workflow that creates valuation and snapshot records without rewriting posted ledger history. The close process calculates NAV, units, official unit price, contribution totals, reconciliation status, and member month-end values.

See `docs/monthly-close-and-valuation.md` for the focused close workflow and calculation notes.

Monthly valuation calculation:

- Opening NAV is signed posted/reversed ledger activity before the period.
- Closing NAV is signed posted/reversed ledger activity through period end.
- Total contributions, expenses, income, and adjustments are derived from posted/reversed ledger transactions in the period.
- Closing units come from unit transactions through period end.
- Closing unit price is `closing NAV / closing units` when units exist, otherwise `1.000000`.
- Member snapshot value is `member closing units * closing unit price`.

Month close rules:

- Treasurer/Admin can prepare or refresh a draft valuation.
- Treasurer can mark clean valuations ready for review.
- Founder Admin closes the month.
- Closing with checklist failures requires Founder Admin override and reason.
- Closed months cannot be closed again.
- Reopening a closed month requires Founder Admin permission and reason.
- Members can view only their own closed monthly snapshots.

## Create Demo Data

Seed basic roles/users/fund/currencies/member accounts:

```powershell
docker compose exec web python manage.py seed_demo
```

Seed sample Milestone 2 posted contributions and unit transactions:

```powershell
docker compose exec web python manage.py seed_milestone2_demo
```

The command is idempotent for demo references such as `DEMO-M2-FPF-002`.

Seed sample Milestone 3 contribution schedules and linked payments:

```powershell
docker compose exec web python manage.py seed_milestone3_demo
```

This creates current-month schedules for active founders, one paid schedule, one partial schedule, and one pending schedule. The paid and partial schedules have linked ledger/unit transactions.

Generate contribution schedules manually:

```powershell
docker compose exec web python manage.py generate_contribution_schedules --year 2026 --month 6
```

Mark overdue schedules as missed:

```powershell
docker compose exec web python manage.py mark_missed_contributions --as-of 2026-06-30
```

Seed sample Milestone 4 bank import and reconciliation data:

```powershell
docker compose exec web python manage.py seed_milestone4_demo
```

This creates one default GBP operating bank account, imports sample CSV rows, marks one contribution line through the contribution workflow, marks a bank fee ignored, keeps unmatched lines available for manual matching, and prepares a demo reconciliation.

Seed sample Milestone 5 monthly valuation, checklist, and member snapshots:

```powershell
docker compose exec web python manage.py seed_milestone5_demo
```

Seed sample Milestone 6 closed valuation, generated statements, and one published statement:

```powershell
docker compose exec web python manage.py seed_milestone6_demo
```

Seed sample Milestone 7 withdrawal requests and decision history:

```powershell
docker compose exec web python manage.py seed_milestone7_demo
```

Seed sample Milestone 8 governance documents, acknowledgements, decisions, meetings, and scenario tests:

```powershell
docker compose exec web python manage.py seed_milestone8_demo
```

Seed governance scenario templates only:

```powershell
docker compose exec web python manage.py seed_governance_scenarios
```

Mark overdue document acknowledgements:

```powershell
docker compose exec web python manage.py mark_overdue_acknowledgements --as-of 2026-06-30
```

Seed sample Milestone 9 invitations, applications, and onboarding checklists:

```powershell
docker compose exec web python manage.py seed_milestone9_demo
```

Seed sample Milestone 10 security policy and login attempt data:

```powershell
docker compose exec web python manage.py seed_milestone10_demo
```

Seed sample Milestone 11 backup, restore test, and export data:

```powershell
docker compose exec web python manage.py seed_milestone11_demo
```

Seed Phase 1 readiness and pilot runbook data:

```powershell
docker compose exec web python manage.py seed_phase1_readiness
docker compose exec web python manage.py seed_pilot_runbook
docker compose exec web python manage.py seed_milestone12_demo
```

Seed sample Milestone 13 withdrawal execution data:

```powershell
docker compose exec web python manage.py seed_milestone13_demo
docker compose exec web python manage.py reconcile_withdrawal_executions
```

Seed sample Milestone 14 investment assets, transactions, holdings, valuations, and reports:

```powershell
docker compose exec web python manage.py seed_milestone14_demo
docker compose exec web python manage.py reconcile_investment_holdings
```

Seed sample Milestone 17 notification templates, policy, outbox, and events:

```powershell
docker compose exec web python manage.py seed_notification_templates
docker compose exec web python manage.py seed_milestone17_demo
docker compose exec web python manage.py notification_status
docker compose exec web python manage.py send_queued_notifications --limit 100
docker compose exec web python manage.py retry_failed_notifications --limit 100
docker compose exec web python manage.py generate_due_reminders --as-of 2026-06-20
```

Expire old member invitations:

```powershell
docker compose exec web python manage.py expire_member_invitations --as-of 2026-06-30
```

Refresh onboarding readiness checks:

```powershell
docker compose exec web python manage.py refresh_onboarding_checklists
```

Expire active withdrawal requests past their expiry date:

```powershell
docker compose exec web python manage.py expire_withdrawal_requests --as-of 2026-06-30 --actor founder.admin@firstprincipalfund.local
```

Prepare or refresh a monthly close:

```powershell
docker compose exec web python manage.py prepare_monthly_close --year 2026 --month 6 --mark-reviewed
```

Close a month:

```powershell
docker compose exec web python manage.py close_month --year 2026 --month 6 --reason "June month-end close"
```

Close with explicit Founder Admin override:

```powershell
docker compose exec web python manage.py close_month --year 2026 --month 6 --override --reason "Approved with known checklist warnings"
```

Generate member statements for a closed month:

```powershell
docker compose exec web python manage.py generate_member_statements --year 2026 --month 6
```

Publish generated member statements for a closed month:

```powershell
docker compose exec web python manage.py publish_member_statements --year 2026 --month 6
```

## Manual Schedule Contribution Flow

1. Log in as `founder.admin@firstprincipalfund.local` or a Treasurer user.
2. Open `/contributions/generate/`.
3. Enter the year and month, then generate schedules. Running this twice will not create duplicates.
4. Open `/contributions/` and select a pending schedule.
5. Click `Record Payment`.
6. Confirm the prefilled amount, date, and description.
7. Submit. The app creates and posts the ledger contribution, issues units, links the transaction to the schedule, recalculates status, and writes audit logs.
8. Open the schedule detail page to confirm status, outstanding amount, linked ledger transactions, and overpaid amount if applicable.

Members can open `/my/contributions/` to view their own current-month status and contribution history.

## Manual Bank Import Flow

1. Log in as `founder.admin@firstprincipalfund.local` or a Treasurer user.
2. Run `docker compose exec web python manage.py seed_milestone4_demo`, or create a bank account at `/bank/accounts/new/`.
3. Open `/bank/imports/upload/`.
4. Upload `docs/sample-bank-statement.csv`.
5. Map:
   - Date -> transaction date
   - Description -> description
   - Reference -> reference
   - Amount -> amount
   - Balance -> balance
6. Review the preview. Duplicate and invalid rows are visible before import.
7. Import valid rows.
8. Open `/bank/lines/` and choose an unmatched positive line.
9. Use `Create Contribution` to choose a contribution schedule and post through the existing ledger/unit workflow.
10. Use `Match Ledger` for already-posted ledger transactions, or `Ignore` with a reason for irrelevant rows.

## Manual Reconciliation Flow

1. Open `/bank/reconciliations/new/`.
2. Select the bank account, year, month, and closing bank balance.
3. Submit to prepare the reconciliation.
4. Review imported, matched, unmatched, ignored, and duplicate lines.
5. If the difference is zero, Treasurer/Admin can mark reconciled.
6. If the difference is non-zero, only Founder Admin can mark reconciled with an override reason.
7. Founder Admin can lock or unlock a reconciliation with a reason.

## Manual Monthly Close Flow

1. Log in as `founder.admin@firstprincipalfund.local` or a Treasurer user.
2. Run `docker compose exec web python manage.py seed_milestone5_demo`, or make sure contributions, bank import, and reconciliation data exist.
3. Open `/monthly-close/new/`.
4. Enter year and month, then prepare the valuation.
5. Open the valuation detail page to review NAV, units, contribution totals, reconciliation summary, and snapshots.
6. Open the checklist page and mark ledger/audit log review items.
7. If the checklist is clean, Treasurer/Admin can mark the valuation ready for review.
8. Founder Admin closes the month from `/monthly-close/<id>/close/`.
9. If checklist warnings remain, Founder Admin must tick override and enter a reason.
10. Members can open `/my/snapshots/` after close to view their own closed snapshots.

## Manual Member Statement Flow

1. Log in as `founder.admin@firstprincipalfund.local` or a Treasurer user.
2. Run `docker compose exec web python manage.py seed_milestone6_demo`, or close a monthly valuation through the monthly close workflow.
3. Open `/statements/` or the closed valuation detail page and click `Statements`.
4. Generate statements for the closed month. The values are copied from the closed valuation and member snapshots.
5. Open a statement detail page to preview values and download the generated PDF.
6. Publish individual statements or publish the month batch.
7. Log in as a founder member and open `/my/statements/`.
8. Confirm only published statements for that member are visible and downloadable.
9. Founder Admin can void or regenerate a statement from the statement detail page with a required reason.

Statement PDFs are generated by a small built-in PDF writer to avoid adding native PDF dependencies in this milestone. Production deployments should still protect the `media/` directory because published PDFs are stored as uploaded media.

## Manual Withdrawal Request Flow

1. Log in as `founder.admin@firstprincipalfund.local`.
2. Run `docker compose exec web python manage.py seed_milestone7_demo`, or make sure at least one monthly valuation is closed.
3. Open `/withdrawals/` to view the staff withdrawal queue.
4. Open `/withdrawals/policy/` to review policy settings such as notice period, payout delay, partial limits, and cancellation allowance.
5. Open `/withdrawals/new/` to create a request for a member, or log in as a founder member and open `/my/withdrawals/new/`.
6. Submit a draft request from the request detail page.
7. As Treasurer or Founder Admin, mark a submitted request under review and set a liquidity status if needed.
8. As Secretary or Founder Admin, request more information while the request is under review.
9. As Founder Admin, approve or reject a request with a reason.
10. For an approved request, Founder Admin can mark `Payout Pending`.
11. Open `/withdrawal-executions/new/<withdrawal_request_id>/` to prepare a controlled execution for the approved request.
12. Review, approve, execute, upload/verify payment evidence, and complete the execution from `/withdrawal-executions/<id>/`.
13. Open `/withdrawals/reports/` for request reports and `/withdrawal-executions/reports/` for execution, evidence, reversal, and timeline reports.

Members can open `/my/withdrawals/` to see only their own withdrawal requests. Estimates are copied from closed month-end records and may show manual review if no closed member snapshot exists.

## Milestone 6 Member Statements

Milestone 6 adds member monthly statements from the official closed month-end records created in Milestone 5. Statement generation copies values from `MonthlyValuation` and `MemberMonthlySnapshot` into `MemberMonthlyStatement`; it does not recalculate NAV, unit price, member values, or contribution history from live ledger data.

See `docs/member-statements.md` for the focused workflow notes.

Statement rules:

- Statements can only be generated for a closed `MonthlyValuation`.
- Unpublished draft/generated statements are idempotent and may be refreshed from the same closed snapshot.
- Published statements cannot be silently overwritten.
- Founder Admin regeneration requires a reason, voids the previous statement, and creates a new statement version.
- If a closed month is reopened, existing statements for that month are voided with an audit reason.
- Members can view/download only their own published statements.
- Auditor can view and download all statements read-only.
- Treasurer can generate, preview, download, and publish statements, but cannot void/regenerate published statements.

Core statement service functions live in `fund/services.py`:

- `generate_statement_for_member_snapshot(...)`
- `generate_statements_for_month(...)`
- `publish_statement(...)`
- `publish_statements_for_month(...)`
- `void_statement(...)`
- `regenerate_statement(...)`
- `get_member_statement_history(...)`
- `get_statement_context(...)`

## Milestone 7 Withdrawal Requests

Milestone 7 adds withdrawal request logging and approval workflow foundations. A withdrawal estimate copies data from the latest closed `MonthlyValuation` and the member's `MemberMonthlySnapshot`; it does not recalculate NAV, unit price, units, member value, or payout estimates from live ledger data.

See `docs/withdrawal-requests.md` for the focused workflow notes.

Withdrawal rules:

- Members can create and submit only their own requests.
- Staff with withdrawal access can view all requests.
- Treasurer can mark submitted requests under review and refresh estimates.
- Secretary can request more information while a request is under review.
- Auditor can view withdrawal records and reports read-only.
- Founder Admin can approve, reject, cancel active requests, edit policy settings, and mark approved requests as payout pending.
- Every status change creates a `WithdrawalDecision` and audit log.
- Approval and payout-pending status do not post ledger withdrawals, redeem units, or execute payments in Milestone 7.

Core withdrawal service functions live in `fund/services.py`:

- `get_latest_withdrawal_basis(...)`
- `calculate_withdrawal_estimate(...)`
- `create_withdrawal_request(...)`
- `submit_withdrawal_request(...)`
- `refresh_withdrawal_estimate(...)`
- `mark_withdrawal_under_review(...)`
- `request_withdrawal_info(...)`
- `approve_withdrawal_request(...)`
- `reject_withdrawal_request(...)`
- `cancel_withdrawal_request(...)`
- `mark_withdrawal_payout_pending(...)`
- `expire_old_withdrawal_requests(...)`
- `get_member_withdrawal_history(...)`

## Milestone 13 Withdrawal Execution

Milestone 13 adds controlled withdrawal execution after a withdrawal request is approved. Payment remains manual and off-system: the app records the final calculation, unit redemption, withdrawal ledger transaction, evidence, completion status, and reversal-safe corrections, but it does not send money or call bank/payment provider APIs.

See `docs/withdrawal-execution.md` for focused workflow notes.

Withdrawal execution rules:

- Executions can only be prepared for approved or payout-pending withdrawal requests.
- Execution calculation uses closed `MonthlyValuation` and `MemberMonthlySnapshot` records unless a Founder Admin uses a governance-approved manual basis.
- Executing a redemption posts a withdrawal ledger transaction and a negative unit transaction through service-layer logic.
- Posted execution records are immutable for financial fields; corrections use reversal ledger/unit transactions.
- Completion requires verified payment evidence by default.
- Reversal requires Founder Admin permission and, by default, an approved governance decision.
- Members can view only their own execution records.
- Auditor can view execution records and reports read-only.
- No automatic payment, bank transfer, payout disbursement, Open Banking, or Direct Debit integration is implemented.

Core withdrawal execution service functions live in `fund/services.py`:

- `get_withdrawal_execution_basis(...)`
- `calculate_final_withdrawal_execution(...)`
- `validate_withdrawal_execution_preconditions(...)`
- `create_withdrawal_execution(...)`
- `refresh_withdrawal_execution_calculation(...)`
- `review_withdrawal_execution(...)`
- `approve_withdrawal_execution(...)`
- `execute_withdrawal_redemption(...)`
- `upload_withdrawal_payment_evidence(...)`
- `verify_withdrawal_payment_evidence(...)`
- `complete_withdrawal_execution(...)`
- `cancel_withdrawal_execution(...)`
- `reverse_withdrawal_execution(...)`
- `reconcile_withdrawal_executions(...)`

## Milestone 8 Governance And Documents

Milestone 8 adds governance evidence records without changing financial calculations. Documents, decisions, meetings, acknowledgements, and scenario tests support the rules and reasoning behind the financial workflows.

See `docs/governance-and-documents.md` for the focused workflow notes.

Governance rules:

- Current governance documents have file hashes and cannot be silently overwritten.
- Only one current document is allowed per document type except meeting minutes and resolutions.
- Approving a new current document supersedes the previous current version of the same type.
- Documents can require member acknowledgements.
- Member acknowledgements store timestamp, acknowledgement text, IP address, and user agent when available.
- Founder Admin can waive acknowledgements with a reason.
- Governance decisions and approved meeting records cannot be silently edited.
- Scenario templates are idempotent and high/critical open gaps appear in governance data.

Core governance service functions live in `fund/services.py`:

- `upload_governance_document(...)`
- `approve_governance_document(...)`
- `supersede_governance_document(...)`
- `generate_acknowledgements_for_document(...)`
- `acknowledge_document(...)`
- `waive_acknowledgement(...)`
- `mark_overdue_acknowledgements(...)`
- `create_governance_decision(...)`
- `approve_governance_decision(...)`
- `reject_governance_decision(...)`
- `implement_governance_decision(...)`
- `create_meeting_record(...)`
- `approve_meeting_record(...)`
- `create_scenario_test(...)`
- `resolve_scenario_test(...)`
- `seed_scenario_templates(...)`

## Manual Governance Flow

1. Log in as `founder.admin@firstprincipalfund.local`.
2. Run `docker compose exec web python manage.py seed_milestone8_demo`, or start at `/governance/documents/upload/`.
3. Open `/governance/` to view governance dashboard cards.
4. Upload a document, then approve it from its detail page.
5. Supersede the document with a newer version and confirm the old version becomes superseded.
6. Generate acknowledgements for a document requiring acknowledgement.
7. Log in as a founder member and open `/my/acknowledgements/`.
8. Acknowledge the member agreement and confirm the timestamp/text is stored.
9. Create and approve a governance decision.
10. Create and approve a meeting record linking documents and decisions.
11. Seed scenario templates at `/governance/scenarios/seed/` and resolve a scenario from its detail page.

## Milestone 9 Member Onboarding

Milestone 9 adds controlled invite-only onboarding. There is no public registration route. A Founder Admin creates an invitation, marks it sent, copies the `/join/<token>/` link, and the applicant completes an application from that token. Expired or cancelled tokens cannot be used.

Applications move through service-layer transitions. Submission, information requests, approval, rejection, withdrawal, and conversion all create immutable `ApplicationDecision` records plus audit logs. Approval does not create contribution schedules or ledger transactions. Conversion creates or updates the user/profile/member account and assigns required governance document acknowledgements from current policy documents.

Core onboarding service functions live in `fund/services.py`:

- `create_member_invitation(...)`
- `send_member_invitation_placeholder(...)`
- `cancel_member_invitation(...)`
- `accept_member_invitation(...)`
- `submit_membership_application(...)`
- `request_application_info(...)`
- `approve_membership_application(...)`
- `reject_membership_application(...)`
- `convert_application_to_member(...)`
- `assign_required_document_acknowledgements(...)`
- `refresh_onboarding_checklist(...)`
- `mark_onboarding_complete(...)`
- `expire_old_invitations(...)`

Manual onboarding flow:

1. Run `docker compose exec web python manage.py seed_milestone9_demo`.
2. Log in as `founder.admin@firstprincipalfund.local`.
3. Open `/members/onboarding/`.
4. Create an invitation at `/members/invitations/new/`.
5. Open the invitation detail page, mark it sent, and copy the invite link.
6. Open `/join/<token>/` in a fresh session and complete the application.
7. Submit the application from the application detail page.
8. Log back in as Founder Admin and approve or reject the application.
9. Convert an approved application to create/update the user profile and member account.
10. Open the onboarding checklist and confirm required governance acknowledgements are assigned.
11. Complete acknowledgements from `/my/acknowledgements/`.
12. Refresh and complete the checklist once all readiness checks pass.

## Milestone 10 Security Hardening

Milestone 10 replaces the placeholder 2FA page with real TOTP 2FA, policy-driven privileged-role enforcement, login attempt tracking, lockout, password complexity checks, protected sensitive downloads, and security audit logs.

Key commands:

```powershell
docker compose exec web python manage.py security_status
docker compose exec web python manage.py unlock_user --email founder.member1@firstprincipalfund.local --reason "Manual unlock after verification"
docker compose exec web python manage.py seed_milestone10_demo
```

Manual security flow:

1. Log in as `founder.admin@firstprincipalfund.local`.
2. Open `/security/`.
3. Open `/security/2fa/setup/`, add the setup secret to an authenticator app, and confirm the TOTP code.
4. Open `/security/policy/` to review lockout, password, session, and media settings.
5. Open `/security/status/` to confirm debug, cookie, 2FA, media, and warning status.
6. Open `/security/login-attempts/` after failed-login tests.
7. Set `SECURITY_DEVELOPMENT_2FA_BYPASS=False` for production-like testing of forced privileged-role 2FA.

See `docs/security-hardening.md` for the detailed 2FA, lockout, protected-download, and production setting notes.

## Milestone 11 Operations And Disaster Recovery

Milestone 11 adds protected backup, restore-test, data export, operations status, and deployment readiness foundations. Backup/export artifacts are stored in `BACKUP_ROOT` and `EXPORT_ROOT`, not public media URLs, and all backup/export/restore actions are auditable.

Key commands:

```powershell
docker compose exec web python manage.py operations_status
docker compose exec web python manage.py backup_database --notes "Manual pre-live backup"
docker compose exec web python manage.py backup_media --notes "Manual media backup"
docker compose exec web python manage.py backup_full --notes "Full backup before deployment"
docker compose exec web python manage.py verify_backup --reference BACKUP-...
docker compose exec web python manage.py export_fund_data --type ledger --notes "Ledger review export"
docker compose exec web python manage.py cleanup_old_backups --days 30 --dry-run
docker compose exec web python manage.py cleanup_old_backups --days 30 --confirm
docker compose exec web python manage.py seed_milestone11_demo
```

Manual operations flow:

1. Log in as `founder.admin@firstprincipalfund.local`.
2. Open `/operations/`.
3. Create a database, media, or full backup from `/operations/backups/new/`.
4. Open the backup detail page and run checksum verification.
5. Run the safe restore-test action, which records verification evidence without overwriting the active database.
6. Create a protected export from `/operations/exports/new/`.
7. Confirm Treasurer/Auditor/member role access from the operations and download routes.
8. Review `/operations/status/` and `/operations/backup-policy/`.

See `docs/backup-restore-and-deployment.md` for manual restore, media recovery, production readiness, disaster scenarios, rollback, and pre-live pilot checklists.

## Milestone 12 Phase 1 Live Pilot Readiness

Milestone 12 added the original Phase 1 acceptance tooling: readiness checks, first-month runbook steps, pilot issue tracking, conservative live-pilot reset dry-runs, idempotent founder setup, workflow checks, reports, and runbooks.

Milestone 24 supersedes the active `/phase1/` UI with the Integrity Center, Remediation Center, Operational Sign-Off, Pre-Live Readiness Gate, Operations Runbooks, and Acceptance Center. Legacy `/phase1/` routes now return HTTP 410 and are no longer linked from the sidebar.

Key commands:

```powershell
docker compose exec web python manage.py seed_phase1_readiness
docker compose exec web python manage.py seed_pilot_runbook
docker compose exec web python manage.py seed_milestone12_demo
docker compose exec web python manage.py run_phase1_workflow_check
docker compose exec web python manage.py prepare_live_pilot --keep-admin founder.admin@firstprincipalfund.local
docker compose exec web python manage.py setup_founder_pilot --fund-name "First Principal Fund" --admin-email admin@example.com --founder-email founder1@example.com --founder-email founder2@example.com
```

Current readiness flow:

1. Log in as `founder.admin@firstprincipalfund.local`.
2. Review `/integrity/` for read-only data quality issues.
3. Review `/remediation/` and `/remediation/signoff/` for remediation plans and operational sign-off.
4. Review `/operations/runbooks/` for operational runbook links.
5. Review `/acceptance/` and `/acceptance/packs/` for Phase 2 acceptance packs.
6. Use `seed_clean_pilot_dataset --dry-run` before any local clean pilot seed.
7. Run `route_permission_check --fail-on-error` and `acceptance_status`.

See `docs/phase1-live-pilot-readiness.md` for historical Milestone 12 context and `docs/operational-polish-and-acceptance-testing.md` for the current Phase 2 acceptance workflow.

## Milestone 14 Investment Tracking

Milestone 14 adds manual/off-system investment tracking. The app records assets, draft/reviewed/approved/posted investment transactions, holdings, valuation evidence, monthly investment snapshots, protected evidence downloads, and investment reports.

Investment boundaries:

- The system does not trade, send money, fetch live prices, or connect to a broker.
- Draft investment transactions do not mutate the ledger or holdings.
- Posted investment transactions use the immutable ledger services.
- Reversals create correction ledger and holding records; originals are retained.
- Approved valuations can update holdings and future NAV, but closed monthly valuations and published statements are not rewritten.
- Investment gains and losses flow through NAV/unit price and member statements, not direct member distributions.

Manual investment workflow:

1. Run `docker compose exec web python manage.py seed_milestone14_demo`, or create an asset at `/investments/assets/new/`.
2. Open `/investments/assets/<id>/`.
3. Create a transaction from the asset detail page.
4. Review, approve, and post the transaction from `/investments/transactions/<id>/`.
5. Create a valuation from the asset detail page.
6. Review and approve the valuation from `/investments/valuations/<id>/`.
7. Open `/investments/holdings/` to confirm holdings and value.
8. Prepare/refresh a monthly close; investment portfolio value and snapshots appear on the monthly valuation detail.
9. Export CSV reports from `/investments/reports/`.
10. Run `docker compose exec web python manage.py reconcile_investment_holdings`.

See `docs/investment-tracking.md` for permissions, reports, protected evidence routes, limitations, and Phase 2 options.

## Manual Ledger Contribution Flow

1. Log in as `founder.admin@firstprincipalfund.local`.
2. Open `/ledger/new/?transaction_type=contribution`.
3. Choose:
   - Type: `Contribution`
   - Member: a founder member
   - Date
   - Original amount: `100.00`
   - Original currency: `GBP`
   - Base amount: `100.00`
   - Base currency: `GBP`
   - Direction: `Inflow`
4. Save the draft.
5. On the transaction detail page, click `Post`.
6. Open `Member Accounts` to confirm units and contribution totals.

## Reverse A Posted Transaction

1. Open `/ledger/`.
2. Select a posted transaction.
3. Click `Reverse`.
4. Enter a reason.
5. Submit. The app creates a linked reversing transaction and audit log entries.

## Database Modes

The database is controlled by `DATABASE_URL`.

Older `DATABASE_ENGINE`, `POSTGRES_HOST`, and `SQLITE_NAME` settings are no longer used by Django settings. If you copied an earlier `.env`, add `DATABASE_URL=sqlite:///db.sqlite3` for SQLite smoke testing or use Docker Compose for PostgreSQL.

Quick local SQLite smoke testing:

```powershell
$env:DATABASE_URL="sqlite:///db.sqlite3"
$env:USE_SQLITE_FOR_TESTS="True"
```

Recommended Docker PostgreSQL development:

```text
DATABASE_URL=postgresql://fpf_user:fpf_password@db:5432/first_principal_fund
```

Docker Compose injects that PostgreSQL URL into the `web` container automatically. The host is `db` because that is the Compose service name. Do not use `localhost` from inside the web container; inside a container, `localhost` means that same container, not the PostgreSQL container.

Native Windows PostgreSQL:

```powershell
$env:DATABASE_URL="postgresql://fpf_user:fpf_password@localhost:5432/first_principal_fund"
```

Use `localhost:5432` only when PostgreSQL is installed and running directly on Windows. If no Windows PostgreSQL service is listening on port 5432, Django will time out.

Confirm the active backend:

```powershell
python manage.py db_status
```

## Quick Local SQLite Setup

Use this path when you just want to smoke-test the app without installing PostgreSQL.

```powershell
cd "C:\Users\ryanz\OneDrive\Documents\New project\first_principal_fund"
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
$env:DATABASE_URL="sqlite:///db.sqlite3"
$env:USE_SQLITE_FOR_TESTS="True"
python manage.py check
python manage.py migrate
python manage.py seed_demo
python manage.py test
python manage.py runserver
```

Open `http://127.0.0.1:8000/accounts/login/`.

## Docker PostgreSQL Setup

This is the recommended development setup because it runs the app against PostgreSQL without requiring a local Windows PostgreSQL install.

```powershell
cd "C:\Users\ryanz\OneDrive\Documents\New project\first_principal_fund"
docker compose up --build
```

In another terminal:

```powershell
docker compose exec web python manage.py db_status
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_demo
docker compose exec web python manage.py seed_milestone2_demo
docker compose exec web python manage.py seed_milestone3_demo
docker compose exec web python manage.py seed_milestone4_demo
docker compose exec web python manage.py seed_milestone5_demo
docker compose exec web python manage.py seed_milestone6_demo
docker compose exec web python manage.py seed_milestone7_demo
docker compose exec web python manage.py seed_milestone8_demo
docker compose exec web python manage.py seed_milestone9_demo
docker compose exec web python manage.py seed_milestone10_demo
docker compose exec web python manage.py seed_milestone11_demo
docker compose exec web python manage.py seed_milestone12_demo
docker compose exec web python manage.py seed_milestone13_demo
docker compose exec web python manage.py seed_milestone14_demo
docker compose exec web python manage.py seed_milestone15_demo
docker compose exec web python manage.py seed_milestone16_demo
docker compose exec web python manage.py seed_milestone17_demo
docker compose exec web python manage.py seed_milestone18_demo
docker compose exec web python manage.py seed_milestone19_demo
docker compose exec web python manage.py seed_milestone20_demo
docker compose exec web python manage.py test
```

Open `http://127.0.0.1:8000/accounts/login/`.

## Native Windows PostgreSQL Setup

Use this only if PostgreSQL is installed and running directly on Windows.

```powershell
psql -U postgres
CREATE DATABASE first_principal_fund;
CREATE USER fpf_user WITH PASSWORD 'fpf_password';
GRANT ALL PRIVILEGES ON DATABASE first_principal_fund TO fpf_user;
\q
```

Then run:

```powershell
$env:DATABASE_URL="postgresql://fpf_user:fpf_password@localhost:5432/first_principal_fund"
$env:USE_SQLITE_FOR_TESTS="False"
python manage.py db_status
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## Database Troubleshooting

`python manage.py migrate` tries `localhost:5432` and times out:

- You are using a PostgreSQL URL that points at local Windows PostgreSQL.
- Either start/install PostgreSQL on Windows, or switch to SQLite with `DATABASE_URL=sqlite:///db.sqlite3`, or use Docker Compose.
- If your `.env` came from the earlier Milestone 1 version, replace the old database variables with `DATABASE_URL`.

Docker web container cannot connect to PostgreSQL:

- Confirm `docker compose exec web python manage.py db_status` shows `Database host: db`.
- If it shows `localhost`, the container is trying to connect to itself.
- Run `docker compose config` and check the `web.environment.DATABASE_URL` value.

Tests unexpectedly use SQLite in Docker:

- Docker Compose sets `USE_SQLITE_FOR_TESTS=False` through `DOCKER_USE_SQLITE_FOR_TESTS`.
- To override intentionally, run `DOCKER_USE_SQLITE_FOR_TESTS=True docker compose up`.

Password contains special URL characters:

- URL-encode the password in `DATABASE_URL` if using a custom PostgreSQL password with characters such as `@`, `:`, `/`, or `#`.

## Screens Available

- `/accounts/login/`
- `/accounts/password-reset/`
- `/accounts/2fa/`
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
- `/dashboard/`
- `/contributions/`
- `/contributions/generate/`
- `/contributions/mark-missed/`
- `/contributions/reports/`
- `/contributions/<id>/`
- `/contributions/<id>/record-payment/`
- `/contributions/<id>/link-ledger/`
- `/contributions/<id>/waive/`
- `/contributions/<id>/cancel/`
- `/my/contributions/`
- `/bank/`
- `/bank/accounts/`
- `/bank/accounts/new/`
- `/bank/accounts/<id>/`
- `/bank/imports/`
- `/bank/imports/upload/`
- `/bank/imports/<id>/`
- `/bank/imports/<id>/download/`
- `/bank/imports/<id>/map/`
- `/bank/imports/<id>/preview/`
- `/bank/imports/<id>/lines/`
- `/bank/lines/`
- `/bank/lines/<id>/`
- `/bank/lines/<id>/match-ledger/`
- `/bank/lines/<id>/match-schedule/`
- `/bank/lines/<id>/ignore/`
- `/bank/lines/<id>/duplicate/`
- `/bank/reconciliations/`
- `/bank/reconciliations/new/`
- `/bank/reconciliations/<id>/`
- `/bank/reconciliations/<id>/lines/`
- `/bank/reconciliations/<id>/mark-reconciled/`
- `/bank/reconciliations/<id>/mark-discrepancy/`
- `/bank/reconciliations/<id>/lock/`
- `/bank/reconciliations/<id>/unlock/`
- `/bank/reports/`
- `/monthly-close/`
- `/monthly-close/new/`
- `/monthly-close/<id>/`
- `/monthly-close/<id>/refresh/`
- `/monthly-close/<id>/checklist/`
- `/monthly-close/<id>/snapshots/`
- `/monthly-close/<id>/ready/`
- `/monthly-close/<id>/close/`
- `/monthly-close/<id>/reopen/`
- `/monthly-close/<id>/cancel/`
- `/monthly-close/reports/`
- `/snapshots/<id>/`
- `/my/snapshots/`
- `/statements/`
- `/statements/generate/`
- `/statements/month/<valuation_id>/`
- `/statements/reports/`
- `/statements/<id>/`
- `/statements/<id>/download/`
- `/statements/<id>/publish/`
- `/statements/<id>/void/`
- `/statements/<id>/regenerate/`
- `/my/statements/`
- `/my/statements/<id>/`
- `/my/statements/<id>/download/`
- `/withdrawals/`
- `/withdrawals/new/`
- `/withdrawals/policy/`
- `/withdrawals/reports/`
- `/withdrawals/<id>/`
- `/withdrawals/<id>/submit/`
- `/withdrawals/<id>/cancel/`
- `/withdrawals/<id>/review/`
- `/withdrawals/<id>/request-info/`
- `/withdrawals/<id>/approve/`
- `/withdrawals/<id>/reject/`
- `/withdrawals/<id>/refresh-estimate/`
- `/withdrawals/<id>/payout-pending/`
- `/my/withdrawals/`
- `/my/withdrawals/new/`
- `/my/withdrawals/<id>/`
- `/withdrawal-executions/`
- `/withdrawal-executions/new/<withdrawal_request_id>/`
- `/withdrawal-executions/policy/`
- `/withdrawal-executions/reports/`
- `/withdrawal-executions/<id>/`
- `/withdrawal-executions/<id>/refresh/`
- `/withdrawal-executions/<id>/review/`
- `/withdrawal-executions/<id>/approve/`
- `/withdrawal-executions/<id>/execute/`
- `/withdrawal-executions/<id>/evidence/upload/`
- `/withdrawal-executions/evidence/<id>/verify/`
- `/withdrawal-executions/evidence/<id>/reject/`
- `/withdrawal-executions/evidence/<id>/download/`
- `/withdrawal-executions/<id>/complete/`
- `/withdrawal-executions/<id>/cancel/`
- `/withdrawal-executions/<id>/reverse/`
- `/my/withdrawal-executions/`
- `/my/withdrawal-executions/<id>/`
- `/distributions/`
- `/distributions/declarations/`
- `/distributions/declarations/new/`
- `/distributions/declarations/<id>/`
- `/distributions/declarations/<id>/submit/`
- `/distributions/declarations/<id>/review/`
- `/distributions/declarations/<id>/approve/`
- `/distributions/declarations/<id>/calculate/`
- `/distributions/declarations/<id>/post/`
- `/distributions/declarations/<id>/complete/`
- `/distributions/declarations/<id>/cancel/`
- `/distributions/declarations/<id>/reverse/`
- `/distributions/declarations/<id>/entitlements/`
- `/distributions/declarations/<id>/evidence/upload/`
- `/distributions/entitlements/<id>/`
- `/distributions/entitlements/<id>/adjust/`
- `/distributions/entitlements/<id>/mark-paid/`
- `/distributions/evidence/<id>/verify/`
- `/distributions/evidence/<id>/reject/`
- `/distributions/evidence/<id>/download/`
- `/distributions/policy/`
- `/distributions/reports/`
- `/my/distributions/`
- `/my/distributions/<id>/`
- `/investments/`
- `/investments/assets/`
- `/investments/assets/new/`
- `/investments/assets/<id>/`
- `/investments/assets/<id>/status/`
- `/investments/assets/<id>/transactions/new/`
- `/investments/assets/<id>/valuations/new/`
- `/investments/transactions/`
- `/investments/transactions/<id>/`
- `/investments/transactions/<id>/review/`
- `/investments/transactions/<id>/approve/`
- `/investments/transactions/<id>/post/`
- `/investments/transactions/<id>/reverse/`
- `/investments/transactions/<id>/evidence/download/`
- `/investments/valuations/`
- `/investments/valuations/<id>/`
- `/investments/valuations/<id>/review/`
- `/investments/valuations/<id>/approve/`
- `/investments/valuations/<id>/reject/`
- `/investments/valuations/<id>/evidence/download/`
- `/investments/holdings/`
- `/investments/reports/`
- `/investments/policy/`
- `/my/investments/`
- `/performance/`
- `/performance/periods/`
- `/performance/periods/new/`
- `/performance/periods/<id>/`
- `/performance/periods/<id>/calculate/`
- `/performance/periods/<id>/review/`
- `/performance/periods/<id>/publish/`
- `/performance/periods/<id>/archive/`
- `/performance/periods/<id>/assets/`
- `/performance/periods/<id>/assets/<asset_id>/`
- `/performance/periods/<id>/members/`
- `/performance/periods/<id>/members/<member_id>/`
- `/performance/reports/`
- `/my/performance/`
- `/my/performance/<id>/`
- `/governance/`
- `/governance/documents/`
- `/governance/documents/upload/`
- `/governance/documents/<id>/`
- `/governance/documents/<id>/download/`
- `/governance/documents/<id>/approve/`
- `/governance/documents/<id>/supersede/`
- `/governance/documents/<id>/archive/`
- `/governance/documents/<id>/acknowledgements/`
- `/governance/acknowledgements/`
- `/governance/acknowledgements/<id>/acknowledge/`
- `/governance/acknowledgements/<id>/waive/`
- `/governance/decisions/`
- `/governance/decisions/new/`
- `/governance/decisions/<id>/`
- `/governance/meetings/`
- `/governance/meetings/new/`
- `/governance/meetings/<id>/`
- `/governance/scenarios/`
- `/governance/scenarios/new/`
- `/governance/scenarios/seed/`
- `/governance/scenarios/<id>/`
- `/governance/scenarios/<id>/resolve/`
- `/governance/reports/`
- `/my/acknowledgements/`
- `/members/onboarding/`
- `/members/onboarding/policy/`
- `/members/onboarding/reports/`
- `/members/invitations/`
- `/members/invitations/new/`
- `/members/invitations/<id>/`
- `/members/invitations/<id>/send/`
- `/members/invitations/<id>/cancel/`
- `/join/<token>/`
- `/applications/`
- `/applications/<id>/`
- `/applications/<id>/submit/`
- `/applications/<id>/request-info/`
- `/applications/<id>/approve/`
- `/applications/<id>/reject/`
- `/applications/<id>/convert/`
- `/onboarding/`
- `/onboarding/<id>/`
- `/onboarding/<id>/refresh/`
- `/onboarding/<id>/complete/`
- `/my/application/`
- `/my/onboarding/`
- `/operations/`
- `/operations/backups/`
- `/operations/backups/new/`
- `/operations/backups/<id>/`
- `/operations/backups/<id>/verify/`
- `/operations/backups/<id>/restore-test/`
- `/operations/backups/<id>/download/`
- `/operations/restore-tests/`
- `/operations/restore-tests/<id>/`
- `/operations/restore-tests/<id>/mark-passed/`
- `/operations/restore-tests/<id>/mark-failed/`
- `/operations/exports/`
- `/operations/exports/new/`
- `/operations/exports/<id>/`
- `/operations/exports/<id>/download/`
- `/operations/status/`
- `/operations/backup-policy/`
- `/operations/runbooks/`
- `/acceptance/`
- `/acceptance/packs/`
- `/acceptance/packs/new/`
- `/acceptance/packs/<id>/`
- `/acceptance/packs/<id>/start/`
- `/acceptance/packs/<id>/archive/`
- `/acceptance/cases/<id>/`
- `/acceptance/cases/<id>/pass/`
- `/acceptance/cases/<id>/fail/`
- `/acceptance/cases/<id>/block/`
- `/acceptance/cases/<id>/skip/`
- `/acceptance/cases/<id>/evidence/upload/`
- `/acceptance/evidence/<id>/download/`
- `/acceptance/evidence/<id>/verify/`
- `/acceptance/evidence/<id>/reject/`
- `/acceptance/runs/`
- `/acceptance/runs/<id>/`
- `/acceptance/reports/`
- `/acceptance/policy/`
- `/ledger/`
- `/ledger/new/`
- `/member-accounts/`
- `/member-accounts/me/`
- `/audit-log/`
- `/modules/members/`
- `/modules/contributions/`
- `/modules/ledger/`
- `/modules/bank-reconciliation/`
- `/modules/monthly-close/`
- `/modules/statements/`
- `/modules/documents/`
- `/modules/governance/`
- `/modules/withdrawals/`
- `/modules/reports/`
- `/modules/audit-log/`
- `/modules/settings/`
- Future placeholders: external members, tax-supporting exports, external integrations

## NobleUI Assets

The NobleUI `template/assets` folder is integrated at:

```text
static/nobleui/
```

The Django templates reference NobleUI CSS, JS, fonts, Feather icons, ApexCharts, and image assets through `{% static %}`. A few original `demo_1` HTML files are retained under `docs/nobleui-reference/` as source-layout references only.

Milestone 24 branding assets are local static files:

```text
static/images/brand/fpf_logo.png
static/images/brand/favicon-512.png
static/videos/login_background.mp4
```

The sidebar uses `#7D77F5` as the primary background colour, with a white active item state. Milestone 25(a) uses the local MP4 as the login background video with a `#7D77F5` fallback/overlay and reduced-motion handling.

## Static Files

For production-like collection:

```powershell
python manage.py collectstatic
```

WhiteNoise is available for static file serving. Set `DJANGO_USE_WHITENOISE=True` for production-like app-served static files, or serve static/media through a reverse proxy or object storage as the project matures.

## Production Notes

Before production:

- Set `DJANGO_DEBUG=False`
- Use a strong `DJANGO_SECRET_KEY`
- Set `DJANGO_ALLOWED_HOSTS`
- Set secure cookie flags to `True`
- Put the app behind HTTPS
- Set `SECURITY_DEVELOPMENT_2FA_BYPASS=False`
- Run `python manage.py security_status`
- Run `python manage.py operations_status`
- Protect media files behind authenticated download routes
- Configure PostgreSQL, media, backup, and export volumes
- Run and verify database/media/full backups before live use
- Keep `EMAIL_BACKEND` on console/file backend until a reviewed SMTP provider is configured
- Use `APP_BASE_URL` for the public HTTPS app URL before sending real emails
- Read `docs/backup-restore-and-deployment.md`

## Milestone 15: Investment Risk Controls

Milestone 15 adds investment allocation limits, stale valuation monitoring, governance-linked policy exceptions, pre-posting risk checks, and pre-month-close investment risk checks.

The system does not make investment decisions automatically and does not provide financial advice. It flags policy breaches and records governance evidence. Governance-approved exceptions are evidence records only; they are not suitability advice. Closed monthly valuations and published statements are not rewritten.

Main pages:

- `/investments/risk/`
- `/investments/risk/policy/`
- `/investments/risk/checks/`
- `/investments/risk/reviews/`
- `/investments/risk/exceptions/`
- `/investments/risk/reports/`

Commands:

```powershell
python manage.py seed_milestone15_demo
python manage.py run_investment_risk_review --fund "First Principal Fund"
python manage.py run_investment_risk_review --fund "First Principal Fund" --review-type ad_hoc --as-of 2026-06-20 --fail-on-critical
python manage.py expire_investment_policy_exceptions --as-of 2026-06-20
```

See `docs/investment-risk-controls.md` for policy workflow, allocation checks, stale valuation rules, governance exceptions, monthly close integration, permissions, and reports.

## Milestone 16: Portfolio Performance Reporting

Milestone 16 adds portfolio performance periods, asset performance records, member performance summaries, data-quality warnings, auditable performance decisions, CSV reports, and member-safe published summaries.

Performance reports are based only on approved internal data: closed monthly valuations, approved investment valuations/snapshots, posted investment transactions, member monthly snapshots, and existing ledger/unit data. The app does not fetch external market data, does not provide investment advice, and does not provide tax advice. Reported return is not guaranteed, member gain/loss is informational only, and closed valuations or published statements are not rewritten.

Main pages:

- `/performance/`
- `/performance/periods/`
- `/performance/periods/new/`
- `/performance/periods/<id>/`
- `/performance/periods/<id>/assets/`
- `/performance/periods/<id>/members/`
- `/performance/reports/`
- `/my/performance/`

Commands:

```powershell
python manage.py seed_milestone16_demo
python manage.py calculate_portfolio_performance --fund "First Principal Fund" --start 2026-01-01 --end 2026-03-31 --period-type quarterly
python manage.py calculate_portfolio_performance --fund "First Principal Fund" --start 2026-01-01 --end 2026-03-31 --period-type quarterly --review --publish --accept-critical-warnings --reason "Founder Admin reviewed warnings."
python manage.py reconcile_performance_reports
```

See `docs/portfolio-performance-reporting.md` for calculation basis, workflow, permissions, data-quality warnings, member-visible summaries, reports, commands, and limitations.

## Milestone 17: Notification and Email Workflow

Milestone 17 adds local-first notification and email workflow foundations: templates, queued messages, member preferences, notification policy settings, immutable event logs, outbox send/retry/cancel actions, reminder commands, CSV reports, and member-only notification pages.

No real SMTP provider is required. Development uses the Django console backend by default, or the file backend if configured. Emails link to secure app pages and do not attach statement PDFs, evidence, bank files, or private member data.

Main pages:

- `/notifications/`
- `/notifications/outbox/`
- `/notifications/templates/`
- `/notifications/policy/`
- `/notifications/events/`
- `/notifications/reports/`
- `/my/notifications/`
- `/my/notification-preferences/`

Commands:

```powershell
python manage.py seed_notification_templates
python manage.py seed_milestone17_demo
python manage.py send_queued_notifications --limit 100
python manage.py retry_failed_notifications --limit 100
python manage.py generate_due_reminders --as-of 2026-06-20
python manage.py notification_status
```

See `docs/notification-email-workflow.md` for email backend settings, workflow hooks, permissions, commands, and safety rules.

## Milestone 18: Loan Module Foundation

Milestone 18 adds manual/off-system loan products, applications, guarantors, approvals, accounts, disbursement evidence, repayment schedules, repayment posting, protected evidence downloads, CSV reports, and reconciliation checks.

Loan approval does not send money or post ledger entries. Disbursement and repayment posting are explicit actions through immutable ledger services. Reversals create correction ledger records and immutable decision history rather than deleting posted records.

Main pages:

- `/loans/`
- `/loans/products/`
- `/loans/applications/`
- `/loans/accounts/`
- `/loans/policy/`
- `/loans/reports/`
- `/my/loans/`
- `/my/loan-guarantees/`

Commands:

```powershell
python manage.py seed_milestone18_demo
python manage.py generate_loan_repayment_schedules
python manage.py reconcile_loan_accounts
```

See `docs/loan-module-foundation.md`.

## Milestone 19: Loan Arrears And Controls

Milestone 19 adds arrears detection, guarantor exposure tracking, repayment reminders, collection notes, restructure requests, write-off requests, loan-control policy settings, immutable loan-control decisions, loan-control CSV reports, month-close checklist integration, and member statement loan-control summaries.

Arrears detection does not mutate ledger transactions. Restructure approval does not alter schedules until an explicit implementation action. Write-off approval does not post ledger entries until an explicit Founder Admin posting action. Write-off reversals create correction ledger transactions.

Main pages:

- `/loans/risk/`
- `/loans/risk/policy/`
- `/loans/risk/reports/`
- `/loans/arrears/`
- `/loans/guarantor-exposure/`
- `/loans/reminders/`
- `/loans/restructures/`
- `/loans/writeoffs/`
- `/my/loans/arrears/`
- `/my/loans/guarantor-exposure/`
- `/my/loans/restructures/`
- `/my/loans/writeoffs/`

Commands:

```powershell
python manage.py seed_milestone19_demo
python manage.py detect_loan_arrears --as-of 2026-06-30 --fund "First Principal Fund"
python manage.py recalculate_guarantor_exposures --fund "First Principal Fund"
python manage.py generate_loan_reminders --as-of 2026-06-30
python manage.py reconcile_loan_controls --fund "First Principal Fund"
```

See `docs/loan-arrears-and-controls.md`.

## Milestone 20: Member Distributions And Profit Allocations

Milestone 20 adds member distribution/profit allocation recording. Distribution activity remains manual and off-system: the app records policy controls, declarations, entitlement calculations, approval/review decisions, immutable ledger posting, payment evidence, completion status, member-visible entitlements, reports, and reversal-safe corrections.

The default terminology is "member distribution" or "profit allocation". The system does not decide whether a payment is legally a dividend, does not provide tax advice, does not withhold tax automatically, does not send money, and does not redeem member units.

Main pages:

- `/distributions/`
- `/distributions/declarations/`
- `/distributions/declarations/new/`
- `/distributions/policy/`
- `/distributions/reports/`
- `/my/distributions/`

Commands:

```powershell
python manage.py seed_milestone20_demo
python manage.py calculate_distribution_entitlements --reference FPF-DIST-M20-CALC
python manage.py reconcile_distributions --fund "First Principal Fund"
```

See `docs/member-distributions.md`.

## Milestone 21: Tax-Supporting Export Packs

Milestone 21 adds source-data reporting periods, information-only member annual summaries, year-end checklist records, protected accountant/auditor/member ZIP export packs, export pack manifests, checksums, protected downloads, CSV reporting, notification hooks, and audit/decision timelines.

The app does not calculate tax liability, provide tax advice, withhold tax, file returns, submit regulatory records, or integrate with external accounting/government systems. Export packs are source-data packs only.

Main pages:

- `/reporting/`
- `/reporting/periods/`
- `/reporting/summaries/`
- `/reporting/export-packs/`
- `/reporting/policy/`
- `/reporting/reports/`
- `/reporting/my/summaries/`

Commands:

```powershell
python manage.py seed_milestone21_demo
python manage.py prepare_reporting_period --start-date 2026-01-01 --end-date 2026-12-31 --title "2026 Reporting Period"
python manage.py generate_member_annual_summaries --period-reference RPT-...
python manage.py generate_export_pack --period-reference RPT-... --pack-type accountant_pack
python manage.py generate_export_pack --period-reference RPT-... --pack-type auditor_pack
python manage.py generate_export_pack --period-reference RPT-... --pack-type member_pack --member-email founder.member1@firstprincipalfund.local
python manage.py reconcile_export_packs --period-reference RPT-...
```

See `docs/tax-supporting-export-packs.md`.

## Milestone 22: Data Quality And Integrity Center

Milestone 22 adds a read-only Integrity Center with integrity policy settings, check definitions, run history, issue lifecycle, immutable issue decisions, CSV reports, notification hooks, and configurable workflow blocking for unresolved critical issues.

Integrity checks do not auto-fix source records, mutate posted ledger transactions, rewrite closed monthly valuations, rewrite published statements, or perform destructive cleanup. Fixes must use the owning module workflow.

Main pages:

- `/integrity/`
- `/integrity/runs/`
- `/integrity/checks/`
- `/integrity/issues/`
- `/integrity/policy/`
- `/integrity/reports/`

Commands:

```powershell
python manage.py seed_integrity_checks
python manage.py seed_milestone22_demo
python manage.py run_integrity_checks
python manage.py run_integrity_checks --category contributions
python manage.py integrity_status
python manage.py reconcile_all
```

See `docs/data-quality-and-integrity-center.md`.

## Milestone 23: Integrity Remediation And Operational Sign-Off

Milestone 23 adds the operational layer around Integrity Center issues: remediation plans, linked issues, tasks, protected evidence, reviewer sign-off, exceptions with expiry/revocation, SLA/ageing support, pre-live readiness gates, operational sign-off checklists, immutable remediation decisions, dashboard cards, notifications, and CSV reports.

The Remediation Center does not auto-fix financial records, mutate posted ledger transactions, rewrite closed valuations, rewrite published statements, or perform destructive cleanup. Actual fixes must still happen through the relevant controlled module workflow.

Main pages:

- `/remediation/`
- `/remediation/plans/`
- `/remediation/exceptions/`
- `/remediation/signoff/`
- `/remediation/policy/`
- `/remediation/reports/`

Commands:

```powershell
python manage.py seed_milestone23_demo
python manage.py refresh_remediation_slas
python manage.py expire_remediation_exceptions
python manage.py run_pre_live_readiness_gate
python manage.py remediation_status
```

In Docker:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone23_demo
docker compose exec web python manage.py refresh_remediation_slas
docker compose exec web python manage.py run_pre_live_readiness_gate --format json
docker compose exec web python manage.py remediation_status
docker compose exec web python manage.py test fund.tests_milestone23
```

See `docs/integrity-remediation-and-operational-signoff.md`.

## Milestone 24: Operational Polish And Acceptance Testing

Milestone 24 adds Phase 2 operational polish, local branding, acceptance packs, route permission checks, clean local pilot dataset tooling, and runbook documentation. It does not add new financial modules, automated repairs, destructive cleanup, source-data mutation, tax advice, investment advice, payment APIs, Open Banking, or Direct Debit.

Branding:

- Logo: `static/images/brand/fpf_logo.png`
- Favicon: `static/images/brand/favicon-512.png`
- Sidebar background: `#7D77F5`
- Active/current sidebar item: white background

Bug fixes and navigation:

- `/ledger/` now renders fund-level ledger transactions without trying to access a missing member object.
- `/phase1/` and related legacy routes now return HTTP 410 and are no longer linked from the sidebar.
- The current operational flow is `/integrity/`, `/remediation/`, `/remediation/signoff/`, `/operations/runbooks/`, and `/acceptance/`.

Main pages:

- `/acceptance/`
- `/acceptance/packs/`
- `/acceptance/packs/new/`
- `/acceptance/runs/`
- `/acceptance/reports/`
- `/acceptance/policy/`
- `/operations/runbooks/`

Docker/PostgreSQL commands:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone24_demo
docker compose exec web python manage.py seed_acceptance_packs
docker compose exec web python manage.py seed_clean_pilot_dataset --dry-run
docker compose exec web python manage.py seed_clean_pilot_dataset --fund "First Principal Fund"
docker compose exec web python manage.py route_permission_check --fail-on-error
docker compose exec web python manage.py route_permission_check --format json --export-csv
docker compose exec web python manage.py acceptance_status
docker compose exec web python manage.py test fund.tests_milestone24
```

SQLite smoke-test commands:

```powershell
$env:DATABASE_URL = "sqlite:///db.sqlite3"
$env:USE_SQLITE_FOR_TESTS = "True"
python manage.py check
python manage.py test fund.tests_milestone24
```

Manual acceptance workflow:

1. Log in as `founder.admin@firstprincipalfund.local`.
2. Open `/acceptance/`.
3. Open `/acceptance/packs/` and review the seeded packs.
4. Start a pack, open a case, and mark it passed, failed, blocked, or skipped.
5. Upload evidence to a case, then verify or reject it as a Founder Admin.
6. Run `route_permission_check --fail-on-error` and review the stored route check run.
7. Open `/acceptance/reports/` for the CSV-style acceptance report.

Clean pilot data is local/demo-only. It is explicit and idempotent, does not delete immutable financial history, and does not rewrite posted ledger transactions, closed valuations, published statements, audit logs, governance records, or remediation records.

See `docs/operational-polish-and-acceptance-testing.md`.

## Milestone 25(a): UI/UX Refinement

Milestone 25(a) adds UI polish only. It does not implement Production Simulation, Local Pilot Sign-Off Pack, new financial modules, automated repairs, destructive cleanup, source-data mutation, payment APIs, Open Banking, Direct Debit, tax advice, investment advice, or AI decision-making.

Main UI changes:

- `/accounts/login/` uses `static/videos/login_background.mp4` as a fixed full-page local muted/autoplay/looping/playsinline background video behind the split login card, with a readable overlay and reduced-motion fallback.
- The login video has no controls, uses `controlsList="nodownload noremoteplayback"`, `disablePictureInPicture`, `pointer-events: none`, and login-page context-menu suppression to prevent ordinary right-click/download UI. A browser-served static video cannot be made impossible to download by a determined user with developer tools or network access.
- Sidebar branding shows the local logo and `FPFund`; ordinary members see member-safe navigation only.
- Header search posts to `/search/` and returns only records the current user may view.
- `/modules/settings/` stores a per-user Light, Dark, or System theme preference in `accounts.UserPreference`.
- Representative dashboard/module metric cards link to their source pages only when that route is permitted.
- The dashboard NAV chart reads closed `MonthlyValuation` records and shows an empty state when none exist.
- Authenticated internal pages include a floating Home button back to `/dashboard/`.

Docker/PostgreSQL commands:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone25a_demo
docker compose exec web python manage.py ui_polish_status
docker compose exec web python manage.py route_permission_check --fail-on-error
docker compose exec web python manage.py test fund.tests_milestone25a
docker compose exec web python manage.py test
```

SQLite smoke-test commands:

```powershell
$env:DATABASE_URL = "sqlite:///db.sqlite3"
$env:USE_SQLITE_FOR_TESTS = "True"
python manage.py check
python manage.py migrate
python manage.py seed_milestone25a_demo
python manage.py ui_polish_status
python manage.py test fund.tests_milestone25a
```

Manual UI checks:

1. Log in at `/accounts/login/` and confirm the local video background, `#7D77F5` panel fallback, and readable 0.9-opacity card.
2. Open `/dashboard/`; check clickable metrics, closed-valuation NAV data or empty state, sidebar `FPFund`, and the floating Home button on another page.
3. Search from the header and `/search/` as Founder Admin and Founder Member; confirm results differ by permission.
4. Open `/modules/settings/`, set Dark, Light, and System theme options, and confirm the preference persists.
5. Confirm `/ledger/` still renders and `/phase1/` still returns HTTP 410.

See `docs/operational-polish-and-acceptance-testing.md`.

## Milestone 25(b): Production Simulation And Local Pilot Sign-Off

Milestone 25(b) is local production simulation and sign-off only. It does not deploy a VPS, provision production servers, change DNS, automate SSL, send payments, repair data, or mutate financial source records.

Docker/PostgreSQL commands:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone25b_demo
docker compose exec web python manage.py run_production_simulation
docker compose exec web python manage.py production_simulation_status
docker compose exec web python manage.py go_no_go_check
docker compose exec web python manage.py generate_simulation_archive
docker compose exec web python manage.py test fund.tests_milestone25b
docker compose exec web python manage.py test
```

Manual workflow:

1. Open `/production-simulation/`.
2. Open `/production-simulation/runs/` and review or create a run.
3. Run simulation checks from a run detail page.
4. Open `/production-simulation/signoff-packs/` and complete role-based sign-off items.
5. Generate the evidence archive from a run detail page and download it through the protected archive route.
6. Open `/production-simulation/go-no-go/` and record the internal readiness decision.

See `docs/production-simulation-and-local-pilot-signoff.md`.

## Milestone 26: Production Deployment Hardening

Milestone 26 prepares the app for a later staging/VPS deployment. It does not deploy a VPS, provision a production server, change DNS, issue SSL certificates, send payments, repair data, or mutate financial source records.

Key routes:

```text
/health/
/deployment-hardening/
/deployment-hardening/preflight/
/deployment-hardening/settings/
/deployment-hardening/reports/
/deployment-hardening/runbook/
```

Docker/PostgreSQL commands:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone26_demo
docker compose exec web python manage.py production_settings_check
docker compose exec web python manage.py production_preflight --environment staging
docker compose exec web python manage.py email_preflight
docker compose exec web python manage.py protected_media_check
docker compose exec web python manage.py deployment_hardening_status
docker compose exec web python manage.py route_permission_check --fail-on-error
docker compose exec web python manage.py test fund.tests_milestone26
docker compose exec web python manage.py test
```

Production-like configuration files:

```text
first_principal_fund.settings_prod
.env.production.example
.env.staging.example
docker-compose.prod.yml
deployment/Caddyfile.example
deployment/scripts/
```

Use `first_principal_fund.settings_prod` only with real environment variables. It fails fast if critical secrets/settings are missing, disables the development 2FA bypass, enables secure cookie/HTTPS settings, and rejects console/locmem email backends.

See `docs/production-deployment-hardening.md`.

## Milestone 27: Staging Deployment Dry Run And GitHub Source Handoff

Milestone 27 rehearses staging deployment readiness locally. It does not deploy a VPS, provision infrastructure, change DNS, issue SSL certificates, expose external users, or mutate financial source records.

Key routes:

```text
/staging-deployment/
/staging-deployment/profiles/
/staging-deployment/dry-runs/
/staging-deployment/reports/
/staging-deployment/runbook/
```

Docker/PostgreSQL commands:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone27_demo
docker compose exec web python manage.py git_source_handoff_check
docker compose exec web python manage.py staging_env_template_check
docker compose exec web python manage.py staging_deployment_dry_run --profile "Local Staging Dry Run" --generate-archive
docker compose exec web python manage.py generate_staging_artifact --latest
docker compose exec web python manage.py staging_deployment_status
docker compose exec web python manage.py test fund.tests_milestone27
docker compose exec web python manage.py test
```

Forbidden tracked files include `.env`, `.env.production`, `.env.staging`, `.sqlite_deps/`, `.verify_deps/`, `.local_deps/`, `db.sqlite3`, `*.sqlite3`, `media/`, `protected/`, `backups/`, `exports/`, `*.zip`, `__pycache__/`, `.venv/`, and `node_modules/`. Placeholder env examples are allowed.

The evidence archive is generated as a protected staging artifact and excludes secrets, database dumps, protected media contents, backups, exports, and member-sensitive data by default.

The development Docker image includes `git` for source-handoff checks. Production preflight uses the latest staging handoff summary by default; run `git_source_handoff_check` for the full scan, or set `RUN_GIT_SOURCE_HANDOFF_IN_PREFLIGHT=True` when intentionally running it inside `production_preflight`.

See `docs/staging-deployment-dry-run.md`.

## Milestone 28: Staging Readiness Blocker Resolution

Milestone 28 records local staging readiness blockers, source handoff snapshots, large login-video handling decisions, protected readiness packs, and readiness gate output. It does not deploy infrastructure, rewrite Git history, compress or move large files, expose external users, or mutate financial source records.

Key routes:

```text
/staging-readiness/
/staging-readiness/blockers/
/staging-readiness/source-handoff/
/staging-readiness/packs/
/staging-readiness/reports/
/staging-readiness/runbook/
```

Docker/PostgreSQL commands:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone28_demo
docker compose exec web python manage.py source_handoff_snapshot
docker compose exec web python manage.py staging_readiness_scan
docker compose exec web python manage.py large_static_asset_decision --decision keep_in_git
docker compose exec web python manage.py generate_staging_readiness_pack --generate-archive
docker compose exec web python manage.py staging_readiness_gate
docker compose exec web python manage.py staging_readiness_status
docker compose exec web python manage.py test fund.tests_milestone28
```

See `docs/staging-readiness-blocker-resolution.md`.

## Milestone 29: Critical Readiness Blocker Closure

Milestone 29 adds the Readiness Closure Center for evidence-based blocker closure and internal staging go/no-go approval. It does not deploy a VPS, provision cloud infrastructure, change DNS, issue SSL certificates, invite external users, expose secrets, or mutate financial source records.

Key routes:

```text
/readiness-closure/
/readiness-closure/plans/
/readiness-closure/go-no-go/
/readiness-closure/reports/
/readiness-closure/runbook/
```

Docker/PostgreSQL commands:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone29_demo --generate-archive
docker compose exec web python manage.py readiness_blocker_detail --format json
docker compose exec web python manage.py create_readiness_closure_plan --seed-items --format json
docker compose exec web python manage.py execute_readiness_closure_plan --plan PLAN-... --auto-accept-local-only --format json
docker compose exec web python manage.py rerun_readiness_gate --generate-pack --format json
docker compose exec web python manage.py create_readiness_go_no_go --scope staging_readiness_only --conditional --format json
docker compose exec web python manage.py readiness_closure_status
docker compose exec web python manage.py route_permission_check --fail-on-error
docker compose exec web python manage.py test fund.tests_milestone29
```

Accepted readiness risks require reason and expiry. They are internal operational records only and are not proof of legal, tax, accounting, security, or investment readiness. Do not invite external users until real staging deployment and security validation are complete.

See `docs/critical-readiness-blocker-closure.md`.

## Milestone 30: Real Staging VPS Deployment Rehearsal

Milestone 30 adds the Staging Activation Center for real staging VPS rehearsal records, remote preflight planning, local smoke tests, non-destructive backup/restore drill evidence, protected activation archive generation, and internal staging activation go/no-go approval. It does not deploy production, change DNS, issue SSL certificates, expose external users, or store real secrets.

Key routes:

```text
/staging-activation/
/staging-activation/profiles/
/staging-activation/rehearsals/
/staging-activation/remote-checks/
/staging-activation/smoke-tests/
/staging-activation/backup-restore/
/staging-activation/approvals/
/staging-activation/reports/
/staging-activation/runbook/
```

Docker/PostgreSQL commands:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone30_demo --generate-archive
docker compose exec web python manage.py staging_deployment_rehearsal --generate-archive
docker compose exec web python manage.py staging_remote_preflight
docker compose exec web python manage.py staging_smoke_test --base-url http://localhost:8000
docker compose exec web python manage.py staging_backup_restore_drill
docker compose exec web python manage.py generate_staging_activation_archive
docker compose exec web python manage.py create_staging_activation_approval --conditional
docker compose exec web python manage.py staging_activation_status
docker compose exec web python manage.py test fund.tests_milestone30
```

Real `.env.staging`, SSH keys, passwords, tokens, SMTP passwords, database passwords, protected media, backups, exports, and generated ZIP files must stay out of the repository and evidence archives. External users remain disabled.

See `docs/real-staging-vps-deployment-rehearsal.md`.

## Milestone 31: Cloudflare Tunnel Local Access Window Mode

Milestone 31 pivots the immediate hosting path to local hosting with controlled online access windows through Cloudflare Tunnel and Cloudflare Access. It does not deploy a VPS, change DNS automatically, automate SSL, store Cloudflare tokens, start/stop tunnels, use router port forwarding, or enable always-online access.

Key routes:

```text
/local-access-windows/
/local-access-windows/profiles/
/local-access-windows/windows/
/local-access-windows/allowed-users/
/local-access-windows/preflight/
/local-access-windows/backups/
/local-access-windows/notifications/
/local-access-windows/incidents/
/local-access-windows/reports/
/local-access-windows/runbook/
```

Normal development is unchanged: `docker compose up -d`. Local-online mode requires the explicit override below; `--env-file` alone only supplies Compose interpolation values, not every container environment variable.

Docker/PostgreSQL local-online commands (keep the tunnel stopped during configuration checks):

```powershell
if (-not (Test-Path .env.local_online)) { Copy-Item .env.local_online.example .env.local_online }
# Supply local secrets privately before startup; never overwrite an existing env file.
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml up -d
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml exec web python manage.py local_online_settings_check --format json
docker compose exec web python manage.py local_access_window_preflight
docker compose exec web python manage.py local_access_window_status
```

Inspect the settings-check payload, not only its exit code. This override forwards secure-cookie, CSRF, proxy, 2FA, access-window, and storage settings while inheriting the existing database and protected volumes. M32 now enables WhiteNoise, collects static files into a dedicated volume, runs Gunicorn and binds origin ports to localhost only. It never starts a tunnel or enables additional users. Passing this gate is not approval for live access; real Cloudflare/browser checks remain operator-performed.

For a disposable demo database only, the existing `docker compose exec web python manage.py seed_milestone31_demo --generate-archive` command remains available. Do not reseed an operator's active database as part of this configuration repair. See the local-access runbook for switching back to development without deleting volumes.

Opening and closing windows records manual confirmations only:

```powershell
docker compose exec web python manage.py open_local_access_window --confirm-tunnel-running
docker compose exec web python manage.py close_local_access_window --confirm-tunnel-stopped --incidents-reviewed
docker compose exec web python manage.py generate_local_access_window_archive
```

The real `.env.local_online`, Cloudflare tokens, tunnel credentials, database files, protected media, backups, exports, and generated archives must stay out of Git. See `docs/cloudflare-tunnel-local-access-window-mode.md`.

## Milestone 32: Founder-Only Live Verification

M32 adds a protected live-verification panel under `/local-access-windows/live-verification/`, with auditable operator checks, strict non-waivable opening/closure gates and immutable Founder pilot signoff. New windows permit only `ryanzviuya@gmail.com`; historical M31 failed windows are preserved. No credentials or raw evidence files are accepted in the new checklist.

Migration: `fund.0031_founder_live_access_verification`. The local-online startup command above runs migrations and collectstatic before Gunicorn. Normal development remains unchanged. Django check and synthetic CSRF/TOTP/static tests are not manual Cloudflare evidence.

Required commands: `live_access_verification_status`, `create_founder_pilot_window`, `run_live_access_preflight`, `create_live_access_verification`, `record_live_access_check`, `complete_live_access_verification`, `create_founder_pilot_signoff`. Supporting commands: `record_founder_pilot_backup` and `begin_founder_pilot_shutdown`.

See [Founder-only pilot runbook](docs/founder-only-live-access-pilot.md) for exact commands, backup/evidence preparation, manual OTP/login/TOTP/shutdown checks and signoff. Do not mark the actual pilot passed until the operator has completed and recorded every required check. Milestone 33 is not included.

## Recommended Phase 2 Options

Recommended Phase 2 options:

- Refinements to acceptance evidence indexing/search, runbook coverage, simulation evidence indexing, and pilot sign-off reporting, without automated repairs or destructive cleanup.
- Refinements to tax-supporting export quality, accountant review workflows, and richer data-quality warnings, without tax advice or filing.
- Refinements to member distribution terminology/policy workflows, including governance-defined legal labels where appropriate, without tax or legal advice.
- Optional loan policy refinements such as approved penalty schedules or richer arrears ageing dashboards, without automated collections or external enforcement.
- Later real staging/VPS deployment using the hardened settings, GitHub source handoff evidence, reverse proxy, monitored backups, and restore drills.
- Optional real SMTP provider setup, bounced-email monitoring, and richer digest scheduling.
