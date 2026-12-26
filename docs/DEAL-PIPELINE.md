# Deal pipeline

Status: **IMPLEMENTED**, **TESTED** (`tests/test_deal_pipeline.py`, 131 tests).

**Not done: no payments, no checkout created, not wired to the API.** No route,
store or worker calls `app/deal_pipeline.py` yet. Nothing in it sends email,
charges anyone, creates a hosted checkout, or touches the network or a database.

## What it is

`app/deal_pipeline.py` is a pure, standard-library module for the agency deal
flow that sits between reply triage and invoicing. It shapes its output to the
`gc_agency_deals` and `gc_agency_invoices` tables in
`supabase/migrations/20261226000000_revenue_workflow.sql`.

```python
advance(deal, to_stage, *, at, lost_reason="") -> dict      # new dict, or DealError
allowed_transitions(stage) -> tuple[str, ...]
booking_reply(triage_result, booking_url, sender_name) -> dict
validate_booking_url(url) -> str
proposal_for_deal(deal, lead, audit=None, pilot=False) -> dict
invoice_lines(deal, pilot=False) -> dict
invoice_draft(deal, *, pilot=False) -> dict
mrr(deals) -> dict
pipeline_value(deals) -> dict
```

All refusals raise `DealError` (a `ValueError`).

## Stage machine

```
new -> replied -> demo_booked -> proposal_sent -> won
  \________\___________\______________\________-> lost (lost_reason required)
```

- One step forward at a time; no skipping, no going back, no same-stage move.
- `lost` is reachable from any open stage and needs a non-empty `lost_reason`
  (trimmed, at most 500 characters). A `lost_reason` on any other move is refused.
- `won` and `lost` are terminal.
- `at` must be a timezone-aware `datetime` or ISO 8601 string with an offset.
  `advance` sets `updated_at`, `booked_at` (demo_booked), `won_at` (won; the table
  requires it) and appends `{from, to, at}` to a copied `history` list. The input
  dict is never mutated.

## Booking reply

`booking_reply` takes a `reply_triage.classify_reply` result labelled
`interested` or `question`, fills `{BOOKING_LINK}` and `{SENDER_NAME}`, and returns
`status: "awaiting_owner_approval"`, `requires_owner_approval: True`,
`sends_anything: False`. `needs_owner_edit` is true when the draft still holds
the `[Owner: answer their question here before sending.]` line.

The booking URL must be `https`, on the default port, with no user info, no
whitespace, control characters, braces, quotes or backslashes, and its host must
be exactly one of: `calendar.google.com`, `calendar.app.google`, `cal.com`,
`calendly.com` (no subdomains, so `www.calendly.com` is refused too).

## Proposals

`proposal_for_deal` wraps `app.proposals.build_proposal` with the deal's package.
It refuses packages not on the rate card (rather than letting `build_proposal`
fall back to AI Website) and closed deals.

`pilot=True` exists only for **AI Front Desk**: `$0 setup (standard setup is $299),
first month $149, then $149/month, cancel anytime`. The body starts with
`PILOT OFFER (not on the published rate card)` and the result always carries
`requires_owner_pricing_approval: True`, because the $0 setup deviates from the
live rate card. No other price is invented.

## Invoices

Prices come only from `app.proposals.PACKAGES`, in whole USD:

| Package | Lines | Total |
|---|---|---|
| AI Front Desk | setup $299 + first month $149 | $448 |
| AI Front Desk (pilot, needs owner pricing approval) | setup $0 + first month $149 | $149 |
| AI Website | one-time $499 | $499 |
| AI Website with `care_plan: true` | one-time $499 + care first month $99 | $598 |
| Property Video Walkthroughs | one walkthrough $199 | $199 |

`care_plan` on a package without a care plan is refused. `invoice_draft` only
accepts a `won` deal and returns `{deal_id, amount_usd, lines, status: "draft",
checkout_url: "", provider: "", provider_ref: "", creates_checkout: False,
charges_anything: False, next_step}`.

**No checkout is created here.** Creating a hosted checkout is a separate step
the owner approves, done through an adapter implementing
`app.commerce_provider.CommerceProvider` after
`require_capability(provider, "hosted_checkout")`. Payment is recorded only from
a verified provider event. Card details are never handled.

## Summaries

- `mrr(deals)`: won deals' recurring revenue at rate-card prices (Front Desk
  $149, Website care $99 when `care_plan`), with `by_package` and
  `unpriced_deal_ids` (deals that cannot be priced count as $0, not guessed).
- `pipeline_value(deals)`: open deals weighted by stage probability
  (new 0, replied 0.1, demo_booked 0.3, proposal_sent 0.5): `weighted_upfront_usd`,
  `weighted_mrr_usd`, `weighted_first_invoice_usd`, per-stage breakdown,
  `unpriced_deal_ids`. Amounts are rounded half-up to cents via `Decimal`.

## Gaps

- Not wired to any API route, store or Supabase write.
- `care_plan` is not a column on `gc_agency_deals`; a future migration (or a
  derivation from `monthly_usd`) is needed before this can run off table rows.
- `history` is in-memory only; there is no deal-events table.
- The Property Video 4-pack ($599) appears only in the rate-card blurb text,
  not as a structured price, so it is not invoiceable here.
- Summaries price pilot deals at standard rates (pilot setup is $0 but monthly
  is the same $149, so MRR is unaffected; weighted upfront may overstate).
