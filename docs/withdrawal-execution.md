# Withdrawal Execution

Milestone 13 adds the controlled execution layer that follows an approved withdrawal request. It records final calculation, unit redemption, ledger posting, manual payment evidence, completion, and reversal-safe corrections.

The application does not send money. Bank transfers, payout disbursement APIs, Open Banking, Direct Debit, and payment provider integrations remain out of scope.

## Workflow

1. A withdrawal request is approved or marked payout pending.
2. Treasurer or Founder Admin prepares a `WithdrawalExecution`.
3. The execution calculation uses the latest closed month, a selected closed month, or a governance-approved manual basis.
4. Treasurer or Founder Admin reviews the execution.
5. Founder Admin approves the execution when policy requires approval.
6. Treasurer or Founder Admin executes the redemption.
7. Execution posts a withdrawal ledger transaction and a negative unit transaction.
8. Payment is made manually outside the system.
9. Treasurer or Founder Admin uploads payment evidence.
10. Treasurer or Founder Admin verifies evidence.
11. Treasurer or Founder Admin completes the execution.
12. Founder Admin reverses a completed/executed item by creating correction transactions, not by editing history.

## Valuation Basis

Default execution uses closed `MonthlyValuation` and `MemberMonthlySnapshot` records. The statement generator and closed valuation records are not recalculated or rewritten during execution.

Manual valuation basis requires Founder Admin permission and, by default, an approved governance decision. This is intended for exceptional cases only.

## Ledger And Units

Executing a redemption creates:

- A posted `LedgerTransaction` with transaction type `withdrawal` and direction `outflow`.
- A `UnitTransaction` with transaction type `units_redeemed` and negative units.
- An updated `MemberAccount.total_units`.

Reversal creates:

- A reversal ledger transaction through the existing reversal service.
- A positive unit adjustment restoring the redeemed units.
- An audit log and immutable execution decision record.

Posted ledger transactions and executed financial fields must not be edited directly.

## Payment Evidence

Payment evidence can be an internal note, bank transfer receipt, bank statement line reference, signed member confirmation, or other controlled record. Evidence files are stored under media but served only through protected routes.

Completion requires verified payment evidence by default.

## Permissions

- Founder Admin: full execution, policy, completion, cancellation, and reversal permissions.
- Treasurer: prepare, review, execute, upload evidence, verify evidence, and complete where policy allows.
- Secretary: read-only access for governance-linked withdrawal context.
- Auditor: read-only access.
- Founder Member: own withdrawal executions only.
- Applicant: no execution access.

## Commands

```powershell
docker compose exec web python manage.py seed_milestone13_demo
docker compose exec web python manage.py reconcile_withdrawal_executions
```

Use `--fail-on-issues` with the reconciliation command in CI-style checks:

```powershell
docker compose exec web python manage.py reconcile_withdrawal_executions --fail-on-issues
```

## Manual Test Path

1. Run `docker compose exec web python manage.py seed_milestone13_demo`.
2. Log in as `founder.admin@firstprincipalfund.local`.
3. Open `/withdrawals/` and choose an approved or payout-pending request.
4. Click `Create Execution`.
5. Review the calculation and create the execution.
6. Open `/withdrawal-executions/<id>/`.
7. Review, approve, and execute the redemption.
8. Upload internal payment evidence after making the payment manually outside the system.
9. Verify the evidence and complete the execution.
10. For correction testing, link an approved governance decision and reverse the execution.

Members can check `/my/withdrawal-executions/` and should only see their own records.
