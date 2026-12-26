# Outreach sequencer (cold-email planner)

**Status: IMPLEMENTED IN CODE · TESTED LOCALLY (47 unit tests) · NOT WIRED INTO THE API · NOT DEPLOYED**

Owner review of planned drafts: see [OUTREACH-APPROVALS.md](OUTREACH-APPROVALS.md).

**Not done: no sending, no email provider, not deployed.** This module plans and
renders drafts only. Nothing in it sends email, opens a network connection, or
marks a message "sent".

## Why it exists

Cold "free web-presence scan" emails were sent by hand from Gmail (~200 since
Nov 1) with no follow-ups and no physical postal address in the footer. This
planner adds a disciplined 3-touch sequence, hard stop rules, caps, and a
compliance footer that cannot be left off.

## Module

`app/outreach_sequencer.py` — pure, deterministic, stdlib-only.

| Touch | Business day | Purpose |
|---|---|---|
| 1 | 0 | Free web-presence scan email (quotes real audit findings if the lead has them; otherwise offers a scan without claiming one was done) |
| 2 | +3 after touch 1 | Short bump |
| 3 | +5 after touch 2 (day +8) | Break-up / closing the loop |

Saturdays, Sundays, and any passed-in holidays are never send dates. "Today"
is the business-local date in `America/Indiana/Indianapolis` (`local_today`);
the live routes pass `planning_holidays(today)` (US federal holidays as
observed, this year and next, from `us_federal_holidays`).

### Public functions

- `plan_due_touches(leads, touches, replies, suppressions, now, daily_cap=25, *, sender=None, known_bounces=(), holidays=())` → list of drafts, each `status="awaiting_approval"`.
- `render_touch(lead, touch_number, sender)` → `{"subject", "body", "footer"}`.
- `compliance_footer(sender)` → footer text; raises `ComplianceError` without a business name and a plausible physical postal address.
- `email_quality(email, known_bounces=())` → `{"email", "blocked", "flags"}`.
- `record_approval(draft, approved_by, now=None, *, postal_address=None)` → new approved draft with a pinned content hash. With `postal_address` the body's trailing footer must carry it.
- `assert_sendable(draft, suppressions=None, known_bounces=(), *, postal_address=None)` → raises `NotSendable` unless approved, unchanged since approval, footer intact (and carrying `postal_address`, when given), subject honest and free of line breaks, recipient not blocked/suppressed.
- `local_today(now=None)`, `us_federal_holidays(year)`, `planning_holidays(today)`, `trailing_footer(body)`, `postal_address_problem(body, address)`.
- Helpers: `sequence_state`, `suppressions_from_store`, `suppressions_from_replies`, `classify_reply_text`, `add_business_days`.

### Rules enforced

- **Stops permanently** on any reply (auto-replies included), bounce, opt-out, an owner-rejected draft, a lead with `contact_permission == "opted_out"`, or a suppression by email, prospect key, or whole domain.
- **Caps:** `daily_cap` per batch; at most one touch per recipient domain per day (free webmail such as gmail.com is capped per address instead). Touches already sent today and drafts in flight count against the domain cap.
- **Priority:** follow-ups before new leads, then score, then lead id.
- **Footer on every touch:** business name, physical postal address, "This is a business offer from …", and `Reply "stop" and we won't email you again.`
- **Subjects:** no `Re:`/`Fwd:` — the templates never use them and `assert_sendable` refuses one on touch 1. A subject with a line break or control character (for example from a lead name) is refused by `render_touch` (the planner skips that lead), `record_approval` and `assert_sendable`.
- **Email quality:** malformed and known-bounce addresses are blocked; role inboxes (info@, office@ …) and free webmail are allowed but flagged.

## Limits (honest)

- The postal-address check is a sanity check (digits, letters, no placeholder text). It does not verify that the address is real or registered.
- `email_quality` is syntax and heuristics only; it does not verify mailboxes exist.
- `suppressions_from_replies` only returns what should be suppressed; the caller must write it to the store. The store has no domain-suppression table yet, so domain suppressions are passed in by the caller.
- Classifying inbound replies (`classify_reply_text`) is a rough keyword check and leans toward treating anything stop-like as an opt-out.
- Compliance with CAN-SPAM or any other law remains the owner's responsibility, including honoring opt-outs in the real mailbox promptly.

## Integration (not done here)

Another change must add API routes, persist drafts/approvals in the store, and
— only after separate review — any sender. That sender must call
`assert_sendable(draft, suppressions=..., known_bounces=...)` immediately before
each send.
