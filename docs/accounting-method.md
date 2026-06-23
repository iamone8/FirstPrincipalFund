# Accounting Method

The fund uses a unit/share-price accounting model from Milestone 2 onward.

Core rules:

- Use Decimal-safe money and unit calculations.
- Initial unit price is GBP 1.00 when there are no units or NAV.
- Contributions purchase units at the configured accounting price.
- Posted financial history must not be overwritten.
- Corrections must be reversal or adjustment entries.

Milestone 1 status:

- Fund and currency models exist.

Milestone 2 status:

- Member accounts exist for each member/fund pair.
- Ledger transactions are draft, posted, or reversed.
- Posted transactions cannot be edited or deleted.
- Contribution posting issues unit transactions.
- NAV is posted inflows minus posted outflows, with reversed originals and reversal transactions retained for auditability.
- Monthly valuation, bank imports, statements, and close controls remain out of scope.
