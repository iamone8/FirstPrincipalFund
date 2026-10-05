# Dashboard V2 Total Profits verification

Scope: Total Profits only. No dashboard redesign, M33, operator seeding, financial
correction, migration, runtime configuration change, or live account change.

## Authoritative source

`fund/dashboard.py::minimal_dashboard_context()` calls the read-only
`_dashboard_data()` presentation query. For Founder Admin, Treasurer and Auditor,
as authorized by `can_view_all_financials()`, it selects the dashboard fund's
latest `PortfolioPerformancePeriod` with `status=PUBLISHED` and `end_date <= today`.
The existing dashboard chooses the first `Fund` record.
Ordering is descending end date, publication date and primary key.
`portfolio.total_profit` is its stored Decimal `total_return_amount`.

For an ordinary member it instead selects that member's own
`MemberPerformanceSummary`, requiring `member_visible=True` and a published,
non-future performance period for the same fund. The amount is the stored Decimal
`estimated_member_gain_loss`. There is no fallback to the fund result or another
member's summary. The displayed currency is the fund's base currency.

The existing performance calculation services populate these published sources:
`calculate_portfolio_performance()` derives total return from closing NAV minus
opening NAV minus contributions plus withdrawals;
`calculate_member_performance_summary()` derives estimated member gain/loss from
closing value minus opening value minus net member cashflow. The dashboard does
not call either calculation service or recalculate its profit from live data.
The card explicitly identifies the latest published period, not a lifetime total.
If the presentation service itself fails, the whole dashboard shows its existing
safe `Data temporarily unavailable` notice rather than fabricated amounts.

## Visual and semantics

`templates/fund/dashboard_v2.html` renders an amount, a visible text label, and
an `aria-hidden` Feather icon in a 56px CSS circle. The icon is 26px, styled by
`static/fund/css/dashboard-v2.css`. This is a status treatment, not a donut, radial
chart, progress percentage, or data-driven arc. Feather's decorative SVG must not
be mistaken for a chart.

The visual receives one scalar plus its sign-derived tone and label. There are
no segments, categories, profit chart series, or profit chart adapter.
`static/fund/js/dashboard-v2.js` only plots closed values and contributions.
The separate participant list is closed unit/value allocation, not profit
allocation. Performance income, fees and signed gain/loss fields do not establish
a nonnegative, reconciled part-to-whole profit series for this card.

**DONUT NOT SEMANTICALLY APPROPRIATE**

Retain the existing minimal amount + Gain/Loss/No gain or loss + status icon +
published period. No fictitious categories or arbitrary percentage ring is needed.

| Fixture state | Display | Status treatment |
| --- | --- | --- |
| Positive | GBP 8,436.00 | Positive/success colour, trending-up icon, accessible text Gain |
| Negative | GBP -1,250.00 | Negative/danger colour, trending-down icon, accessible text Loss |
| Zero | GBP 0.00 | Neutral colour, minus icon, accessible text No gain or loss |
| Unavailable | Not published; No published performance result available. | No amount, fabricated zero, gain/loss label, or status icon |

All four states were rendered through the real Django dashboard template with
isolated test fixtures, in both Light and Dark. Tests scope assertions to the
`section` labelled by `profit-heading`; another card's colour class cannot cause
a false pass. Screen-reader text is separate from the decorative hidden icon.

## Test coverage

Existing tests already established the fund source, own-member source, hidden
member summary handling, read-only queries and missing published performance.
They were strengthened instead of adding duplicate tests:

- `test_authoritative_nav_and_annual_closed_movement`: existing fund amount binding.
- `test_member_uses_own_value_profit_and_contributions`: own amount; no fund or
  other-member amount before/after hiding the member's summary.
- `test_profit_never_falls_back_to_draft_or_future_result`: now independently
  rejects past draft and future published periods for fund and member views.
- `test_data_is_scoped_to_the_selected_fund`: rejects other-fund performance.
- `test_authorized_participants_use_closed_snapshot_not_live_units`: also checks
  the authorized fund profit for Founder Admin, Treasurer and Auditor.
- `test_profit_card_states_and_currency_formatting`: replaces the weak page-wide
  tone check with exact card amount, tone, icon, accessible label, period and
  unavailable-state assertions across four states and two themes. Confirms no
  NaN/undefined placeholders or chart markup in the server-rendered profit card.
- `test_read_queries_do_not_write_financial_or_other_records`: existing check
  rejects INSERT/UPDATE/DELETE from dashboard presentation queries.
- `test_optional_isolated_visual_preview`: also exports all four profit states
  in both themes when explicitly requested through the preview environment.

Verification on 2026-10-05:

- PostgreSQL: all 21 Dashboard V2 tests passed, including the eight state/theme
  combinations and preview export. Django system checks reported no issues.
- SQLite: all 21 Dashboard V2 tests passed. Django system checks reported no issues.
- No full accumulated suite was needed for this test/documentation-only task.

```powershell
docker compose exec -T -e USE_SQLITE_FOR_TESTS=False web python manage.py test fund.tests_dashboard_v2 --keepdb --noinput
docker compose exec -T -e USE_SQLITE_FOR_TESTS=True web python manage.py test fund.tests_dashboard_v2 --keepdb --noinput
```

## Isolated previews

Generated files: `profits-{positive,negative,zero,unavailable}-{light,dark}.html`.
These are TEST/PREVIEW values, not operator results. They use the actual full
dashboard template, test-only published performance and existing local assets.

To regenerate from the project directory in PowerShell:

```powershell
$staticUrl = ([uri]"$((Get-Location).Path)\static\").AbsoluteUri
docker compose exec -T -e USE_SQLITE_FOR_TESTS=False -e FPF_DASHBOARD_PREVIEW_DIR=/tmp/dashboard-profit-preview -e "FPF_DASHBOARD_PREVIEW_STATIC_URL=$staticUrl" web python manage.py test fund.tests_dashboard_v2 --keepdb --noinput
docker compose cp web:/tmp/dashboard-profit-preview/. "$env:TEMP\fpf-profit-preview"
```

This is the existing opt-in test preview mechanism. Do not run fixture setup in
`manage.py shell`, seed an operator database, or publish these example values.
Fixture changes and user theme settings are confined to Django's isolated test
database and rolled back by `TestCase`.

## Visual verification limit

The browser connection failed before a page could be opened. No screenshots,
pixel-level clipping checks, runtime icon dimensions, or console-error checks
were performed. Chart series/arc checks are not applicable: no profit chart exists.
The HTML previews are provided for manual browser review, not as screenshot proof.

Source-colour contrast checks (not browser-computed styles) against the defined
card backgrounds are: Light positive 5.80:1, negative 5.86:1, neutral 5.56:1;
Dark positive 8.32:1, negative 7.73:1, neutral 7.77:1. The stylesheet has responsive
grid tracks and wrapping, but absence of clipping still needs browser confirmation.

Open each preview, inspect Total Profits at desktop and mobile widths, and verify
the amount, label and icon remain legible and contained in the card. These pages
are static snapshots, not a live dashboard; no operator login is required.

## Changes and safety

Only `fund/tests_dashboard_v2.py` and this verification note were changed for this
task. Preview files were generated outside the repository. No application service,
view, template, CSS, JavaScript, financial record or operator database was changed.
