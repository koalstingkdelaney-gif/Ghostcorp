# Inbound pipeline: website-audit requests (warm leads)

People who submit the public website-audit form (`POST /api/public/website-audit-requests`)
asked to hear from us and ticked the consent box. They are the warmest leads the
business gets. Cold email at 25/day is projected at roughly one sale per 14 weeks;
an inbound request answered the same day is worth far more. This pipeline helps the
owner answer fast and track the lead as a deal.

> **Nothing here sends email, creates Gmail drafts, starts a sequence, charges money
> or contacts anyone.** Every route is owner-only (`X-Federation-Admin` token or a
> signed-in owner session), writes are blocked by the `AGENCY_PAUSED` kill switch,
> and every response says `"outbound_contact": "disabled"`. You send the reply
> yourself.

Code: `app/inbound_pipeline.py`. Tests: `tests/test_inbound_pipeline.py`.

## Status

| Feature | Status |
|---|---|
| `speed_to_lead` reply draft (findings, booking link, rate card, footer, opt-out) | IMPLEMENTED · TESTED · NOT DEPLOYED |
| `promote_to_deal` (inbound lead + deal at `replied`, idempotent, no sequence) | IMPLEMENTED · TESTED (SQLite) · NOT DEPLOYED |
| Cold planner skips inbound leads and leads with an open deal | IMPLEMENTED · TESTED (SQLite; Supabase read path via fake PostgREST) · NOT DEPLOYED |
| Business-hour age + "older than 1 business hour" flag | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Owner routes `GET /api/inbound/requests`, `POST .../draft-reply`, `POST .../promote` | IMPLEMENTED · TESTED · NOT DEPLOYED |
| Owner UI page for the inbound queue | NOT IMPLEMENTED |
| Recording that the reply was actually sent | NOT IMPLEMENTED (you send from your own mail) |
| Alerting the owner when a request goes overdue | NOT IMPLEMENTED (the list route only flags it) |

## Routes

All under `/api/inbound`, owner-only.

| Route | What it does |
|---|---|
| `GET /requests?limit=300` | Open requests (not `CUSTOMER_DECLINED` / `DELIVERED`), **oldest first**, each with `next_step` (from `service_workflow.next_step`), `contact_permission`, `age_seconds`, `age_business_seconds`, `older_than_1_business_hour`, `audit_findings`, `reply_draft_ready`, `promoted`, `deal_id`. Top-level `overdue` counts flagged requests. Read-only. |
| `POST /requests/{id}/draft-reply` | Builds the speed-to-lead draft and stores it locally as the request's latest draft. Body (optional): `{"booking_url": "...", "sender": {"business_name", "postal_address", "from_name"}}`. Defaults: `GHOSTCORP_BOOKING_URL`, `GHOSTCORP_SENDER_BUSINESS_NAME`, `GHOSTCORP_SENDER_POSTAL_ADDRESS`. 422 if either is missing or invalid, or if the address is suppressed; 404 unknown id; 409 for a closed request. |
| `POST /requests/{id}/promote` | Creates or finds the lead and opens a deal at `replied`. Calling it again returns the same deal with `created: false`. Stops the lead's active cold sequence, if any (`sequence_stopped`). 422 if the address is suppressed, for new and existing leads alike. |

Example (placeholders, not real values):

```sh
curl -s "$API/api/inbound/requests" -H "X-Federation-Admin: $TOKEN"
curl -sX POST "$API/api/inbound/requests/<id>/draft-reply" -H "X-Federation-Admin: $TOKEN"
curl -sX POST "$API/api/inbound/requests/<id>/promote" -H "X-Federation-Admin: $TOKEN"
```

## The reply draft

- Subject: `Your website audit request for <business>` (no `Re:`/`Fwd:`).
- Thanks them and names their site.
- Up to **3 audit findings** when the audit has been recorded
  (`POST /api/service/requests/{id}/audit`); findings about our crawler's own trouble
  (refused, robots.txt, unreachable) are never quoted. Without findings it says the
  audit is in progress.
- Offers a **15-minute walkthrough** via the booking link. The link must be https on
  `calendar.google.com`, `calendar.app.google`, `cal.com` or `calendly.com`
  (`deal_pipeline.validate_booking_url`), default port, no user info.
- Quotes **only the rate card** (`app/proposals.PACKAGES`) for the package they picked
  on the form, and says scope is confirmed before any work or payment and never to
  send card details by email. A package not on the card gets no price.
- Signed with the sender's `from_name` (defaults to the business name).
- Ends with a footer: business name, postal address, "You're receiving this because
  you requested a website audit from …", and the opt-out line
  `Reply "stop" and we won't email you again.` A reply to their own request is
  transactional, but the footer is kept for safety.
- Any CR/LF or control character in the recipient, subject, business name or sender
  name is refused (422), never cleaned.
- Returned with `status: awaiting_owner_approval`, `sends_anything: false` and a
  `content_hash` of recipient + subject + body.

## Promotion and contact permission

- The lead is created in the agency store with `source=inbound_audit_request`,
  `prospect_key=inbound:<request id>`, `status=inbound`.
- `contact_permission` is `explicit_opt_in` **only** when the service workflow
  recorded the form's consent (`website_service_intake.consent_recorded = 1`, shown by
  `next_step` as `recorded`). The public route refuses requests without consent, so
  new requests have it; legacy requests without an intake row stay `not_recorded`,
  and the response says so in `notes`.
- If a lead with that email already exists (e.g. from cold discovery), it is reused
  and its source and permission are **not** changed; `notes` says so.
- A suppressed address (earlier opt-out or bounce, a suppressed prospect key on the
  existing lead, or a lead marked `contact_permission=opted_out`) is refused with 422,
  by both promotion and the reply-draft route, whether the lead is new, already
  exists or was promoted before: review it by hand before any contact.
- If the lead already has an open deal, that deal is returned unchanged (a deal at
  `demo_booked` is never moved back to `replied`).

### Package rules

From the recorded audit findings (crawler-trouble findings ignored):

1. Two or more site-foundation findings (not HTTPS, non-200 homepage, no mobile
   viewport, no `<title>`, no meta description, no `<h1>`, very heavy, slow) →
   **AI Website**.
2. Otherwise, "no visible call to action" → **AI Front Desk** (enquiries are being
   missed; web chat and email follow-up address that).
3. Otherwise, one foundation finding → **AI Website**.
4. No usable findings → the package they picked if it is AI Website or AI Front
   Desk, else **AI Website**.

Prices come from the rate card. `package_reason` in the response says which rule fired.

## Never cold-sequenced

- `outreach_sequencer.plan_due_touches` skips any lead whose `source` is in
  `INBOUND_LEAD_SOURCES` (`inbound_audit_request`).
- `StoreApprovalQueue.blocked_lead_ids` now also includes every lead with an open
  deal (`revenue_store.open_deal_lead_ids()`), so both `/api/outreach/plan` and
  `/api/outreach/queue` skip them. Promotion never calls `start_sequence`.
- Promotion stops a cold sequence the lead already had (stop reason
  `inbound_promoted`), which cancels its unsent touches (draft, awaiting approval or
  approved). `POST /api/deals` does the same with reason `deal_opened`.
- Approval refuses a cold touch whose lead has an open deal (409), and the approved
  export and Gmail draft-payload route mark such a touch not sendable.

## Business hours

Age is counted in business time: Monday-Friday, 09:00-17:00
`America/Indiana/Indianapolis`, US federal holidays (as observed) excluded. A request
is flagged when more than one business hour has passed since it arrived; a request
sent Friday 16:30 is flagged after Monday 09:30.

## Local state

`InboundLedger` keeps two tables in the same SQLite file as the service workflow
(`AGENCY_DB_PATH`): `gc_inbound_promotions` (request → lead, deal) and
`gc_inbound_reply_drafts` (latest draft per request). They are **not** in Supabase.

## Known gaps

- The ledger is SQLite only; on an ephemeral disk the "already promoted" and "draft
  ready" markers are lost (promotion stays idempotent through the open deal).
- Through the route (which uses the ledger) a request is promoted once, even after
  its deal is won or lost. `promote_to_deal` called without a ledger would open a new
  deal once the old one is closed.
- No overdue notification and no record of the reply being sent.
- Rules are English-only and match the crawler's own finding wording in
  `app/audit_site.py`; changing that wording changes the package rules.
