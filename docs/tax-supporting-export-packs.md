# Tax-Supporting Export Packs

Milestone 21 adds reporting periods, information-only member annual summaries, year-end checklist records, and protected ZIP export packs for accountants, auditors, administrators, and members.

The feature is source-data support only. The system does not calculate tax liability, provide tax advice, withhold tax, file returns, submit regulatory records, or integrate with external accounting or government systems.

## Core Rules

- Export generation reads approved internal records and writes export metadata/files only.
- Export generation must not mutate ledger, balances, statements, valuations, investments, loans, withdrawals, distributions, or governance records.
- Export packs include `README.txt`, `manifest.json`, CSV source-data files, checksums, and a disclaimer.
- Sensitive evidence files are excluded by default. The evidence index records references only unless policy explicitly allows sensitive evidence inclusion.
- Member packs and member annual summaries include only that member's records.
- Downloads use protected routes and create audit/decision records.
- Auditor remains read-only.

## Main Pages

- `/reporting/`
- `/reporting/periods/`
- `/reporting/summaries/`
- `/reporting/export-packs/`
- `/reporting/policy/`
- `/reporting/reports/`
- `/reporting/my/summaries/`

## Commands

```powershell
python manage.py seed_milestone21_demo
python manage.py prepare_reporting_period --start-date 2026-01-01 --end-date 2026-12-31 --title "2026 Reporting Period"
python manage.py generate_member_annual_summaries --period-reference RPT-...
python manage.py generate_export_pack --period-reference RPT-... --pack-type accountant_pack
python manage.py generate_export_pack --period-reference RPT-... --pack-type auditor_pack
python manage.py generate_export_pack --period-reference RPT-... --pack-type member_pack --member-email founder.member1@firstprincipalfund.local
python manage.py reconcile_export_packs --period-reference RPT-...
```

## Manual Workflow

1. Open `/reporting/periods/new/` as Founder Admin and create an annual reporting period.
2. Prepare, review, and finalise the period.
3. Generate member annual summaries from the period detail page.
4. Publish member summaries that are ready for member visibility.
5. Create an accountant, auditor, or member export pack.
6. Generate the pack, then download it from the protected pack detail page.
7. Use the year-end checklist to review source-data readiness and pack generation evidence.
8. Run export pack reconciliation to confirm file presence, checksums, and item records.

## Pack Contents

Accountant/tax-supporting packs include member records, annual summaries, contributions, withdrawals, distributions, loans, investments, performance, monthly valuations, member snapshots, statements index, bank reconciliation, ledger transactions, and an evidence index.

Auditor packs include the accountant pack contents plus governance, audit logs, security logs when policy allows, backup records, and notification event logs.

Member packs include only that member's annual summary, contributions, withdrawals, distributions, loans, repayment records, and statement index.

## Limitations

- No tax liability calculation or tax advice.
- No automated filing or regulatory submission.
- No sensitive evidence file inclusion by default.
- No external accounting integrations.
- Export data quality depends on the approved internal records available for the reporting period.
