# Loan Arrears And Controls

Milestone 19 adds loan arrears detection, guarantor exposure tracking, repayment reminders, collection notes, restructure requests, and write-off controls. Loan repayments remain manual/off-system. The app records controls and audit history; it does not collect money, automate deductions, contact credit bureaus, or generate legal enforcement documents.

## Core Rules

- Arrears detection reads repayment schedules and creates or updates `LoanArrearsRecord` records.
- Arrears detection does not create ledger transactions and does not mutate posted ledger history.
- Guarantor exposure is calculated from accepted guarantees and current internal loan balances.
- Restructure approval does not post ledger entries. Implementation is a separate action that cancels unpaid future schedule rows and creates replacement schedule rows.
- Write-off approval does not post ledger entries. Posting is a separate Founder Admin action that creates an immutable `Loan Write-Off` ledger transaction.
- Write-off reversal creates correction ledger records. It does not delete or edit the original posted write-off.
- Closed monthly valuations and published statements are not rewritten.
- Notification failures are logged and do not roll back loan-control workflow actions.

## Pages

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

## Commands

```powershell
python manage.py seed_milestone19_demo
python manage.py detect_loan_arrears --as-of 2026-06-30 --fund "First Principal Fund"
python manage.py detect_loan_arrears --as-of 2026-06-30 --fund "First Principal Fund" --fail-on-critical
python manage.py recalculate_guarantor_exposures --fund "First Principal Fund"
python manage.py generate_loan_reminders --as-of 2026-06-30
python manage.py reconcile_loan_controls --fund "First Principal Fund"
```

## Month Close And Statements

Month-close checklist refresh records active arrears count, high/critical arrears count, overdue total, pending restructure/write-off counts, guarantor exposure total, and whether critical arrears block close under policy. Member statements can include loan arrears/control summaries from internal loan-control records when the loan policy enables member statement visibility.

## Permissions

- Founder Admin: full loan-control approval, acceptance, write-off posting, and reversal controls.
- Treasurer and Loans Officer: loan review, arrears/notes/reminder operations, and reports where existing loan permissions allow.
- Secretary and Auditor: read-only loan visibility under existing role rules.
- Members: only their own arrears, restructure, write-off, loan account, and guarantor exposure records.
