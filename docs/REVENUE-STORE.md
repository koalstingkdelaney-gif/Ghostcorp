# Revenue store (`app/revenue_store.py`)

Persistence for the agency revenue workflow: outreach sequences, human-approved
touches, replies, deals, invoices and daily metrics.

## Status

| Item | Status |
| --- | --- |
| `RevenueStore` interface (`typing.Protocol`, runtime-checkable) | IMPLEMENTED |
| `SqliteRevenueStore` | IMPLEMENTED, TESTED (local SQLite, in-memory and on-disk) |
| `SupabaseRevenueStore` (PostgREST adapter) | IMPLEMENTED, TESTED with a fake HTTP client only; NOT exercised against the live Supabase project |
| Wiring into `app/main.py` / API routes | DONE (`revenue_pipeline.StoreApprovalQueue`); worker not wired |
| `SupabasePipelineState` + migration `20261226200000` (pipeline state columns/tables) | IMPLEMENTED, TESTED (local PostgreSQL 16 + fake HTTP client); migration NOT applied live |
| Migration `20261226220000` (one open deal per lead) + SQLite mirror | IMPLEMENTED, TESTED (local PostgreSQL 16 + SQLite); migration NOT applied live |
| Sending email | NOT PRESENT. Nothing in this module sends anything. |
| Charging or collecting money | NOT PRESENT. Invoices are records only. |

Tests: `tests/test_revenue_store.py` (75 tests), plus store-level checks in
`tests/test_revenue_pipeline_api.py`. Run with
`python -m pytest -q tests/test_revenue_store.py`.

## Tables

Both implementations use the six tables and the funnel view defined in
`supabase/migrations/20261226000000_revenue_workflow.sql`:
`gc_agency_sequences`, `gc_agency_touches`, `gc_agency_replies`,
`gc_agency_deals`, `gc_agency_invoices`, `gc_agency_metrics_daily`, view
`gc_agency_funnel`.

The SQLite schema has the same column names in the same order (a test checks
this against the migration file) and the same CHECK rules:

- a touch cannot be `approved` or `sent` unless `footer_present` is true;
- an `approved` or `sent` touch must have a non-empty `approved_by` and an
  `approved_at`;
- a `sent` touch must have `sent_at`;
- at most one `active` sequence per lead (partial unique index);
- `stop_reason` is required when a sequence is `stopped`;
- once a touch is `approved` or `sent`, its subject, body, `footer_present`,
  `approved_by` and `approved_at` cannot change and it cannot return to
  `draft`/`awaiting_approval` (trigger `gc_agency_touches_lock_content`;
  Postgres in migration `20261226180000_revenue_touch_content_lock.sql`);
- reply `snippet` is at most 500 characters; `confidence` is null or 0..1;
- a `won` deal needs `won_at`; a `paid` invoice needs `paid_at`;
- at most one open (not `won`/`lost`) deal per lead (partial unique index
  `gc_agency_deals_one_open_per_lead`; Postgres in migration
  `20261226220000_revenue_one_open_deal.sql`, NOT applied live). SQLite creates
  it at startup unless an older file already holds duplicates
  (`one_open_deal_enforced` is then False; `upsert_deal` still runs in one
  `BEGIN IMMEDIATE` transaction there);
- one invoice per `(provider, provider_ref)`; one touch per
  `provider_message_id`; `positive_replies <= replies`.

Pipeline state (not part of `RevenueStore`): migration
`20261226200000_revenue_pipeline_state.sql` adds seven nullable columns to
`gc_agency_touches` in Postgres (`queued_email`, `queued_prospect_key`,
`planned_for`, `quality_flags`, `content_hash`, `approval_hash`,
`gmail_thread_id`) plus tables `gc_agency_processed_messages` and
`gc_agency_pipeline_events`. The SQLite revenue schema does not get these
columns; locally the same facts stay in `revenue_pipeline.PipelineState`.
`app/pipeline_state.py` (`SupabasePipelineState`) reads and writes them only
when `GHOSTCORP_PIPELINE_STATE_BACKEND=supabase`. Status: IMPLEMENTED, TESTED
on a throwaway local PostgreSQL 16 and with a fake HTTP client; **NOT applied
live**. See `docs/REVENUE-PIPELINE-RUNBOOK.md` ("Pipeline state").

Differences from Postgres: SQLite has no foreign key from `lead_id` to a leads
table (leads may live in another database), timestamps are ISO-8601 UTC text,
and booleans are 0/1 integers (returned as Python `bool` for touches).

## Methods

| Method | Behaviour |
| --- | --- |
| `start_sequence(lead_id) -> int` | Idempotent: returns the existing active sequence id, else creates one. On Supabase a lost race on the unique index (409) re-reads the winner. |
| `stop_sequence(sequence_id, reason) -> bool` | Reason required. Only stops an `active` sequence; cancels its `draft`/`awaiting_approval`/`approved` touches. Returns False if it was not active. |
| `save_draft(sequence_id, draft) -> touch_id` | Takes the dict from `outreach_sequencer.plan_due_touches`/`render_touch`. Stores `awaiting_approval`; `footer_present` is derived from the body: its own trailing footer block must carry the opt-out line and the business-offer label and equal `draft['footer']`. Refuses a non-active sequence, a lead mismatch, touch numbers outside 1..3 and duplicates. |
| `approve_touch(touch_id, approved_by, postal_address=None) -> dict` | Only from `awaiting_approval`, sequence must be active. Re-verifies the stored touch: `footer_present`, opt-out line and "business offer" label in the body's trailing footer, the configured postal address there when `postal_address` is given (`""` = not configured, refused), a non-empty subject without line breaks. Records approver and time. |
| `reject_touch(touch_id, reason) -> dict` | Cancels an unsent draft and stops the sequence with `stop_reason = "owner_rejected: <reason>"` (on Supabase the sequence is stopped first, so a failure part-way leaves the lead stopped). The planner then sees that touch as `rejected` and never re-plans the lead. |
| `mark_sent(touch_id, provider_message_id) -> dict` | RECORDS a send done elsewhere. Refuses unless `approved`. Idempotent for the same provider id; refuses a provider id already on another touch. Touch 3 sent completes the sequence. |
| `list_touches(status=None, limit=100)` | Oldest first; status validated. |
| `touch_history_for_planner()` | `[{lead_id, touch_number, status, sent_at}]` for `plan_due_touches`. |
| `blocked_lead_ids()` | Lead ids with a stopped/completed sequence and no active one. Callers should drop these leads before planning (the planner cannot see a sequence stopped before any touch existed). |
| `record_reply(lead_id, from_addr, subject, snippet, label, confidence) -> int` | Snippet truncated to 500 characters; sender lower-cased. Stops the lead's active sequence with `reply:<kind>` (the sequencer stops on every reply, auto-replies included). |
| `replies_for_planner()` | `[{lead_id, kind, email?}]`; triage labels map `stop→opt_out`, `bounce→bounce`, `auto_reply→auto_reply`, anything else `→reply`. Bounces carry no email (their sender is a mailer daemon). |
| `upsert_deal(lead_id, stage, package, upfront, monthly) -> int` | Updates the lead's newest open deal (not won/lost) or creates one. Sets `booked_at`/`won_at` once. On Supabase, a lost insert race (409 from the one-open-deal index) re-reads and returns the winner's deal unchanged. |
| `set_deal_stage(deal_id, stage, lost_reason='') -> dict` | `lost_reason` kept only for `lost`. Reopening a closed deal while the lead has another open deal raises `RevenueStoreError`. |
| `stop_active_sequence_for_lead(lead_id, reason) -> int or None` | Stops the lead's active sequence (cancelling unsent touches) and returns its id; None when there is none. Used when an inbound request is promoted (`inbound_promoted`) or a deal is opened (`deal_opened`). |
| `create_invoice_draft(deal_id, amount_usd) -> int` | Deal must exist. Status `draft`. |
| `mark_invoice_paid(invoice_id, provider, provider_ref, paid_at) -> dict` | Records a provider confirmation. Idempotent on `(provider, provider_ref)` (returns `already_paid: True`); refuses the same ref on another invoice, a void invoice, or a paid invoice with a different ref. |
| `upsert_metrics_day(row) -> dict` | Accepts `revenue_metrics.daily_rollup` output; unknown columns and negative counts refused. |
| `funnel()` | Zero-filled `[{stage, stage_order, deal_count}]` from the view. |
| `open_deal_for_lead(lead_id)` | Newest deal that is neither won nor lost, or `None` (read-only). |
| `invoices_for_deal(deal_id)` | The deal's invoices by id (read-only). |
| `latest_metrics_day()` | Most recently written metrics row by `updated_at`, or `None`; feeds the sending-health brake. |

Business-rule refusals raise `RevenueStoreError` (a `ValueError`) and change
nothing. A direct write that breaks a CHECK rule raises the database's own
integrity error.

## Supabase adapter

- Subclasses `SupabaseCoreStore`, so it has the same request path and error
  discipline as `SupabaseAgencyStore`: `apikey` and `Authorization: Bearer`
  headers with the service-role key, HTTPS required, no redirects, no proxy
  environment, `raise_for_status()` on every response, `RuntimeError` on an
  unexpected payload shape. 409 conflicts are translated only where they mean
  something (start race, duplicate touch, duplicate provider ids).
- Credentials come only from the constructor or `SUPABASE_URL` /
  `SUPABASE_SERVICE_ROLE_KEY`. Anon/publishable keys are never read, and a key
  that is a publishable key (`sb_publishable_…`) or a JWT with role `anon` or
  `authenticated` is refused at construction.
- State-changing PATCHes carry guard filters (for example
  `status=eq.awaiting_approval&footer_present=is.true`), so a concurrent change
  makes the call fail instead of overwriting.
- List reads page with `limit`/`offset` (1,000 rows a page), since Supabase caps
  rows per response. A full read that would exceed 50,000 rows raises instead
  of returning a silently truncated list.
- Multi-step operations (for example reject = cancel touch, then stop sequence)
  are separate HTTP calls, not one database transaction. A failure between the
  calls leaves the first change in place; each step is safe to retry.

## Known gaps

- The Supabase adapter has not been run against the live project. The first
  real run should be read-only (`health()`, `funnel()`), then one write on a
  test lead the owner approves.
- Not wired into the worker yet.
- Migration `20261226200000` (pipeline state) is not applied live; Supabase
  pipeline state stays off until the owner applies it.
- No RPC/stored procedure for multi-table atomicity on Supabase (see above).
- `touches` has no column for a reject reason; it is kept in the sequence's
  `stop_reason`.
- The approval check re-verifies footer markers in the stored body; it cannot
  re-check the exact footer text because the table stores no footer column.
