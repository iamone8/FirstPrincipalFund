# Data Quality And Integrity Center

Milestone 22 adds a read-only Integrity Center for detecting data quality issues across the existing First Principal Fund modules.

Integrity checks never repair source records automatically, never mutate posted ledger transactions, and never rewrite closed monthly valuations or published statements. Corrections must happen through the owning module workflow, such as contribution linking, bank reconciliation, statement regeneration/voiding, loan controls, distribution reversal, or governance evidence.

## Main Pages

- `/integrity/`
- `/integrity/runs/`
- `/integrity/runs/new/`
- `/integrity/checks/`
- `/integrity/issues/`
- `/integrity/policy/`
- `/integrity/reports/`

Founder Admin, Treasurer, Secretary, Loans Officer, Investment Officer, and Auditor can view relevant Integrity Center pages. Auditor is read-only. Ordinary members cannot access the internal Integrity Center.

## Commands

```powershell
python manage.py seed_integrity_checks
python manage.py seed_milestone22_demo
python manage.py run_integrity_checks
python manage.py run_integrity_checks --category contributions
python manage.py integrity_status
python manage.py reconcile_all
```

In Docker:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone22_demo
docker compose exec web python manage.py run_integrity_checks
docker compose exec web python manage.py integrity_status
docker compose exec web python manage.py test fund.tests_milestone22
```

## Issue Lifecycle

Integrity issues use these statuses:

- `open`
- `in_review`
- `resolved`
- `accepted_risk`
- `false_positive`
- `deferred`
- `archived`

Duplicate generation is controlled by `duplicate_key`. If the same unresolved issue is detected again, the existing issue is updated and its occurrence count is increased instead of creating spam duplicates.

All issue state changes create immutable `IntegrityIssueDecision` records and audit logs.

## Blocking Policy

Critical open, in-review, or deferred issues can block configured workflows:

- month close
- statement publication
- withdrawal execution
- loan disbursement posting
- distribution posting
- investment posting

The active `IntegrityPolicySetting` controls which workflows are blocked. Critical accepted-risk issues do not block once accepted through the required workflow.

If policy requires governance linkage, accepting a critical risk requires a Founder Admin, a reason, and a linked governance decision.

## Representative Checks

Milestone 22 seeds checks for:

- ledger reference/member linkage
- member accounts
- contribution schedules and posted ledger links
- bank reconciliation and unmatched lines
- month close snapshots/checklist evidence
- statement PDF/publication consistency
- withdrawal execution payment evidence
- governance-linked accepted risks
- onboarding conversion gaps
- privileged 2FA and active lockouts
- stale verified backups
- investment valuations, postings, and risk controls
- performance warnings
- failed notifications
- loan schedules, disbursement ledger links, and arrears controls
- distribution ledger links
- reporting export pack manifests

## Non-Goals

Milestone 22 does not implement automated repairs, destructive cleanup, AI decisions, investment advice, tax advice, bank actions, Open Banking, Direct Debit, external accounting integrations, or payment provider integrations.
