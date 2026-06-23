# Portfolio Performance Reporting

Milestone 16 adds portfolio performance reporting from approved internal data only. Reports use closed monthly valuations, member monthly snapshots, approved investment valuations or monthly investment snapshots, posted investment transactions, and posted ledger transactions already recorded in the system.

The system does not fetch external market prices, does not provide investment advice, does not provide tax advice, and does not present reported return as a guaranteed return. Member gain/loss is informational only and is not tax reporting.

## Workflow

Founder Admins and Treasurers can create a performance period at `/performance/periods/new/`, calculate it, and review it. Founder Admins can publish or archive a reviewed period. Auditors can inspect performance records, warnings, decisions, and CSV reports in read-only mode.

The report workflow is:

1. Create a draft period.
2. Calculate the period from approved internal data.
3. Review warnings and derived records.
4. Review the period.
5. Publish it when ready.
6. Archive old or superseded reports with a reason.

Published reports are not silently recalculated or rewritten. If a published report needs correction, archive or supersede it and create a new period/version.

## Calculation Basis

Portfolio performance uses conservative Decimal calculations:

- Opening NAV: latest closed monthly valuation at or before the start date.
- Closing NAV: latest closed monthly valuation at or before the end date.
- Net contributions: posted contribution ledger transactions in the period.
- Net withdrawals: posted withdrawal ledger transactions in the period.
- Investment income: posted investment income ledger transactions in the period.
- Fees and expenses: posted investment fee, expense, and bank fee ledger transactions in the period.
- Unit price return: opening and closing official unit prices from closed monthly valuations.
- Asset performance: approved monthly investment snapshots, falling back to approved valuations where snapshots are missing.
- Member summaries: member monthly snapshots plus member-level posted contribution and withdrawal cashflow.

Realised/unrealised gain/loss is conservative where exact cost basis cannot be reliably derived. Missing data creates warnings rather than invented figures.

## Data Quality Warnings

Warnings are stored as `PerformanceDataWarning` records and appear on performance period detail pages. Warning types include missing opening or closing monthly valuations, missing asset valuations, missing member snapshots, stale valuation use, unposted investment transactions, unresolved critical investment risk, unpublished statements, reopened months, and manual review requirements.

Unaccepted critical warnings block publication. Founder Admins can intentionally accept critical warnings during publication only with a reason, and that acceptance is audited.

## Member Visibility

Members can view only their own published, member-visible summaries at:

- `/my/performance/`
- `/my/performance/<summary_id>/`

Member views show opening/closing units, opening/closing value, contributions, withdrawals, unit price movement, and informational gain/loss. Members cannot see other members' summaries, draft/review periods, internal data-quality notes, asset evidence, or unpublished reports.

## Reports

CSV reports are available at `/performance/reports/` for permitted internal roles:

- Portfolio performance period report.
- Asset performance report.
- Member performance summary report.
- Unit price return report.
- Performance data-quality warning report.
- Published performance report.
- Audit timeline report.

Each CSV export writes an audit log entry.

## Commands

Seed demo performance data:

```powershell
python manage.py seed_milestone16_demo
```

Create and calculate a performance period:

```powershell
python manage.py calculate_portfolio_performance --fund "First Principal Fund" --start 2026-01-01 --end 2026-03-31 --period-type quarterly
```

Optional command flags:

```powershell
python manage.py calculate_portfolio_performance --fund "First Principal Fund" --start 2026-01-01 --end 2026-03-31 --period-type quarterly --review
python manage.py calculate_portfolio_performance --fund "First Principal Fund" --start 2026-01-01 --end 2026-03-31 --period-type quarterly --review --publish --accept-critical-warnings --reason "Founder Admin reviewed warnings."
python manage.py calculate_portfolio_performance --fund "First Principal Fund" --start 2026-01-01 --end 2026-03-31 --period-type quarterly --force-draft-recalculate
```

Run read-only consistency checks:

```powershell
python manage.py reconcile_performance_reports
```

## Permissions

Founder Admins have full access and can publish/archive periods. Treasurers can create, calculate, review, and export performance reports, but cannot publish. Secretaries can view published performance reports. Auditors have read-only internal access and CSV export access. Founder Members can view only their own published/member-visible summaries. Applicants have no access.

## Boundaries

Milestone 16 does not implement automated brokerage integrations, live market feeds, trading APIs, robo-advisory, investment recommendations, financial advice, tax advice, tax filing, dividend distribution, loans, Open Banking, Direct Debit, automated payments, external market data, advanced analytics, or member communication workflows.

Performance reporting must not mutate ledger entries, holdings, valuations, monthly valuations, statements, or member accounts. Closed valuations and published statements are not rewritten.
