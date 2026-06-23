# Withdrawal Policy

Milestone 7 adds editable withdrawal policy settings that guide request logging and estimate timing. These settings do not execute payouts or redeem units.

Default policy text:

- Withdrawals are processed at month-end only.
- Member must give 30 days written notice.
- Withdrawal value is based on the latest closed monthly valuation.
- Payout is subject to available cash.
- No member can force sale of assets.
- If liquidity is insufficient, payout may be delayed up to 90 days.
- Any exception must be approved and audit logged.

Implemented settings:

- default notice period in days
- maximum payout delay in days
- partial withdrawal allowance
- emergency withdrawal allowance
- member cancellation allowance
- Founder Admin approval requirement flag
- Treasurer review requirement flag
- Secretary record requirement flag
- minimum partial withdrawal amount
- maximum partial withdrawal percentage
- policy terms text

Only Founder Admin can edit policy settings. Policy edits are audit logged.
