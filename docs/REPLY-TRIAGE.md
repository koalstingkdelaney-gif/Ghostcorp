# Reply triage

Status: **IMPLEMENTED**, **TESTED** (`tests/test_reply_triage.py`).

**Not done: no mailbox connection, nothing sent, not deployed.** No API route
exposes this module, and nothing in the repo calls it yet.

## What it is

`app/reply_triage.py` is a deterministic, rule-first, network-free classifier
for inbound replies to cold outreach (free web-presence scan / AI Front Desk
offer). Standard library only; no language model.

```python
classify_reply(subject, body, from_addr, headers=None) -> dict
# {"label", "confidence", "reasons", "actions", "sends_anything": False}

apply_triage(store, lead_email, result, *, today=None) -> dict
# {"lead_email", "label", "confidence", "suppressed", "suppression_reason",
#  "already_suppressed", "recorded_actions", "owner_items", "audit_events", "sent": False}

strip_quoted(body) -> str
suggested_reply(label, own_text) -> str
```

## Order of rules

Quoted text is removed first: lines starting with `>`, and everything from an
`On ... wrote:` line, an Outlook `-----Original Message-----` or underscore
separator, a `From: ... / Sent:` header block, or a forwarded-message marker.
Our own pitch and footer ("demo", "Reply STOP") therefore never trigger a label.

1. **bounce** — mailer-daemon / postmaster / Mail Delivery Subsystem sender,
   `delivery-status` report or `X-Failed-Recipients` header, subjects such as
   "Delivery Status Notification", "Undeliverable", "Returned mail"; or two or
   more body signals (550 5.1.1, "Address not found", "Your message wasn't
   delivered"). Checked on the full body because bounces quote the original.
2. **stop** — STOP, unsubscribe, opt out, remove me, take me off, do not
   contact, not interested, no thanks, spam/reporting, angry variants.
   **Stop wins every tie**: "Not interested right now" and "Sure, but take me
   off your list" are both stop.
3. **auto_reply** — `Auto-Submitted` (not `no`), `X-Autoreply`,
   `X-Autorespond`, `X-Auto-Response-Suppress`, `Precedence: auto_reply`,
   "Automatic reply:", "Out of office", standard away text.
4. **wrong_person** — wrong person/email, no longer works here, try our office manager.
5. **not_now** — maybe later, next quarter, busy season, after the holidays.
6. **interested** — yes/sure, how much, pricing, tell me more, send details,
   can you show, call me, demo.
7. **question** — the reply's own text contains `?` and nothing above matched.
8. **unknown** — anything else (flagged for the owner).

## Actions (intentions only — nothing is ever sent)

| Label | Actions |
|---|---|
| bounce | suppress email, reason `hard_bounce`; stop sequence |
| stop | suppress email, reason `opt_out` (`must_honor`); stop sequence. CAN-SPAM allows 10 business days; this records it immediately. |
| auto_reply | no change; pause sequence 2 days |
| wrong_person | stop sequence; flag for owner |
| not_now | stop sequence; nurture date +90 days |
| interested / question | stop sequence; `reply_draft_needed` item for owner approval with a suggested reply |
| unknown | flag for owner |

The suggested reply offers a 15-minute demo via the literal placeholder
`{BOOKING_LINK}` and signs off with `{SENDER_NAME}`. It quotes a price only
when the reply asked about price, and then only the AI Front Desk rate card
from `app/proposals.py` (`$299` setup + `$149/month`, web chat and email only).
A question draft contains an `[Owner: answer their question here ...]` line.

## What `apply_triage` writes

Only existing `Store` methods are used:

- `store.suppress(lead_email, "opt_out" | "hard_bounce")` for stop and bounce.
  The lead's address is suppressed, never the mailer-daemon sender.
  `Store.add_lead` already refuses suppressed addresses, so this is enforced.
- `store.log("reply_triage", "reply_triage.<event>", <json>)` once for the
  classification and once per action. The JSON holds the lead email, label,
  rule names, dates and owner-item metadata — never the reply body.

The store has **no** sequence, nurture-date or owner-review tables, so
"stop sequence", "pause until", "nurture on" and "reply_draft_needed" exist
only in the returned summary and the audit log. No job is queued. A future
outreach sender must read these before sending; that is not built.

## Known limits

- English-only keyword rules. Expect false positives toward stop
  ("Stop by the shop Tuesday" is labelled stop; "it went to my spam folder"
  is labelled stop). That is deliberate: a missed opt-out is worse than a lost lead.
- Body-only bounces need two signals; a terse bounce from an unusual relay
  with one signal and a normal sender may fall through to another label.
- Confidence is a fixed per-label base plus a small bump per extra rule hit;
  it is not a calibrated probability.
