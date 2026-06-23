# Contribution Workflow

Milestone 3 adds scheduled monthly contribution tracking on top of the immutable ledger from Milestone 2.

## Core Rules

- Active members normally receive one contribution schedule per fund per month.
- Duplicate schedules for the same member, fund, and month are blocked.
- Expected amount defaults to the fund monthly contribution amount, currently GBP 100.
- Schedules do not move money by themselves.
- Payments are posted ledger contribution transactions created through service-layer accounting logic.
- Posted contribution transactions are linked back to schedules.
- Schedule status is recalculated from linked posted contributions.
- Corrections still use ledger reversals, not edits to posted records.

## Treasurer/Admin Monthly Workflow

1. Generate schedules from `/contributions/generate/`.
2. Review the month from `/contributions/`.
3. Open a member schedule.
4. Use `Record Payment` for a new payment or `Link Ledger Transaction` for an already posted contribution.
5. Confirm the schedule status updates to `paid`, `partial`, or remains `pending`.
6. Run missed marking from `/contributions/mark-missed/` or:

```powershell
python manage.py mark_missed_contributions --as-of 2026-06-30
```

## Partial And Overpaid Contributions

If a member owes GBP 100 and pays GBP 40, the schedule is `partial` with GBP 60 outstanding.

If a later GBP 60 payment is linked, the schedule becomes `paid` with GBP 0 outstanding.

If the member pays GBP 120, the schedule becomes `paid`, outstanding remains GBP 0, and the schedule shows GBP 20 overpaid. Carry-forward to future months is intentionally not implemented in Milestone 3.

## Waived, Cancelled, And Missed

- Waived schedules require a reason and audit log.
- Cancelled schedules require a reason and audit log.
- Missed schedules are marked when the due date has passed and linked posted payments are less than expected.
- Penalties are intentionally not implemented in Milestone 3.

## Member View

Members can open `/my/contributions/` to see their own contribution history, current-month expected amount, amount paid, outstanding amount, and payment status. Members cannot view other members' private contribution schedules.

## Not In Milestone 3

Milestone 3 does not include bank CSV import, reconciliation, monthly close, PDF statements, loans, investments, withdrawals, dividend distributions, Direct Debit, Open Banking, penalties, or advanced reports.
