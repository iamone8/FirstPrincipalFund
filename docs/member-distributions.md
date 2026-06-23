# Member Distributions And Profit Allocations

Milestone 20 adds a controlled recording foundation for member distributions and profit allocations. The default language is deliberately neutral: use "member distribution" or "profit allocation" unless governance/policy explicitly configures another label.

This module does not send money, connect to banks, provide tax advice, provide dividend legal advice, withhold tax automatically, or redeem member units.

## Core Workflow

1. Founder Admin configures the distribution policy at `/distributions/policy/`.
2. Founder Admin or Treasurer creates a draft declaration at `/distributions/declarations/new/`.
3. The declaration is submitted and reviewed.
4. Founder Admin approves the declaration. Approval does not post ledger entries.
5. Treasurer or Founder Admin calculates member entitlements. Calculation does not post ledger entries.
6. Founder Admin explicitly posts the declaration to the immutable ledger as a member distribution outflow.
7. Treasurer or Founder Admin uploads manual/off-system payment evidence.
8. Treasurer or Founder Admin verifies evidence and marks member entitlements paid.
9. Treasurer or Founder Admin completes the declaration once all required evidence/payment checks pass.
10. Founder Admin uses reversal if a posted distribution needs correction.

## Accounting Rules

- Approval is separate from posting.
- Entitlement calculation is separate from posting.
- Evidence upload is separate from posting.
- Ledger posting uses `LedgerTransaction.TransactionType.MEMBER_DISTRIBUTION`.
- Member distributions are outflows against fund NAV.
- Distribution posting does not issue, redeem, or adjust member units.
- Posted/reversed distribution records protect financial fields from silent edits.
- Corrections use reversal ledger transactions and immutable distribution decision records.
- Closed monthly valuations and published statements are not rewritten.

## Entitlement Bases

Policy and declaration records support:

- Units held from closed member monthly snapshots.
- Member value from closed member monthly snapshots.
- Equal per active member account.
- Fixed amount per active member account.
- Manual basis, where staff must explicitly maintain entitlement records before posting.

All calculations use `Decimal`.

## Policy Preconditions

Distribution policy can require:

- Distribution workflow enabled.
- Founder Admin approval.
- Treasurer review.
- Linked governance decision.
- Closed monthly valuation.
- Published statements before distribution.
- Recent verified backup before posting.
- Verified payment evidence before completion.
- Controls for overdue contributions, active loan arrears, critical loan arrears, and critical investment risk.

Policy exceptions are audit evidence, not financial advice or suitability advice.

## Member Visibility

Members can use `/my/distributions/` to see only their own visible entitlements. They cannot see other members' entitlements, internal reports, policy pages, or declaration registers.

Auditors can view distribution records and export reports, but remain read-only.

## Month Close And Statements

Month-close checklist records:

- Draft/submitted/approved/calculated declarations not posted.
- Posted declarations not completed.
- Pending payment evidence.
- Distribution amount for the close period.
- Reversed declarations.
- Distribution policy warnings.

Member statements copy distribution summary values from posted/payment-in-progress/completed/reversed distribution entitlements linked to the closed valuation period. Statement generation does not recalculate NAV from live distribution data and does not rewrite published statements.

## Commands

```powershell
python manage.py seed_milestone20_demo
python manage.py calculate_distribution_entitlements --reference FPF-DIST-M20-CALC
python manage.py reconcile_distributions --fund "First Principal Fund"
```

## Reports

`/distributions/reports/` provides CSV exports for:

- Declarations.
- Entitlements.
- Evidence.
- Unpaid entitlements.
- Reversals.
- Member summaries.
- Decision timeline.

## Demo Workflow

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone20_demo
docker compose exec web python manage.py reconcile_distributions --fund "First Principal Fund"
```

Then log in as `founder.admin@firstprincipalfund.local` and open `/distributions/`.

Demo references include:

- `FPF-DIST-M20-DRAFT`
- `FPF-DIST-M20-APPROVED`
- `FPF-DIST-M20-CALC`
- `FPF-DIST-M20-POSTED`
- `FPF-DIST-M20-COMPLETE`
- `FPF-DIST-M20-REVERSED`

## Limitations

Milestone 20 does not include automated bank payouts, Open Banking, Direct Debit, payment provider APIs, tax filing, tax advice, dividend legal advice, automated withholding tax, external accounting integrations, investment advice, or member communication workflows beyond the existing notification queue hooks.
