# Investment Risk Controls

Milestone 15 adds a control layer around manual investment tracking. The application flags allocation breaches, high-risk exposure, illiquid exposure, crypto exposure, private investment exposure, stale valuations, missing valuations, missing evidence, and missing governance approval.

The system does not make investment decisions automatically and does not provide financial advice. Investment activity remains manual and off-system. Governance-approved exceptions are evidence records for the fund's internal workflow; they are not automatic approval of investment suitability.

## Policy Workflow

Founder Admins can create and activate versioned investment risk policies at `/investments/risk/policy/`. Activating a new policy supersedes the prior active policy for the same fund. Old policies remain visible historically.

The active policy controls:

- Single asset allocation limit.
- High-risk, illiquid, crypto, and private investment exposure limits.
- Minimum cash liquidity warning threshold.
- Valuation stale-day thresholds by risk rating.
- Whether critical breaches block investment posting or month close.
- Whether governance approval is required for policy breach exceptions.

## Risk Reviews

Risk reviews can be run from `/investments/risk/reviews/new/` or with:

```powershell
python manage.py run_investment_risk_review --fund "First Principal Fund"
```

Reviews group generated risk checks and preserve summary counts. Re-running checks updates/reuses matching open checks where practical instead of creating uncontrolled duplicates.

## Exceptions

Policy exceptions can be requested from a risk check detail page. Founder Admin approval is required. If the active policy requires governance approval, the exception must link to an approved governance decision.

Expired exceptions no longer suppress related open risks:

```powershell
python manage.py expire_investment_policy_exceptions --as-of 2026-06-20
```

## Posting And Month Close

Before posting an investment transaction, the service layer can run a pre-posting review. If the active policy blocks posting on critical breaches, unresolved critical checks stop posting until a valid governance-approved exception exists.

Before closing a month with active investment holdings, the service layer runs a pre-month-close risk review. If the active policy blocks close on critical breaches, unresolved critical investment risks stop month close. Accepted exceptions with valid governance evidence allow controlled continuation according to policy.

Closed monthly valuations and published statements are not rewritten by risk checks or exceptions.

## Reports

CSV reports are available at `/investments/risk/reports/` for:

- Investment risk summary.
- Allocation limits.
- Single-asset concentration.
- High-risk exposure.
- Illiquid exposure.
- Stale valuations.
- Missing valuations.
- Policy exceptions.
- Risk review history.
- Month-close investment risk state.

## Permissions

Founder Admins have full investment risk access and can activate policy versions, approve reviews, and approve/reject exceptions.

Treasurers can view and run reviews, request exceptions, and resolve operational risk checks with notes. They cannot approve critical exceptions.

Secretaries can view governance-linked risk evidence.

Auditors have read-only access.

Founder Members see only a high-level investment summary and do not see internal checks, exceptions, or evidence.

Applicants have no access.

## Demo Data

```powershell
python manage.py seed_milestone15_demo
```

The demo seed creates an active policy, concentration/high-risk/stale valuation/missing valuation checks, a governance-approved exception example, and a completed review.

## Not Implemented

Milestone 15 does not implement automated brokerage integrations, live market feeds, trading APIs, robo-advisory, tax reporting, member dividend distribution, loans, Open Banking, Direct Debit, automated bank payments, advanced analytics, or notification workflows.
