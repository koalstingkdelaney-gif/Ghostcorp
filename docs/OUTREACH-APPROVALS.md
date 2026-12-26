# Outreach approval queue (owner-only)

**Status: IMPLEMENTED · TESTED locally (12 module tests + API tests) · NOT DEPLOYED · APPROVING NEVER SENDS**

**Owner console (`/owner/outreach`, Dec 26): IMPLEMENTED · TESTED via TestClient
(`tests/test_owner_console.py`, 10 tests, plus `tests/test_approval_api.py`) ·
JavaScript syntax-checked with `node --check` · NOT browser-tested (no browser in
the build sandbox) · NOT DEPLOYED.**

> **Update (persistent pipeline):** the API routes now store drafts as
> `gc_agency_touches` rows through `revenue_store` (`StoreApprovalQueue` in
> `app/revenue_pipeline.py`), in Supabase when configured. Route paths and
> response shapes are unchanged; `app/approval_queue.py` remains as the
> standalone module. See `docs/REVENUE-PIPELINE-RUNBOOK.md`.

> **Approving does not send. Sending is a separate step you run.**
> Nothing in this feature sends email, connects to a mail provider, or marks a
> draft "sent". There is no send endpoint.

## What it does

1. The owner (or a script holding the owner admin token) asks the API to plan
   today's outreach touches. The planner is `outreach_sequencer.plan_due_touches()`
   (3-touch sequence, compliance footer, stop rules, daily and per-domain caps).
2. The planned drafts are stored in an approval queue with a SHA-256 content
   hash over recipient, subject, body and footer.
3. The owner reviews each pending draft at `/owner/outreach` and approves it
   or rejects it (a reason is required). With a verified GitHub owner session
   the approval is recorded as `github:<login>`; with the admin token it is
   recorded as `admin-token:<name typed>`, so the audit shows the name was not
   verified.
4. Approved drafts are listed by `GET /api/outreach/approved` for a separate,
   owner-run sending step that this repository does not contain.

## Safety rules

| Rule | Where |
|---|---|
| Every API route needs the owner admin gate (`require_federation_admin`) | `app/main.py` |
| Mutations honor the global kill switch (`AGENCY_PAUSED` → 503) | `guard_mutation()` |
| Approval refused (409) if the stored draft no longer matches the hash taken when it was queued | `ApprovalQueue.approve` |
| Approval needs the hash the owner reviewed (`expected_hash`, sent by the page; 422 without it) and is refused (409) if it differs from the stored one | `approve` (both queues) and the route |
| Approval needs the configured sender postal address (`GHOSTCORP_SENDER_POSTAL_ADDRESS`) as a line of the draft's own trailing footer (422 if unset or missing); the export and Gmail payload re-check it | `record_approval`, `approve_touch`, `assert_sendable` |
| Once approved or sent, a touch's subject, body and approval record cannot change (DB trigger, migration `20261226180000`, mirrored in SQLite) | `gc_agency_touches_lock_content` |
| Concurrent requests are serialized on every shared SQLite connection (RLock) | `ApprovalQueue`, `Store`, `PipelineState`, `SqliteRevenueStore` |
| Approval goes through `outreach_sequencer.record_approval` (footer, opt-out line, business-offer label, subject) | `ApprovalQueue.approve` |
| A draft is decided once; approved/rejected rows never reopen (409) | `ApprovalQueue` |
| A lead/touch is not queued twice while pending or approved; a rejection stops that lead's sequence | `touch_history()` fed to the planner |
| Export re-runs `outreach_sequencer.assert_sendable` for each draft, looking up that draft's email and prospect key in the suppression tables directly (plus `domain` / `known_bounce` query values and recorded bounce replies), and reports `sendable_now` / `problem` | `approved_export()` |
| Responses carry `"outbound_contact": "disabled"` and `Cache-Control: no-store` | routes |

## Routes

| Method | Path | Body | Result |
|---|---|---|---|
| POST | `/api/outreach/queue` | same as `/api/outreach/plan` (`sender`, `touches`, `replies`, `domain_suppressions`, `known_bounces`, `daily_cap`, `now`) | `{"enqueued": [ids], "skipped": [...]}` |
| GET | `/api/outreach/queue` | — | `{"pending": [...], "count": n}` |
| POST | `/api/outreach/queue/{id}/approve` | `{"expected_hash": "<64 hex, required>", "approved_by": "Name (required with the admin token; ignored for an owner session)"}` | `{"draft": {...}, "status": "approved_not_sent"}` |
| POST | `/api/outreach/queue/{id}/reject` | `{"reason": "..."}` | `{"draft": {...}, "status": "rejected"}` |
| GET | `/api/outreach/approved` | optional query `domain=` and `known_bounce=` (repeatable) | `{"approved": [{"queue_id", "draft", "sendable_now", "problem"}], ...}` |
| GET | `/api/outreach/pause-state` | — | `{"paused", "health_flags", "latest_metrics_day", "last_event": {"action", "actor", "metrics_day", "detail", "created_at"} or null}` (read-only, added for the console) |
| GET | `/api/deals` | optional query `limit` (1–500, default 200), `include_closed` (default true) | `{"deals": [{"id", "lead_id", "lead_name", "stage", "package", "upfront_usd", "monthly_usd", "booked_at", "won_at", "lost_reason", "created_at", "updated_at", "allowed_next", "invoice_draft_allowed"}], "count", "stages"}` newest first (read-only, added for the console) |
| GET | `/owner/outreach` | — | static owner console shell (no data without the token or an owner session) |
| GET | `/owner/static/outreach-approvals.js` / `.css` | — | page assets (allow-listed names only) |

Errors: 403 without the token, 404 unknown id, 409 already decided or content
changed, 422 invalid input or non-compliant draft, 503 kill switch.

## Owner console

`/owner/outreach` is served by the API itself (same origin), so calls go to the
same host. If `/auth/me` reports a verified GitHub owner session, the page uses
it (cookie plus `X-CSRF-Token` on every call) and decisions (approve, resume)
are recorded under that login. Otherwise the owner types the admin token into a
password field; it is kept only in `sessionStorage` for that tab and sent as the
`X-Federation-Admin` header ("Forget token" clears it), and decisions are
recorded as `admin-token:<name typed>`. Every API value is rendered with
`textContent` or an input's `value`; there is no `innerHTML`, no inline script
or style, no external resource and no `localStorage`. The Gmail address you type
is kept in `sessionStorage` for the tab, like your name.

Six tabs (keyboard: arrow keys, Home, End), each loaded when first opened:

| Tab | What it does | Routes |
|---|---|---|
| Today | Pause state with the flags behind it and the last pause/resume event; **Resume** needs a typed reason (sent as `note`); weekly digest numbers, next step and text; "Run rollup" for one day (empty = yesterday); funnel counts | `GET /api/outreach/pause-state`, `POST /api/outreach/resume`, `GET /api/revenue/digest`, `POST /api/revenue/rollup/auto`, `GET /api/revenue/funnel` |
| Approvals | **Plan today's drafts** (configured sender and cap; refused while paused), then each pending draft: approve (sends the displayed content hash) or reject with a reason | `POST /api/outreach/queue` (empty body), `GET /api/outreach/queue`, `POST .../approve`, `POST .../reject` |
| Approved | Each approved touch with its send-time verdict. **Build Gmail draft payload** shows the JSON size and the raw message size, a read-only box and a Copy button, and says it creates nothing in Gmail. **Record as sent** takes the Gmail message id and thread id and needs a ticked "I already sent this email from Gmail" | `GET /api/outreach/approved`, `POST .../gmail-draft-payload`, `POST .../mark-sent` |
| Inbound | Open audit requests oldest first, with an overdue badge (older than one business hour), next step, **Draft reply** (shows the draft with a Copy button; not sent) and **Promote to deal** | `GET /api/inbound/requests`, `POST .../draft-reply`, `POST .../promote` |
| Deals | Funnel counts and each deal; **Advance** offers only the stages the stage machine allows next (Lost needs a reason); won deals get **Draft invoice** (pilot option for AI Front Desk, care plan for AI Website) showing lines and total; no checkout | `GET /api/deals`, `GET /api/revenue/funnel`, `POST /api/deals/{id}/advance`, `POST /api/deals/{id}/invoice-draft` |
| Replies | Paste a JSON array of Gmail messages (or `{"messages": [...]}`, up to 500); shows counts (recorded, booking drafts, suppressed, unmatched, already ingested, own mail), warnings and each booking reply draft with a Copy button and **Open a deal for lead #N** | `POST /api/replies/ingest`, `POST /api/deals` |

Headers on the page and its two assets:
`Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`,
plus `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
`X-Frame-Options: DENY`, `Cache-Control: no-store`. Only
`outreach-approvals.js` and `outreach-approvals.css` are served from
`/owner/static/`; any other name is 404.

## Storage

`app/approval_queue.py`, table `outreach_approval_queue` in the agency SQLite
file (`settings.db_path`, i.e. `AGENCY_DB_PATH`). Used standalone, the module
defaults to `GHOSTCORP_DB_PATH`, then `AGENCY_DB_PATH`, then `data/agency.db`.
SQLite only: this queue is not in the Supabase migration yet.

## Known gaps

- **No "sent" state.** Approved drafts stay in flight in the queue, so the
  planner will not plan touch 2 for that lead until a sent record exists. The
  owner-run sending step (not built) must record sends; until then follow-ups
  stay blocked for queued leads. This is deliberate: this repo never writes "sent".
- Rejecting one draft stops that lead's whole sequence (the sequencer's rule).
- The console has been checked with TestClient (page, headers, allowlist, the
  route and field contract its script reads) and `node --check`, not in a real
  browser: layout at phone width, focus order, clipboard and screen-reader
  behaviour are untested.
- The Copy buttons use the async Clipboard API, which needs a secure context
  (HTTPS or localhost); elsewhere the page says to copy by hand.
- The Resume reason is required by the page only; the API still accepts an
  empty `note` (curl clients unchanged).
- Not in the Supabase migration; on Supabase-backed deployments the queue still
  lives in the local SQLite file (ephemeral on free hosts without a disk).
- Not deployed.
