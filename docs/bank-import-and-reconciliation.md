# Bank Import And Reconciliation

Milestone 4 adds bank CSV import and reconciliation foundation. Imported bank lines are evidence records. They do not mutate the immutable ledger, issue units, or update contribution schedules until a Founder Admin or Treasurer confirms a match/payment action.

## CSV Format

The sample file is `docs/sample-bank-statement.csv`.

Required columns:

- Transaction date
- Description
- Amount

Optional columns:

- Reference
- Value date
- Balance
- Currency

Supported date formats include `YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY`, `DD.MM.YYYY`, and `MM/DD/YYYY`.

Amounts use `Decimal`. Positive amounts mean money entering the fund. Negative amounts mean money leaving the fund.

## Import Workflow

1. Open `/bank/imports/upload/`.
2. Choose a bank account and CSV file.
3. Map CSV columns manually.
4. Preview rows before import.
5. Import valid rows.

Invalid rows are skipped with visible validation errors. Duplicate rows are stored and marked `duplicate`; they are not silently deleted.

## Duplicate Detection

Each bank line gets a stable hash based on:

- Bank account
- Transaction date
- Amount
- Description
- Reference
- Balance after, when present

If a later row has the same hash, the imported line is marked duplicate and linked to the original line.

## Matching

Treasurer/Admin can match an unmatched bank line in three ways:

- Match to an existing posted ledger transaction.
- Create a contribution payment from a positive bank line and link it to a contribution schedule.
- Ignore the line with a reason.

Creating a contribution from a bank line uses the existing Milestone 2 and 3 services. The workflow creates/posts the ledger contribution, issues units, links the contribution schedule, recalculates schedule status, and writes audit logs.

## Reconciliation

Milestone 4 reconciliation compares a bank account closing balance to fund-level posted ledger cash for the period. Bank-account-specific ledger allocation is not implemented yet, so the system cash balance is fund-level.

Treasurer/Admin can prepare a reconciliation. A reconciliation can be marked reconciled only when the difference is zero, unless Founder Admin overrides a non-zero difference with a reason. Founder Admin can lock or unlock reconciliations with a reason.

## Permissions

- Founder Admin: full bank import, matching, reconciliation, override, lock, and unlock access.
- Treasurer: manage bank accounts, upload CSVs, import lines, match lines, create contribution payments from bank lines, and prepare reconciliations.
- Auditor: read-only access to bank accounts, imports, statement lines, reports, and reconciliations.
- Founder Member: no access to raw bank import or reconciliation pages.
- Secretary: no Milestone 4 financial modification access.

## Not In Milestone 4

Milestone 4 does not include monthly close, PDF statements, loans, investments, withdrawals, dividends, Open Banking, Direct Debit, live bank integrations, bank-account-specific ledger allocation, or advanced analytics.
