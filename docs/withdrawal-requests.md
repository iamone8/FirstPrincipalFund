# Withdrawal Requests

Milestone 7 adds withdrawal request logging and approval foundations. It does not execute payouts, redeem units, post withdrawal ledger transactions, or make bank payments.

## Source Of Truth

Withdrawal estimates are based only on:

- the latest closed `MonthlyValuation`
- the member's `MemberMonthlySnapshot` for that valuation

The withdrawal services copy the official closed unit price, member units, member value, valuation year/month, and estimated payout onto the `WithdrawalRequest`. They do not recalculate NAV or member value from live ledger data.

If a member has no closed snapshot, the request can still be logged, but the estimate is blank and marked for manual review.

## Workflow

1. Member or staff creates a draft withdrawal request.
2. Member or staff submits the request.
3. Treasurer or Founder Admin marks the request under review.
4. Secretary, Treasurer, or Founder Admin can request more information.
5. Founder Admin approves, rejects, or cancels an active request with a reason.
6. Founder Admin can mark an approved request as `Payout Pending`.

`Payout Pending` is a placeholder status only. Actual payment execution, unit redemption, and ledger withdrawal posting are future work.

## Statuses

- `draft`
- `submitted`
- `under_review`
- `info_requested`
- `approved`
- `rejected`
- `cancelled_by_member`
- `cancelled_by_admin`
- `expired`
- `payout_pending`
- `paid_placeholder`

## Request Types

- `full_exit`
- `partial_withdrawal`
- `emergency_withdrawal`
- `test_scenario`

Partial requests can use either a requested amount or requested percentage. The calculated estimate is capped at the member value from the closed snapshot.

## Permissions

- Founder Admin: full withdrawal access, policy settings, approval, rejection, admin cancellation, payout-pending marker, reports.
- Treasurer: all-request view, under-review workflow, liquidity status, estimate refresh, reports.
- Secretary: all-request view and request-more-information workflow.
- Auditor: all-request and report read-only access.
- Founder Member: create, submit, cancel, and view own requests only.

## Audit And Immutability

Every status change creates an immutable `WithdrawalDecision` record. Withdrawal decisions cannot be edited or deleted.

The workflow also writes audit logs for:

- policy changes
- request creation
- estimate calculation and refresh
- submission
- review/status changes
- info requests
- approval
- rejection
- cancellation
- expiry
- payout-pending marking
- report export

## Commands

Seed demo data:

```powershell
docker compose exec web python manage.py seed_milestone7_demo
```

Expire active requests:

```powershell
docker compose exec web python manage.py expire_withdrawal_requests --as-of 2026-06-30 --actor founder.admin@firstprincipalfund.local
```

## Reports

Open `/withdrawals/reports/` for basic reports and CSV export:

- request list
- pending and under-review requests
- approved and payout-pending requests
- valuation-basis report
- decision timeline report

## Not Implemented Yet

Milestone 7 does not include actual withdrawal payment execution, bank transfers, payout disbursement, unit redemption, withdrawal ledger posting, loans, investments, dividend distributions, Open Banking, Direct Debit, live bank integrations, tax reporting, or advanced analytics.
