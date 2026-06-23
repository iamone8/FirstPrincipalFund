# Investment Tracking

Milestone 14 adds a manual investment tracking foundation. It records investment assets, transactions, holdings, valuations, evidence, reports, and monthly valuation impact. It does not trade, send money, fetch live prices, connect to brokers, distribute gains directly to members, or automate investment advice.

## Core Rules

- Investment activity is manual/off-system only.
- Draft investment transactions do not mutate the ledger or holdings.
- Posted investment transactions use the existing immutable ledger services.
- Posted investment transactions cannot be silently edited.
- Corrections use reversal transactions and holding adjustments, not deletion.
- Approved valuations can update holdings and future NAV.
- Closed monthly valuations, monthly investment snapshots, and published statements are not rewritten by later valuations.
- Money, NAV, unit price, quantity, and value calculations use `Decimal`.
- Evidence files are stored in media but served only through protected download routes.

## Workflow

1. Founder Admin or Treasurer creates an `InvestmentAsset`.
2. High-risk or critical assets require an approved governance decision by policy.
3. Founder Admin or Treasurer drafts an `InvestmentTransaction`.
4. Treasurer or Founder Admin reviews the draft.
5. Founder Admin approves the transaction when policy requires approval.
6. Treasurer or Founder Admin posts the transaction.
7. Posting creates a ledger transaction through the immutable ledger service and updates holdings.
8. Founder Admin can reverse a posted transaction; reversal creates correction records.
9. Founder Admin or Treasurer creates a valuation with evidence.
10. Treasurer or Founder Admin reviews the valuation.
11. Founder Admin approves or rejects the valuation.
12. Approved valuations update the holding value and are available to monthly close.

## Accounting Treatment

- Buy: ledger outflow plus increased holding quantity/cost/value.
- Sell: ledger inflow plus reduced holding quantity/cost/value.
- Income: ledger inflow; no direct member distribution.
- Fee: ledger outflow.
- Write-down/write-off: holding value reduction; no rewrite of historical transactions.
- Revaluation: handled through approved `InvestmentValuation` records and monthly snapshots.

Investment gains and losses affect members through NAV/unit price and monthly statements, not through direct member dividend allocations.

## Monthly Close

Monthly close includes approved investment portfolio value in NAV calculations. It also creates `InvestmentMonthlySnapshot` records for each holding used at close.

The close checklist includes:

- investments reviewed
- active investments valued

Later valuations do not update closed `InvestmentMonthlySnapshot` rows or published member statements.

## Permissions

- Founder Admin: full investment access, policy editing, approval, posting, valuation approval, and reversal.
- Treasurer: create/review transactions, prepare valuations, and post when policy gates pass.
- Secretary: view governance-linked investment context only through normal read access.
- Auditor: read-only access to assets, transactions, valuations, holdings, evidence, reports, and timelines.
- Founder Member: high-level approved investment summary only at `/my/investments/`.
- Applicant: no investment access.

Members cannot download internal investment evidence or view internal transaction detail by default.

## Protected Evidence

Protected routes:

- `/investments/transactions/<id>/evidence/download/`
- `/investments/valuations/<id>/evidence/download/`

Downloads require internal financial/audit permission and create audit logs.

## Reports

CSV reports are available at `/investments/reports/`:

- asset register
- transaction register
- holdings report
- valuation report
- monthly investment snapshots
- investment decision timeline

Exports create audit logs.

## Commands

Seed demo investment data:

```powershell
docker compose exec web python manage.py seed_milestone14_demo
```

Run the read-only holding reconciliation:

```powershell
docker compose exec web python manage.py reconcile_investment_holdings
docker compose exec web python manage.py reconcile_investment_holdings --fail-on-issues
```

## Manual Test Path

1. Run `docker compose exec web python manage.py seed_milestone14_demo`.
2. Log in as `founder.admin@firstprincipalfund.local`.
3. Open `/investments/`.
4. Open `/investments/assets/` and review the demo assets.
5. Create a transaction from an asset detail page.
6. Review, approve, and post a transaction.
7. Create a valuation from an asset detail page.
8. Review and approve the valuation.
9. Open `/investments/holdings/` and confirm quantity/value.
10. Open `/investments/reports/` and export a CSV.
11. Prepare or refresh a month close and confirm investment value/snapshots on the valuation detail page.
12. Log in as a founder member and open `/my/investments/`; evidence/internal transaction detail should not be available.

## Intentional Limitations

Milestone 14 does not include automated brokerage integrations, live market feeds, trading APIs, robo-advisory, tax reporting, dividends distributed to members, loans, Open Banking, Direct Debit, automated bank payments, payment provider integrations, or advanced analytics.

## Next Phase Options

Good next Phase 2 candidates:

- investment allocation policy and approval thresholds
- richer portfolio reporting and performance attribution
- valuation review calendar and reminders
- tax-supporting exports without calculating tax advice
- optional dividend recording workflows that still flow through NAV and governance controls
