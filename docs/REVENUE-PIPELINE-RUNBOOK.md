# Revenue pipeline runbook (owner steps)

One persistent pipeline for local-business outreach: plan → approve → Gmail
draft → you send from Gmail → record it → ingest replies → deal → invoice
draft → daily health check.

> **Nothing in this backend sends email, creates Gmail drafts, charges money or
> contacts anyone.** Every route is owner-only (`X-Federation-Admin` token or a
> signed-in owner session) and every response says `"outbound_contact": "disabled"`.
> You send each email yourself from Gmail.

## Status by feature

| Feature | Status |
|---|---|
| Env config (`REVENUE_STORE_BACKEND`, sender, booking URL, daily cap) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Drafts stored as `gc_agency_touches` rows via `revenue_store` (SQLite or Supabase) | IMPLEMENTED · TESTED (SQLite; Supabase via an in-memory fake PostgREST) · NOT DEPLOYED |
| Owner review page `/owner/outreach` (approve / reject) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Owner console at `/owner/outreach`: Today, Approvals, Approved (Gmail payload + record sent), Inbound, Deals, Replies tabs (steps 2–9 below without curl, except the rollup with events you supply) | IMPLEMENTED · TESTED via TestClient (`tests/test_owner_console.py`, 10 tests) · JS syntax-checked with `node --check` · NOT browser-tested · NOT DEPLOYED |
| Read routes for the console: `GET /api/outreach/pause-state`, `GET /api/deals` | IMPLEMENTED · TESTED via TestClient · NOT DEPLOYED |
| Gmail draft payload (`users.drafts.create` body; route creates nothing) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Record a touch as sent (`mark-sent`) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Reply ingest (triage, record reply, stop sequence, suppress stop/bounce, booking reply drafts, idempotent) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Deals (open, advance under the stage machine) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Invoice drafts (rate card, no checkout) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Daily rollup + sending-health brake (423 until you resume) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Pipeline state in SQLite (`PipelineState`, default) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Pipeline state in Supabase (`SupabasePipelineState`, opt-in via `GHOSTCORP_PIPELINE_STATE_BACKEND=supabase`) | IMPLEMENTED · TESTED (fake PostgREST + parity tests with SQLite) · NOT DEPLOYED |
| Migration `20261226200000_revenue_pipeline_state.sql` (+ rollback) | IMPLEMENTED · TESTED on a throwaway local PostgreSQL 16 (both orders with `20261226180000`, rollback, reapply) · **NOT APPLIED live** |
| Migration `20261226220000_revenue_one_open_deal.sql` (+ rollback): one open deal per lead | IMPLEMENTED · TESTED on a throwaway local PostgreSQL 16 after every earlier migration (refuses a 2nd open deal, duplicate pre-check, rollback, reapply) · **NOT APPLIED live** (live `gc_agency_deals` had 0 rows) |
| Reading Gmail, creating Gmail drafts, sending | NOT IMPLEMENTED here, by design: your own tooling / you |
| Hosted checkout for invoices | NOT IMPLEMENTED (separate, owner-approved step) |

Tests: `tests/test_revenue_pipeline_api.py` (41 tests: end-to-end routes, warm-lead
guards, pin-before-approve, batch reply lookups, one open deal per lead, 7-day
health window), `tests/test_pipeline_state.py` (35 tests: Supabase state store,
SQLite parity, fail-closed checks and error mapping, keyset/capped scans,
fresh-host end-to-end routes, migration text),
plus the existing `tests/test_approval_api.py` and `tests/test_revenue_workflow_api.py`,
now wired to the store-backed queue.

## 0. Or use the owner console

Steps 2 to 9 (all but the rollup with events you supply) can be done at `$API/owner/outreach` instead of
curl: sign in with GitHub (owner session) or paste the admin token, then use the
tabs. **Today**: pause state, flags, Resume (needs a typed reason), weekly
digest, daily rollup. **Approvals**: steps 2–3 ("Plan today's drafts" queues with the configured sender and cap). **Approved**: steps 4–5 (enter your
Gmail address once; "Build Gmail draft payload" creates nothing in Gmail; "Record
as sent" needs the Gmail message id and thread id). **Inbound**: reply drafts and
promotion for site requests. **Deals**: steps 7–8 (only the allowed next stages
are offered). **Replies**: step 6 (paste the JSON array). The console is
TESTED via TestClient only, not in a real browser, and NOT DEPLOYED; the curl
steps remain the reference. See `docs/OUTREACH-APPROVALS.md`.

## 1. Set environment variables (deployment only, never Git)

| Variable | Needed for | Notes |
|---|---|---|
| `FEDERATION_ADMIN_TOKEN` | every owner route | already used by the rest of the API |
| `GHOSTCORP_SENDER_BUSINESS_NAME` | drafts | appears in the compliance footer |
| `GHOSTCORP_SENDER_POSTAL_ADDRESS` | drafts | a real street address or PO box (CAN-SPAM). Without it, queueing returns 422 unless the request carries `sender` |
| `GHOSTCORP_BOOKING_URL` | booking reply drafts | https on calendar.google.com, calendar.app.google, cal.com or calendly.com. If unset, the `{BOOKING_LINK}` placeholder is left in the draft with a warning |
| `GHOSTCORP_OUTREACH_DAILY_CAP` | queueing | drafts queued per day, default 25, max 50. A request can lower it, never raise it |
| `REVENUE_STORE_BACKEND` | storage | `sqlite` or `supabase`; defaults to `AGENCY_STORE_BACKEND` |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Supabase mode | Supabase is used only when **both** are set; otherwise SQLite at `AGENCY_DB_PATH` |
| `AGENCY_DB_PATH` | local state | must be on a persistent disk (see "Pipeline state" below) |
| `GHOSTCORP_PIPELINE_STATE_BACKEND` | pipeline state | `sqlite` (default) or `supabase`. Leave unset until migration `20261226200000` is applied. `supabase` also needs the Supabase revenue store, otherwise the app refuses to start |

Use the same backend for leads and revenue tables: in Supabase, revenue rows
reference `gc_agency_leads(id)`, so `AGENCY_STORE_BACKEND=supabase` too.

Below, `$API` is your backend URL and `$TOKEN` your admin token (placeholders).

## 2. Queue today's drafts

```sh
curl -sX POST "$API/api/outreach/queue" -H "X-Federation-Admin: $TOKEN" \
  -H 'Content-Type: application/json' -d '{}'
```

Returns `enqueued` (touch ids), `skipped`, and `daily_cap` (`cap`,
`already_queued_today`, `remaining`). Leads that replied, opted out, bounced,
were rejected or finished their 3 touches are never planned again. Returns
**423** while the health brake is on (step 9).

## 3. Review and approve at `/owner/outreach`

Open `$API/owner/outreach`, paste the admin token (kept only in this browser
tab), enter your name, read each draft and its footer, then **Approve (does
not send)** or **Reject** with a reason. A rejection stops that lead for good.
Approval is refused if the draft changed since it was queued or since you
loaded it.

## 4. Build the Gmail draft payload

```sh
curl -sX POST "$API/api/outreach/approved/<touch_id>/gmail-draft-payload" \
  -H "X-Federation-Admin: $TOKEN" -H 'Content-Type: application/json' \
  -d '{"from_addr": "<your gmail address>"}'
```

`payload` is the body for Gmail **`users.drafts.create`** only. This route
creates nothing in Gmail (`"creates_gmail_draft": false`). It re-checks that
the touch is approved, unchanged since approval, carries the footer and is not
suppressed (409 otherwise). Your own tooling, or you by hand, creates the draft.

## 5. Send from Gmail, then record it

Review the draft in Gmail and send it yourself. Then record it, with the Gmail
message id and thread id of the sent mail:

```sh
curl -sX POST "$API/api/outreach/approved/<touch_id>/mark-sent" \
  -H "X-Federation-Admin: $TOKEN" -H 'Content-Type: application/json' \
  -d '{"provider_message_id": "<gmail message id>", "thread_id": "<gmail thread id>"}'
```

This only records what you did. **Replies are matched only to touches recorded
here**; a reply to an unrecorded touch is counted as `unmatched` and ignored.
Recording sent also starts the clock for touch 2 (3 business days) and touch 3.

## 6. Ingest replies

Fetch inbox messages read-only with your own tooling (search string:
`gmail_bridge.gmail_search_query(since)`, e.g. `in:inbox -from:me after:2026/12/20`)
and post them, Gmail `messages.get` "full" shape or the simple
`{id, threadId, sender, subject, plaintextBody, date, labelIds}` shape:

```sh
curl -sX POST "$API/api/replies/ingest" -H "X-Federation-Admin: $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"owner_address": "<your gmail address>", "messages": [ ... ]}'
```

For each matched reply: it is stored in `gc_agency_replies` (stopping the
lead's sequence), stop and bounce addresses are suppressed, and `interested` /
`question` replies come back in `booking_drafts` for you to edit and send
yourself. Message ids are remembered: re-posting the same messages changes
nothing (`skipped_processed`). Your own mail (SENT/DRAFT label or from
`owner_address`) is skipped.

## 7. Open and advance deals

```sh
curl -sX POST "$API/api/deals" -H "X-Federation-Admin: $TOKEN" \
  -H 'Content-Type: application/json' -d '{"lead_id": 123, "package": "AI Front Desk"}'
curl -sX POST "$API/api/deals/<deal_id>/advance" -H "X-Federation-Admin: $TOKEN" \
  -H 'Content-Type: application/json' -d '{"to_stage": "demo_booked"}'
```

Prices come from the rate card (`app/proposals.py`), never from the request.
`POST /api/deals` returns the lead's open deal if one exists. Stages move one
step at a time: replied → demo_booked → proposal_sent → won, or to `lost`
with a `lost_reason`.

## 8. Invoice draft

```sh
curl -sX POST "$API/api/deals/<deal_id>/invoice-draft" -H "X-Federation-Admin: $TOKEN" \
  -H 'Content-Type: application/json' -d '{}'
```

Won deals only. AI Front Desk = $299 setup + $149 first month = **$448**.
Stored as a `draft` in `gc_agency_invoices` with no checkout URL; repeating the
call returns the same draft. Creating a hosted checkout and collecting payment
are separate steps you approve.

## 9. Daily rollup and the health brake

```sh
curl -sX POST "$API/api/revenue/rollup" -H "X-Federation-Admin: $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"day": "2026-12-28", "events": [{"kind": "email_sent", "at": "2026-12-28T15:00:00Z"}, ...]}'
curl -s "$API/api/revenue/funnel" -H "X-Federation-Admin: $TOKEN"
```

Event kinds: `lead_found`, `email_sent`, `reply` (with `label`), `bounce`,
`opt_out`, `demo_booked`, `proposal_sent`, `deal_won` (with `amount`). The row
is saved to `gc_agency_metrics_daily`. If opt-outs exceed 1% of sends, the
response says `should_pause_sending: true` and **queueing and Gmail payloads
return 423** with the flags until you resume.

The pause decision looks at the **trailing 7 local days**, not just one day:
sends and replies are summed over the window, and opt-outs and bounces count
for the days you have not yet acknowledged with a resume. Opt-outs that arrive
on a weekend with no sends therefore still pause on Monday's check, while a
spike you already reviewed and resumed does not re-pause every day for a week
(a day rolled up again after your resume counts again). `health_flags` stays the
latest day's own flags, for display; `window` / `window_flags` (also on
`GET /api/outreach/pause-state`, the 423 body and the console's Today tab) show
the 7-day numbers behind the decision.

To resume:

```sh
curl -sX POST "$API/api/outreach/resume" -H "X-Federation-Admin: $TOKEN" \
  -H 'Content-Type: application/json' -d '{"resumed_by": "<your name>", "note": "why"}'
```

Who resumed is written to the audit log: `github:<login>` for a verified owner
session, `admin-token:<your name>` when the admin token is used.

## Pipeline state

Facts the original revenue tables have no columns for: the content hash taken
at queueing (with the queued recipient, prospect key, planned day and quality
flags), the approval hash pinned at approval, Gmail thread ids, processed
message ids and pause/resume events.

**Default: local SQLite** at `AGENCY_DB_PATH`, in both store modes (tables
`gc_pipeline_touch_meta`, `gc_pipeline_processed_messages`,
`gc_pipeline_control`). If that file is lost, the pipeline fails closed:
approving needs the hash shown on the review page, an approved touch without a
pinned approval hash cannot get a Gmail payload (reject and re-plan it), a pause
derived from the latest metrics row stays on until you resume, and already
ingested messages would be ingested again.

**Opt-in: Supabase** (for diskless or redeployed hosts). Status: migration
IMPLEMENTED and TESTED on a throwaway local PostgreSQL 16 only, **NOT applied
live**. Steps, each needing your approval:

1. Back up the project, then apply
   `supabase/migrations/20261226200000_revenue_pipeline_state.sql`. It is
   additive: seven nullable columns on `gc_agency_touches` (`queued_email`,
   `queued_prospect_key`, `planned_for`, `quality_flags`, `content_hash`,
   `approval_hash`, `gmail_thread_id`), two partial indexes, a write-once
   trigger, and two new tables `gc_agency_processed_messages` and
   `gc_agency_pipeline_events` (RLS on, no policies, anon/authenticated
   revoked, service role select+insert only). It works before or after
   `20261226180000` (content lock); each creates only its own trigger.
2. Set `GHOSTCORP_PIPELINE_STATE_BACKEND=supabase` (with
   `REVENUE_STORE_BACKEND=supabase` and both Supabase variables) and redeploy.
3. The first request checks the tables and columns. If they are missing or
   Supabase is unreachable, pipeline routes answer **503** with the migration
   name and record nothing; there is no silent fallback to SQLite (that could
   re-process replies or forget approvals). After that check, a write the
   database refuses (write-once trigger or CHECK rule: SQLSTATE 23514, P0001,
   23505, ...) answers **409**; the schema disappearing later (42P01, 42703,
   PGRST20x, 404) answers 503 and the next request checks the schema again; any
   other HTTP or network failure answers 503. No raw HTTP error reaches a
   route as a 500.

Existing SQLite state is not copied over. Touches queued or approved before the
switch show `integrity: unverified`; an approved touch with no pinned approval
hash is not sendable until it is repaired (below) or rejected and re-planned. Processed message ids from SQLite
are not carried over, so do not re-ingest old messages right after switching
(or ingest only messages newer than the switch).

Approval order (both stores): the approval hash is pinned in pipeline state
**before** the revenue store records the approval, so if pipeline state is
unavailable (503) the touch stays `awaiting_approval` and you can simply approve
it again. An approved touch that has no pinned hash (approved by an older host
or before pinning existed) can be repaired by approving it again with the
content hash shown on the review page: the hash is pinned, the original approver
and time are kept, and the response says `repinned: true`. A touch that is
already approved *and* pinned answers 409.

Reply ingest looks up only the batch's own message ids (`processed_among`) and
Gmail threads (`sent_threads(thread_ids=...)`), in chunks of `message_id=in.(...)`
/ `gmail_thread_id=in.(...)` with quoted values, so it never depends on a
full-table scan. The remaining full scans (`processed_ids()`, `sent_threads()`
without ids, `queued_on`) page by key rather than offset and raise
`PipelineStateScanCapped` (503) past 50,000 rows instead of truncating.

Write-once rules (both stores): an approval hash and a Gmail thread id are set
once; repeating the same value is a no-op, a different value is refused (409).
In Postgres the trigger also refuses changing or clearing any of the seven
columns once a touch has been approved (a NULL may still be filled once, for
touches approved before the migration). Rollback:
`supabase/rollback/20261226200000_revenue_pipeline_state_down.sql` (destructive
for that state; unset the flag first; run before rolling back `20261226000000`).

## Known gaps

- `POST /api/revenue/rollup` takes events you supply; `POST /api/revenue/rollup/auto`
  (and the console's "Run rollup") derives them from stored rows.
- The owner console is not browser-tested; the manual `POST /api/revenue/rollup`
  with your own events, and queueing with a per-request `sender`, cap or
  suppression list, are still API calls.
- No Gmail reader or draft creator is included or connected.
- Supabase pipeline state needs migration `20261226200000` applied live
  (written and tested locally, NOT applied); until then the default SQLite
  state needs a persistent disk.
- Reply ingest records the reply, then marks the message processed: two
  writes, not one transaction. A crash between them can record one reply twice
  on the next ingest (in either store).
- No tool copies existing SQLite pipeline state into Supabase.
