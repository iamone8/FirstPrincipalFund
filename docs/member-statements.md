# Member Statements

Milestone 6 adds monthly member statements from closed month-end records. Statements are reporting artifacts, not accounting engines.

## Source Of Truth

Statements are generated from:

- `MonthlyValuation`
- `MemberMonthlySnapshot`

The statement generator copies closed valuation and snapshot values into `MemberMonthlyStatement`. It does not recalculate NAV, unit price, member units, member value, contribution totals, or ledger history from live data.

## Workflow

1. Prepare and close a monthly valuation.
2. Open `/statements/` or `/statements/month/<valuation_id>/`.
3. Generate statements for the closed month.
4. Preview statement details and download PDFs.
5. Publish statements when approved.
6. Members open `/my/statements/` to view/download their own published statements.

## Permissions

- Founder Admin: generate, publish, download, void, and regenerate all statements.
- Treasurer: generate, preview, download, and publish statements.
- Auditor: view/download all statements read-only.
- Founder Member: view/download only their own published statements.
- Secretary: no statement modification permissions in this milestone.

## Publication And Regeneration

Unpublished draft/generated statements are idempotent. Running generation again for the same closed snapshot refreshes the same unpublished statement record.

Published statements are locked from silent overwrite. Founder Admin regeneration requires a reason, voids the previous statement, and creates a new statement version. The old record and PDF reference stay in history.

If a closed month is reopened, active statements for that month are voided with an audit reason. New statements must be generated after the month is reclosed.

## PDF Generation

PDF files are stored on `MemberMonthlyStatement.pdf_file` under Django media storage. Milestone 6 uses a small built-in PDF writer to avoid adding native PDF dependencies. The PDF includes:

- fund and statement header
- member name and membership number
- units, contribution, allocation, value, and unit price summary
- fund NAV, contribution, expense, income, adjustment, and total unit summary
- contribution status summary
- disclaimer and footer

Protect the `media/` directory in production because PDFs are member financial documents.

## Commands

Generate statements:

```powershell
docker compose exec web python manage.py generate_member_statements --year 2026 --month 6
```

Publish statements:

```powershell
docker compose exec web python manage.py publish_member_statements --year 2026 --month 6
```

Seed demo data:

```powershell
docker compose exec web python manage.py seed_milestone6_demo
```

## Reports

Open `/statements/reports/` for basic reports and CSV export:

- generation status
- published statements
- voided statements
- member statement history

## Not Implemented Yet

Milestone 6 does not include Excel statement packs, loans, investments, withdrawals, dividend distributions, Open Banking, Direct Debit, live bank integrations, tax reporting, or advanced analytics.
