# Monthly Close And Valuation

Milestone 5 adds monthly valuation, member snapshots, and month-close controls. The close workflow creates valuation records and snapshot records. It does not rewrite posted ledger transactions, bank lines, contribution records, or historical unit transactions.

## Monthly Valuation

Each active monthly valuation belongs to one fund, year, and month.

The valuation stores:

- Opening and closing NAV
- Contribution, expense, income, and adjustment totals
- Opening and closing units
- Units issued and redeemed
- Opening and closing unit price
- Contribution schedule totals
- Reconciliation status summary
- Close status and approval timestamps

Closed values become the official month-end basis for future statements.

## NAV Calculation

Opening NAV is calculated from signed posted/reversed ledger activity before the month starts.

Closing NAV is calculated from signed posted/reversed ledger activity up to the month end.

The close process reads ledger records but does not edit posted ledger history.

## Unit Price Calculation

Closing unit price is:

```text
closing NAV / closing units
```

If closing units are zero, the unit price defaults to `1.000000`.

All money, NAV, unit, and unit-price calculations use `Decimal`.

## Member Monthly Snapshots

Member snapshots are generated from valuation data and unit transactions. A snapshot stores member opening units, units issued, closing units, contributions, closing unit price, and closing value.

Member closing value is:

```text
member closing units * closing unit price
```

Snapshots are the future data source for member statements. PDF and Excel statements are intentionally not implemented in Milestone 5.

## Checklist

The checklist is refreshed during preparation and checks:

- Contribution schedules generated
- Contribution schedules reviewed
- No pending contribution schedules
- Missed/partial contributions reviewed
- Bank imports reviewed
- Reconciliation exists
- Reconciliation reconciled
- No unmatched bank lines
- Ledger reviewed
- Audit log reviewed
- Member snapshots generated

Ledger and audit log review are manual checklist items. Milestone 5 uses checklist notes as the review evidence. Missed/partial contribution review uses schedule notes as the current placeholder until a dedicated reviewed flag is added later.

## Workflow

1. Prepare the month from `/monthly-close/new/` or `python manage.py prepare_monthly_close`.
2. Review NAV components, contribution totals, reconciliation status, and snapshots.
3. Review the checklist.
4. Mark ledger and audit log review items.
5. Mark ready for review when the checklist is clean.
6. Founder Admin closes the month.
7. Founder Admin may override checklist warnings with a reason.
8. Founder Admin may reopen a closed month with a reason.

## Commands

Prepare a close:

```powershell
python manage.py prepare_monthly_close --year 2026 --month 6 --mark-reviewed
```

Close a clean month:

```powershell
python manage.py close_month --year 2026 --month 6 --reason "June month-end close"
```

Close with override:

```powershell
python manage.py close_month --year 2026 --month 6 --override --reason "Approved with known checklist warnings"
```

Seed demo data:

```powershell
python manage.py seed_milestone5_demo
```

## Permissions

- Founder Admin: prepare, refresh, close, override, reopen, cancel, view reports, and view all snapshots.
- Treasurer: prepare, refresh, generate snapshots, mark ready for review, and view close records.
- Auditor: read-only access to valuations, checklists, snapshots, reports, and audit logs.
- Founder Member: own closed monthly snapshots only.
- Secretary: no Milestone 5 financial modification permissions.

## Not In Milestone 5

Milestone 5 does not include PDF member statements, Excel statement packs, loans, investments, withdrawals, dividends, Open Banking, Direct Debit, live bank integrations, or advanced analytics.
