# Loan Module Foundation

Milestone 18 adds manual/off-system loan recording. The application records the workflow and audit trail, but it does not send money, run affordability checks, integrate with credit bureaus, automate collections, or make lending decisions.

## Scope

- Loan policy settings and loan products.
- Member loan applications with eligibility checks based on internal records only.
- Guarantor requests and member acceptance/decline responses.
- Founder Admin application approval/rejection and conversion to a loan account.
- Protected disbursement evidence upload, verification, and download.
- Explicit disbursement posting through immutable ledger services.
- Repayment schedule generation, repayment drafting, explicit repayment posting, and reversal-safe corrections.
- Loan CSV reports and reconciliation command.

## Accounting Treatment

Loan disbursement and repayment activity is posted only through explicit service-layer actions:

- Disbursement creates a posted `Loan Disbursement` ledger outflow.
- Repayment creates a posted `Loan Repayment` ledger inflow.
- Reversals create correction ledger transactions using the existing ledger reversal service.

This foundation uses a simplified cash-ledger treatment. It records loan account balances separately from the member unit/share ledger and does not mutate posted contribution units, closed monthly valuations, or published statements.

## Controls

- Approval does not post ledger entries.
- Evidence upload does not post ledger entries.
- Founder Admin approval is required for application approval, conversion, and loan account/repayment reversals.
- Treasurer can review, verify evidence, and post disbursement/repayment records where policy permits.
- Auditor is read-only.
- Members can only view their own loan applications/accounts and guarantee requests.
- Notification failures are logged and must not roll back loan workflow actions.

## Commands

```powershell
python manage.py seed_milestone18_demo
python manage.py generate_loan_repayment_schedules
python manage.py reconcile_loan_accounts
```

Use Docker/PostgreSQL for main development:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone18_demo
docker compose exec web python manage.py test
```

Milestone 19 extends this foundation with arrears detection, guarantor exposure, restructure, and write-off controls. See `docs/loan-arrears-and-controls.md`.
