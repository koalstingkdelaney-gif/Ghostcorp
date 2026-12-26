# Gmail bridge (translation layer)

Status: **IMPLEMENTED**, **TESTED** (`tests/test_gmail_bridge.py`, 33 tests).

**NOT connected to Gmail. Creates no drafts and sends nothing by itself.**
No API route calls it, no job calls it, it holds no credentials and imports no
Google client. It is a pure, network-free, stdlib-only translation layer.

## What it is for

The owner sends outreach from their own Gmail. A future, separately reviewed
job will:

1. read Gmail **read-only** (search + `users.messages.get` format `full`),
2. hand the JSON to this module to normalize, match and triage replies,
3. for touches the owner has **approved**, call `users.drafts.create` with the
   payload from `draft_payload_for_touch`, so the draft appears in Gmail for
   the owner to review and send themselves.

That job does not exist yet. This module never builds a `users.messages.send`
or `users.drafts.send` request, and the caller must pass the payload only to
`users.drafts.create` (`DRAFT_ENDPOINT`).

## API (`app/gmail_bridge.py`)

```python
normalize_gmail_message(msg) -> dict
# {message_id, thread_id, from_addr, subject, body_text, received_at,
#  headers, label_ids, delivery_status}

build_sent_index(touches, leads=()) -> {"threads": {thread_id: lead_id},
                                       "emails": {email: lead_id}}
match_reply_to_lead(normalized, leads, sent_index) -> lead_id | None
match_reply(normalized, leads, sent_index) -> {lead_id, method, bounced_recipient}
bounced_recipients(normalized) -> [email, ...]
looks_like_bounce(normalized) -> bool

triage_inbox_batch(messages, leads, sent_index, already_processed_ids,
                   owner_address=None) -> dict
# {"items": [{message_id, thread_id, lead_id, lead_email, from_addr,
#             match_method, bounced_recipient, apply_to_email, triage}],
#  "unmatched", "unmatched_message_ids", "skipped_processed", "skipped_own",
#  "sends_anything": False}

gmail_search_query(since_date) -> "in:inbox -from:me after:YYYY/MM/DD"

draft_payload_for_touch(draft, from_addr, *, suppressions=None,
                        known_bounces=()) -> {"message": {"raw": "<base64url>"}}

html_to_text(html) -> str
```

### Normalizing

- Accepts the Gmail `users.messages.get` **full** shape (`payload.headers` as
  `[{name, value}]`, nested `payload.parts` with base64url `body.data`) or a
  simple `{id, threadId, sender, subject, plaintextBody, date, labelIds}`.
- `text/plain` wins over `text/html`; HTML is turned into text with a small
  `html.parser` extractor (scripts/styles dropped, `<blockquote>` lines
  prefixed `> ` so `reply_triage.strip_quoted` removes quoted mail).
- Parts inside an attached `message/rfc822` (our original mail inside a
  bounce) and attachments are ignored. `message/delivery-status` text is kept
  separately in `delivery_status`.
- `from_addr` is the lowercased bare address (`email.utils.parseaddr`);
  header keys are lowercased; `received_at` is ISO UTC from `internalDate`,
  else the `Date` header / ISO string.
- Decoded parts are capped at 1 MB and `body_text` at 100,000 characters.

### Matching

Order: Gmail **thread id** → **sender address** → for bounces only, the
**failed recipient** (from `X-Failed-Recipients`, DSN `Final-Recipient` /
`Original-Recipient`, Gmail "wasn't delivered to X", Office 365 "Your message
to X couldn't be delivered" / "Delivery has failed to these recipients",
older Gmail "Delivery to the following recipient failed").

`sent_index` must come from touches **actually sent** (`build_sent_index`
reads only `status == "sent"`). Mail from a lead we never emailed stays
unmatched; `leads` is never used to widen matching. Bounce phrases in a normal
human message are ignored (the message must look like a bounce first).

### Batch triage

Skips already-processed ids (and repeats in the batch), our own mail (labels
`SENT`/`DRAFT`, or `From` equal to `owner_address`) and unmatched messages
(counted only, never classified or acted on). Each matched message is labelled
by `reply_triage.classify_reply`. **Nothing is recorded**: the caller passes
`apply_to_email` (bounced recipient for bounces, otherwise the lead's own
address) to `reply_triage.apply_triage` if it wants suppressions written.

### Draft payload

Calls `outreach_sequencer.assert_sendable` first, so only an approved draft,
unchanged since approval, with its compliance footer (business name, postal
address, business-offer label, opt-out line) qualifies. Optional
`suppressions` / `known_bounces` are checked at that point too. Builds an RFC
2822 `EmailMessage` with To, From, Subject, plain-text body and
`List-Unsubscribe: <mailto:{from_addr}?subject=unsubscribe>`, base64url-
encoded. Rejects a malformed `from_addr` and any line break in From, To or
Subject.

## Gaps (honest)

- No Gmail connection, OAuth, polling job or persistence of processed ids.
- No tracking of which drafts the owner actually sent: touches only become
  `sent` (and gain a `thread_id`) once a future job reads the SENT label.
  Until then `build_sent_index` has nothing to match on.
- Follow-up touches are created as new drafts, not in the original Gmail
  thread (no `threadId` / `In-Reply-To` / `References`).
- `List-Unsubscribe` is mailto only; there is no one-click HTTPS endpoint or
  `List-Unsubscribe-Post`. An emailed "unsubscribe" still has to be read and
  triaged (`classify_reply` treats it as an opt-out).
- Gmail evaluates `after:` dates at midnight Pacific time; overlap windows by a
  day and rely on processed ids.
- Bounce parsing covers Gmail, Office 365 and RFC 3464 reports; other formats
  fall back to thread matching or stay unmatched.
- Triage rules are English-only heuristics (see `docs/REPLY-TRIAGE.md`).
