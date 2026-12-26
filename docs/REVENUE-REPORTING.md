# Revenue reporting (`app/revenue_reporting.py`)

Daily metrics derived from stored rows, and a weekly owner digest. Nothing
in this module or its routes sends email, contacts anyone, charges money or
changes a lead, touch, reply, deal or invoice. The only write is one
`gc_agency_metrics_daily` row per rollup.

## Status

| Item | Status |
| --- | --- |
| `events_from_store` / `derive_events` (stored rows to daily events) | IMPLEMENTED, TESTED (SQLite; fake PostgREST client) |
| `rollup_from_store` (derive, `daily_rollup`, `upsert_metrics_day`, flags) | IMPLEMENTED, TESTED |
| `weekly_digest` (plain text + Markdown, next action) | IMPLEMENTED, TESTED |
| Reporting reads on `SqliteRevenueStore` | IMPLEMENTED, TESTED |
| Reporting reads on `SupabaseRevenueStore` | IMPLEMENTED, TESTED with a fake HTTP client only; NOT exercised against the live Supabase project |
| `POST /api/revenue/rollup/auto`, `GET /api/revenue/digest` | IMPLEMENTED, TESTED (TestClient, local SQLite) |
| `.github/workflows/revenue-daily.yml` | WRITTEN, DISABLED (manual dispatch only; schedule commented out). Run blocks checked locally against a locally started backend; never run on GitHub |
| Sending the digest anywhere (email, chat) | NOT PRESENT, deliberately |
| Storing digests | NOT DONE. The digest is computed on request and returned only |

Tests: `tests/test_revenue_reporting.py` (31 passed, 1 skipped: the YAML
parse test skips when PyYAML is not installed; a text check of the same file
always runs).

## Business days

Every day is an **Indiana-local calendar day** (`America/Indiana/Indianapolis`,
the same zone the sequencer plans in). A day's window is local midnight to the
next local midnight converted to UTC, so:

- 1 Nov 2026 (DST ends) is 25 hours: `04:00Z` on the 1st to `05:00Z` on the 2nd;
- 14 Mar 2027 (DST starts) is 23 hours;
- a send at `2026-12-27T04:59:59Z` counts on 26 Dec; one at `05:00:00Z` on 27 Dec.

Derived events carry the **local date** in `at`, so
`revenue_metrics.daily_rollup` (which buckets by UTC date) puts them on the
business day. The older `POST /api/revenue/rollup` route still takes events
the owner supplies and buckets their timestamps by UTC day.

## How rows become events

| Event | Source | Rule |
| --- | --- | --- |
| `email_sent` | `gc_agency_touches` | `status = 'sent'`, by `sent_at` local day |
| `reply` | `gc_agency_replies` | by `received_at`, with its label; every label except `bounce` and `auto_reply` |
| `bounce` | `gc_agency_replies` | label `bounce` (not counted as a reply) |
| `opt_out` | `gc_agency_replies` | label `stop` (also counted as a reply, label `stop`) |
| (not counted) | `gc_agency_replies` | label `auto_reply`; the count is returned in `notes` |
| `demo_booked` | `gc_agency_deals` | `booked_at` local day, whatever the current stage |
| `proposal_sent` | `gc_agency_deals` | deal currently at `proposal_sent`, by `updated_at` (see gaps) |
| `deal_won` | `gc_agency_deals` | `won_at` local day; amount = stored `upfront_usd + monthly_usd` |
| `lead_found` | agency store `leads(limit=5000)` | `created_at` local day, when the store has one |

Positive replies use `revenue_metrics.POSITIVE_REPLY_LABELS` (`positive`,
`interested`, `demo_request`, `meeting_request`). `question` and `not_now`
count as replies, not positive replies.

`revenue_usd` in the daily row is the **booked first-invoice value** of deals
won that day at the prices stored on the deal (rate-card prices), not cash
collected.

## Store reads added (both backends, read-only, additive)

- `sent_touches_between(start, end)`: sent touches in `[start, end)` with the sequence's `lead_id`.
- `replies_received_between(start, end)`: `id, lead_id, received_at, label` only (no snippet or subject).
- `list_deals(limit=50000)`.
- `metrics_days_between(first_day, last_day)`: stored daily rows, inclusive.

SQLite prefilters on a day-prefix range one day wider than the window and
applies the exact half-open window in Python, so timestamps stored as `Z`,
`+00:00` or with microseconds all compare correctly. Supabase filters the
lower bound with `gte` on the timestamptz column and applies the upper bound
in Python; touch-to-lead lookups go in chunks of 200 sequence ids. These
methods are not added to the `RevenueStore` protocol, so existing fakes keep
satisfying it.

## Weekly digest

`weekly_digest(revenue_store, week_ending, tz, agency_store=None)` covers the
7 local days ending `week_ending` (inclusive) and returns `numbers`,
`per_day` (7 rollup-shaped rows), `health_flags`, `next_action`, `notes`,
`text`, `markdown` and `sends_anything: false`.

Numbers: sends; replies; positive replies and **positive replies per 100
sends** against the **0.45 per 100** benchmark (Belkins 2026 cold email study,
~7.5M emails, as cited in the build brief; not independently verified here;
`revenue_metrics` describes the figure as an average reply rate, so comparing
positive replies against it is the stricter reading). Below 150 sends the
comparison reads `sample_too_small`. Bounces and opt-outs with their rates
against the 3% and 1% limits; demos; proposals; wins and their booked value;
**MRR** of all won deals and new MRR from deals won this week (both from
`deal_pipeline.mrr`, rate card, standard pricing); **pipeline value**
(`deal_pipeline.pipeline_value`, stage-weighted first invoice).

Next action, first match wins:

1. opt-out rate > 1% of sends: `pause_sending`
2. bounce rate > 3%: `clean_list`
3. 0 positive replies after 150 or more sends: `rewrite_offer_or_targeting`
4. nothing sent: `review_approval_queue`
5. otherwise: `keep_going`

## Routes (owner-only)

Both require the owner session or `X-Federation-Admin`; without it they
return 403 (503 when no owner access is configured at all). Both answer
`Cache-Control: no-store` and `outbound_contact: "disabled"`.

- `POST /api/revenue/rollup/auto` body `{"day": "YYYY-MM-DD"}` (optional;
  default yesterday in Indiana). Honors the `AGENCY_PAUSED` kill switch (503).
  422 for a malformed or future day; today is allowed and returned with
  `partial_day: true`. Re-running a day replaces its row. The pause decision
  uses the trailing 7-day window (see the runbook, section 9), not only the
  day's own row: when the day's flags or the window say pause (opt-outs above
  1%), queueing is paused exactly as `POST /api/revenue/rollup` does, until the
  owner resumes it with `POST /api/outreach/resume`. The response keeps the
  day's own `health_flags` and `day_should_pause_sending`, and adds `window`
  and the combined `should_pause_sending`.
- `GET /api/revenue/digest?week_ending=YYYY-MM-DD` (optional; default
  yesterday). Read-only; works while the kill switch is on. 422 for a
  malformed date.

## Workflow: `.github/workflows/revenue-daily.yml`

**Disabled until the backend is hosted and the owner enables the schedule.**

- Triggers: `workflow_dispatch` only (inputs `day`, `digest`). The weekday
  `schedule:` (`15 12 * * 1-5`, 07:15 EST / 08:15 EDT) is commented out.
- Reads repository secrets `GHOSTCORP_API_URL` (HTTPS origin, no path) and
  `GHOSTCORP_OWNER_TOKEN` (the backend's `FEDERATION_ADMIN_TOKEN`) and fails if
  either is unset or the URL is not an HTTPS origin. Note that the existing
  discovery workflow reads the URL from `vars.GHOSTCORP_API_URL`; this one
  reads it from a secret as the brief asked, so the owner sets it in both
  places or the two workflows are aligned later.
- With no `day`, it rolls up yesterday; on Mondays it rolls up Friday,
  Saturday and Sunday (no weekend runs). On Mondays (or with `digest: true`)
  it fetches the digest for the week ending yesterday.
- Logs print only health codes and the next-action code, never the digest's
  numbers, because Actions logs may be readable by anyone who can read the
  repository.
- `permissions: contents: read`; no checkout; does not touch the existing
  tests or integrity workflows (`tests.yml` path filters do not include it;
  the integrity workflow only validates the manifest and `git diff --check`).

To enable: host the backend, set both secrets, run it once by hand, then
uncomment `schedule:`.

## Gaps

- **Proposal timing.** Deals store no proposal timestamp. A proposal is
  counted on the day of `updated_at` only while the deal is still at
  `proposal_sent`; a deal that moves on to `won`/`lost` before the day is
  rolled up loses its proposal count for that day. Run the rollup daily, or
  add a `proposal_sent_at` column (a schema migration, owner approval needed).
- **Opt-outs outside replies.** Only `stop` replies count. Unsubscribes
  recorded only as agency-store suppressions are not counted.
- **Leads cap.** `leads_found` scans at most 5000 leads (the agency store's
  `leads()` cap); a note is returned when the cap is hit.
- **Cash collected.** Not reported; `revenue_usd` is booked value. Paid
  invoices could be added from `gc_agency_invoices.paid_at` later.
- **Care plans.** Deals have no care-plan column, so MRR and pipeline value
  use standard package pricing.
- **Supabase reads** are tested with a fake client only.
