# Revenue workflow data model

## Status

| Item | Status |
| --- | --- |
| `supabase/migrations/20261226000000_revenue_workflow.sql` | APPLIED live (owner-approved, 2026-12-26); never edit it, add a new migration instead |
| `supabase/rollback/20261226000000_revenue_workflow_down.sql` | IMPLEMENTED, NOT run anywhere (destructive; owner approval needed) |
| `supabase/migrations/20261226180000_revenue_touch_content_lock.sql` | IMPLEMENTED, TESTED on a throwaway local PostgreSQL 16 only; NOT applied live |
| `supabase/migrations/20261226200000_revenue_pipeline_state.sql` | IMPLEMENTED, TESTED on a throwaway local PostgreSQL 16 only; NOT applied live |
| `supabase/migrations/20261226220000_revenue_one_open_deal.sql` (one open deal per lead) | IMPLEMENTED, TESTED on a throwaway local PostgreSQL 16 only (with every earlier migration); NOT applied live. The live `gc_agency_deals` table had 0 rows when it was written |
| `app/revenue_metrics.py` | IMPLEMENTED, pure functions, tested; used by the rollup and pause routes |
| `tests/test_revenue_metrics.py` | IMPLEMENTED; unit tests plus text checks on the SQL |

Each migration after `20261226000000` is additive, has a rollback in
`supabase/rollback/`, and needs the owner's approval, a reviewed target project
and a backup before it is applied. Apply them in filename order.

## Purpose

Extends the agency CRM (`20261220180412_create_ghostcorp_agency_store.sql`)
from "leads and proposals" to the full outreach-to-cash loop:

```
lead -> sequence (up to 3 touches, each human-approved) -> reply -> deal -> invoice -> paid
                                   \-> metrics_daily (one row per UTC day)
```

## Security model

Same as the existing agency store:

- Every new table has row level security enabled and **no policies**, so the
  `anon` and `authenticated` roles can read or write nothing.
- `revoke all ... from public, anon, authenticated` on every table, the view
  and every identity sequence.
- Only `service_role` (the backend's private key) gets table and sequence
  privileges.
- The `gc_agency_funnel` view is created `with (security_invoker = true)` so it
  runs with the caller's privileges instead of bypassing RLS as the view owner.

## Additive only

The migration uses `create table if not exists`, `create index if not exists`
and `create or replace view` for new objects only. It does not alter, rename or
remove any existing table or column. The only `alter table` statements enable
RLS on the new tables. Existing tables are referenced solely as foreign-key
targets (`on delete restrict`, matching `gc_agency_proposals`).

## Tables

### `gc_agency_sequences`
One outreach sequence per lead.

| Column | Notes |
| --- | --- |
| `id` | identity PK |
| `lead_id` | FK -> `gc_agency_leads.id` |
| `status` | `active` / `stopped` / `completed` |
| `stop_reason` | required (non-empty) when `stopped`, e.g. `replied`, `opted_out`, `bounced` |
| `started_at`, `next_touch_at` | scheduling |
| `created_at`, `updated_at` | audit timestamps |

A partial unique index allows at most one `active` sequence per lead.

### `gc_agency_touches`
Individual emails in a sequence.

| Column | Notes |
| --- | --- |
| `sequence_id` | FK -> `gc_agency_sequences.id` |
| `touch_number` | 1-3, unique per sequence |
| `subject`, `body` | draft content |
| `status` | `draft` / `awaiting_approval` / `approved` / `sent` / `failed` / `cancelled` |
| `approved_by`, `approved_at` | who approved, when |
| `sent_at`, `provider_message_id` | send record; provider id unique when present |
| `footer_present` | `boolean not null default false` |

Database-enforced gates:

- `status in ('approved','sent')` requires `footer_present` (opt-out and
  postal address footer, as CAN-SPAM requires for commercial email).
- `status in ('approved','sent')` requires non-empty `approved_by` and
  `approved_at`, so nothing can be marked approved or sent without a recorded
  human approval.
- `status = 'sent'` requires `sent_at`.

### `gc_agency_replies`
Inbound replies, labelled by the classifier.

| Column | Notes |
| --- | --- |
| `lead_id` | FK -> `gc_agency_leads.id` |
| `received_at`, `from_addr`, `subject` | |
| `snippet` | at most 500 characters (store a preview, not the full message) |
| `label` | e.g. `interested`, `not_interested`, `opt_out`, `out_of_office` |
| `confidence` | 0-1, nullable |
| `handled` | `boolean not null default false` |

### `gc_agency_deals`
Pipeline opportunities.

| Column | Notes |
| --- | --- |
| `lead_id` | FK -> `gc_agency_leads.id` |
| `stage` | `new` / `replied` / `demo_booked` / `proposal_sent` / `won` / `lost` |
| `package`, `upfront_usd`, `monthly_usd` | integers >= 0 |
| `booked_at`, `won_at` | `won_at` required when `stage = 'won'` |
| `lost_reason` | |

### `gc_agency_invoices`
Invoice records. This table records facts; it never moves money.

| Column | Notes |
| --- | --- |
| `deal_id` | FK -> `gc_agency_deals.id` |
| `amount_usd` | integer >= 0 |
| `status` | `draft` / `sent` / `paid` / `void`; `paid_at` required when `paid` |
| `checkout_url` | provider-hosted checkout link |
| `provider`, `provider_ref` | unique together when `provider_ref` is set (webhook idempotency) |

### `gc_agency_metrics_daily`
One row per UTC day, shaped to match `app.revenue_metrics.daily_rollup()`.

`day` (date PK), `leads_found`, `emails_sent`, `replies`, `positive_replies`,
`bounces`, `opt_outs`, `demos_booked`, `proposals_sent`, `deals_won`,
`revenue_usd` — all integers, `not null default 0`, `>= 0`, with
`positive_replies <= replies`.

### View `gc_agency_funnel`
One zero-filled row per deal stage: `stage`, `stage_order`, `deal_count`.

## Indexes

Foreign keys: `sequences(lead_id)`, `touches(sequence_id)`,
`replies(lead_id, received_at desc)`, `deals(lead_id)`, `invoices(deal_id)`.
Status columns: `sequences(status, next_touch_at)`, `touches(status, id)`,
`replies(handled, label)`, `deals(stage, id)`, `invoices(status, id)`.

## Metrics module (`app/revenue_metrics.py`)

- `funnel(counts, stages=FUNNEL_STAGES)` — stage-to-stage conversion; a step
  whose source count is 0 reports `rate: None` (undefined), never divides by
  zero. Rates are not clamped (3 touches per lead means sends > leads).
- `daily_rollup(events, day)` — counts one UTC day of events (`lead_found`,
  `email_sent`, `reply{label}`, `bounce`, `opt_out`, `demo_booked`,
  `proposal_sent`, `deal_won{amount}`) into a metrics_daily-shaped dict.
  Unknown kinds and malformed events raise `MetricsError`.
- `health_flags(rollup)` — bounce rate > 3% (warning), opt-out rate > 1%
  (critical, `pause_sending`), zero replies after >= 150 sends (rewrite offer
  or targeting), reply rate vs a 0.45% benchmark once there are >= 150 sends.
  The benchmark is attributed to a Belkins 2026 study of ~7.5M cold emails, as
  cited in the build brief; it has not been independently verified here.
- `should_pause_sending(flags)` — true if any flag says `pause_sending`.
- `projection(sends_per_week, reply_rate, reply_to_demo, demo_to_win, upfront, monthly)`
  — expected weekly replies, demos, wins, upfront revenue and MRR added.
  Expected values, not promises.

## Rollback

`supabase/rollback/20261226000000_revenue_workflow_down.sql` drops the view and
the six new tables, children first, without `CASCADE`, so an unexpected
dependency stops the rollback instead of removing anything else. It deletes all
rows in those tables; back up first.
