# Phase 1 Live Pilot Readiness

Milestone 12 is the final Phase 1 readiness layer for First Principal Fund. It does not add payment execution, withdrawal execution, loans, investments, dividends, tax reporting, Open Banking, Direct Debit, live bank integrations, advanced analytics, or member communication workflows.

Milestone 24 deprecates the active `/phase1/` UI. The old routes now return HTTP 410 and are retained only to make stale bookmarks fail clearly. Use `/integrity/`, `/remediation/`, `/remediation/signoff/`, `/operations/runbooks/`, and `/acceptance/` for the current Phase 2 operational readiness workflow.

## Purpose

Use this milestone to prepare a controlled three-founder pilot:

- Seed and review readiness checks.
- Seed and follow the first-month pilot runbook.
- Track QA and pilot issues.
- Run a conservative demo-data reset dry-run.
- Set up real founder profiles and member accounts without creating financial transactions.
- Run a read-only workflow check.
- Export acceptance reports.

## Commands

Seed readiness checks:

```powershell
docker compose exec web python manage.py seed_phase1_readiness
```

Seed the first-month runbook:

```powershell
docker compose exec web python manage.py seed_pilot_runbook
```

Seed all Milestone 12 demo readiness data:

```powershell
docker compose exec web python manage.py seed_milestone12_demo
```

Run the read-only workflow check:

```powershell
docker compose exec web python manage.py run_phase1_workflow_check
```

Run safe live-pilot preparation as a dry-run:

```powershell
docker compose exec web python manage.py prepare_live_pilot --keep-admin founder.admin@firstprincipalfund.local
```

Run a confirmed conservative reset only after reviewing the dry-run:

```powershell
docker compose exec web python manage.py prepare_live_pilot --keep-admin founder.admin@firstprincipalfund.local --confirm
```

If the environment is production-like, confirmed reset is blocked unless an explicit extra flag is supplied:

```powershell
docker compose exec web python manage.py prepare_live_pilot --keep-admin founder.admin@firstprincipalfund.local --confirm --allow-production-reset
```

Set up the three-founder pilot:

```powershell
docker compose exec web python manage.py setup_founder_pilot --fund-name "First Principal Fund" --admin-email admin@example.com --founder-email founder1@example.com --founder-email founder2@example.com
```

The setup command is idempotent. It creates or updates users, profiles, member accounts, roles, and required acknowledgements. It does not create contributions, ledger transactions, bank movements, or withdrawal execution records.

## UI Workflow

The original Milestone 12 UI routes are deprecated and now return HTTP 410:

- `/phase1/`
- `/phase1/readiness/`
- `/phase1/runbook/`
- `/phase1/issues/`
- `/phase1/reset/`
- `/phase1/founder-setup/`
- `/phase1/reports/`

Use the current Phase 2 workflow instead:

- `/integrity/`
- `/remediation/`
- `/remediation/signoff/`
- `/operations/runbooks/`
- `/acceptance/`

Auditor remains read-only in the current Integrity, Remediation, Operations, and Acceptance workflows. Ordinary members and applicants cannot access internal acceptance or operations pages.

## First-Month Runbook

1. Run the full test suite.
2. Run `security_status`.
3. Run `operations_status`.
4. Create and verify database/media backups.
5. Confirm 2FA enforcement and protected downloads.
6. Confirm three founder users, profiles, acknowledgements, and member accounts.
7. Generate contribution schedules.
8. Record the first contribution through the existing ledger/unit services.
9. Import or match bank CSV evidence.
10. Prepare and close the month.
11. Generate, review, publish, and download statements.
12. Run a request-only withdrawal test and confirm no payout or ledger withdrawal occurs.
13. Export ledger/statements and record restore-test evidence.
14. Record meeting minutes, review pilot issues, update readiness checks, and decide Phase 2 priority.

## Final Acceptance Checklist

- Critical readiness checks are passed or explicitly accepted as risk.
- High/critical pilot issues are closed, deferred with notes, or accepted as risk.
- All Founder Admin/Treasurer/Secretary/Auditor 2FA expectations are met.
- Backup, export, restore procedure, and disaster recovery docs are reviewed.
- Required governance documents are current.
- Required acknowledgements are assigned and complete.
- Dashboard/login/contributions/ledger/bank/monthly close/statements/withdrawals/governance/onboarding/security/operations routes pass smoke checks.
- Known limitations are reviewed by founders.

## Safe Reset Rules

The reset foundation is conservative:

- Dry-run is the default and does not change data.
- Confirmed reset requires `--confirm`.
- Production-like settings require `--allow-production-reset`.
- The selected Founder Admin is preserved.
- Immutable ledger records, statement files, bank import files, and governance uploads are not deleted.
- Demo users may be deactivated and demo backup records may be archived.
- Every run creates a `ResetRunRecord` and an audit log.

## Known Limitations

Phase 1 still does not execute real withdrawals, bank payouts, loans, investments, dividends, tax reporting, Open Banking, Direct Debit, live payment integrations, or member communication workflows.

## Recommended Phase 2 Options

Phase 2 should choose one controlled expansion:

- Withdrawal execution and unit redemption with payment evidence.
- Loan module foundation with approval, ledger posting, repayment schedule, and risk controls.
- Investment tracking foundation without live broker integration.
- Notification/email delivery workflow for existing events.
- Production deployment hardening with a real WSGI/ASGI server, reverse proxy, monitored backups, and restore drills.
