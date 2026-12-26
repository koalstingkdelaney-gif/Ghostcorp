"""Gmail translation layer for outreach replies and approved-touch drafts.

Pure and network-free. This module turns Gmail API JSON into the plain
values ``app.reply_triage`` understands, matches replies to leads, and turns
an APPROVED outreach draft into the request body for Gmail's
``users.drafts.create``. It never talks to Gmail itself.

What this module does:
- ``normalize_gmail_message`` flattens a ``users.messages.get`` (format
  ``full``) response, or a simpler ``{id, threadId, sender, subject,
  plaintextBody, date, labelIds}`` dict, into one shape.
- ``match_reply_to_lead`` finds which lead a reply belongs to: by Gmail
  thread first, then by sender address, then (bounces only) by the failed
  recipient named in the bounce.
- ``triage_inbox_batch`` classifies a batch with ``reply_triage.classify_reply``,
  skipping already-processed ids, our own sent mail and unmatched mail.
- ``gmail_search_query`` builds the inbox search string for replies.
- ``draft_payload_for_touch`` builds a ``{"message": {"raw": ...}}`` body for
  ``users.drafts.create``, only for a draft that passes
  ``outreach_sequencer.assert_sendable``.

What this module does NOT do:
- It does not import a Google client, open a socket, read a mailbox, or hold
  credentials. A separate, reviewed job must fetch messages (read-only scope)
  and must call ``users.drafts.create`` with the payload.
- It never builds a ``users.messages.send`` or ``users.drafts.send`` request.
  The payload is for creating a DRAFT; the owner reviews and sends it
  themselves from Gmail.
- It does not act on triage results. ``reply_triage.apply_triage`` (or the
  caller) records suppressions; unmatched messages are only counted.
- Bounce parsing is heuristic (Gmail, Office 365 and RFC 3464 delivery
  reports). Unknown bounce formats fall back to thread matching.
"""
from __future__ import annotations

import base64
import binascii
import re
from datetime import date, datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from typing import Iterable

from app import outreach_sequencer
from app.reply_triage import classify_reply

# The only Gmail API method a payload from this module is meant for.
DRAFT_ENDPOINT = "users.drafts.create"

MAX_PART_BYTES = 1_000_000      # decoded bytes kept per MIME part
MAX_BODY_CHARS = 100_000        # characters kept in body_text

OWN_MAIL_LABELS = frozenset({"SENT", "DRAFT"})

_EMAIL_IN_TEXT = re.compile(r"[A-Za-z0-9._%+'\-]+@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,63}")
_BOUNCE_SENDER = re.compile(r"(mailer-daemon|postmaster|mail delivery (sub)?system)",
                            re.IGNORECASE)

# Patterns that name the address a bounce failed for. Group 1 is the address
# (or a short text span that contains it).
_FAILED_RECIPIENT_PATTERNS = [
    re.compile(p, re.IGNORECASE | re.MULTILINE) for p in (
        r"^\s*Final-Recipient:\s*rfc822\s*;\s*<?([^\s>]+)>?",
        r"^\s*Original-Recipient:\s*rfc822\s*;\s*<?([^\s>]+)>?",
        r"wasn['\u2019]?t delivered to\s+<?([^\s>]+?)>?\s+because",
        r"wasn['\u2019]?t delivered to\s+<?([^\s>]+)>?",
        r"Your message to\s+<?([^\s>]+?)>?\s+couldn['\u2019]?t be delivered",
        r"Delivery to the following recipients? failed(?: permanently)?:\s*\n\s*<?([^\s>]+)>?",
        r"Delivery has failed to these recipients or groups:\s*\n(?:\s*\n)*\s*([^\n]+)",
        r"could not be delivered to one or more of its\s+recipients[^\n]*\n(?:[^\n]*\n){0,3}?"
        r"\s*<?([^\s>]+@[^\s>]+)>?",
    )
]


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def _bare_address(value: str | None) -> str:
    """Lowercased bare address from 'Name <a@b>' / 'a@b' / 'mailto:a@b'."""
    raw = (value or "").strip()
    if raw.lower().startswith("mailto:"):
        raw = raw[7:]
    _, addr = parseaddr(raw)
    addr = addr.strip().strip("<>").strip().lower()
    return addr if "@" in addr else ""


def _b64url_decode(data: str | None) -> bytes:
    if not data:
        return b""
    text = str(data).strip()
    text += "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text.encode("ascii"))
    except (binascii.Error, ValueError, UnicodeEncodeError):
        return b""


def _charset_of(content_type: str) -> str:
    match = re.search(r"charset\s*=\s*\"?([A-Za-z0-9_\-:.]+)\"?", content_type or "",
                      re.IGNORECASE)
    return match.group(1) if match else "utf-8"


def _decode_text(data: bytes, content_type: str) -> str:
    data = data[:MAX_PART_BYTES]
    charset = _charset_of(content_type)
    try:
        return data.decode(charset, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _clean_newlines(text: str) -> str:
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def _headers_dict(header_list) -> dict:
    """Gmail [{name, value}] list -> {lowercase name: value}. First wins,
    except that repeated headers are joined (e.g. several Received lines)."""
    out: dict[str, str] = {}
    for item in header_list or ():
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip().lower()
        if not name:
            continue
        value = str(item.get("value") or "")
        out[name] = f"{out[name]}\n{value}" if name in out else value
    return out


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _received_at(internal_date, date_value) -> str:
    """Gmail internalDate (epoch ms) first, then a Date header / ISO string."""
    for candidate in (internal_date, date_value):
        if candidate in (None, ""):
            continue
        text = str(candidate).strip()
        if text.isdigit():
            try:
                return _iso_utc(datetime.fromtimestamp(int(text) / 1000, tz=timezone.utc))
            except (OverflowError, OSError, ValueError):
                continue
        try:
            return _iso_utc(datetime.fromisoformat(text.replace("Z", "+00:00")))
        except ValueError:
            pass
        try:
            return _iso_utc(parsedate_to_datetime(text))
        except (TypeError, ValueError, IndexError):
            continue
    return ""


# --------------------------------------------------------------------------
# HTML to text (stdlib only)
# --------------------------------------------------------------------------

class _TextExtractor(HTMLParser):
    """Visible text with line breaks at block tags. Text inside <blockquote>
    is prefixed with '> ' so reply_triage.strip_quoted removes quoted mail."""

    _BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
              "table", "ul", "ol", "hr", "pre", "section", "article", "header", "footer"}
    _SKIP = {"script", "style", "head", "title", "noscript", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._buf: list[str] = []
        self._buf_depth = 0
        self._quote = 0
        self._skip = 0

    def _flush(self) -> None:
        text = re.sub(r"[ \t\u00a0]+", " ", "".join(self._buf)).strip()
        depth = self._buf_depth
        self._buf = []
        self._buf_depth = self._quote
        if text:
            self.lines.append("> " * depth + text)
        elif self.lines and self.lines[-1] != "":
            self.lines.append("")

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self._SKIP:
            self._skip += 1
        elif tag == "blockquote":
            self._flush()
            self._quote += 1
            self._buf_depth = self._quote
        elif tag in self._BLOCK:
            self._flush()

    def handle_startendtag(self, tag, attrs):
        if tag.lower() in self._BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self._SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag == "blockquote":
            self._flush()
            self._quote = max(0, self._quote - 1)
            self._buf_depth = self._quote
        elif tag in self._BLOCK:
            self._flush()

    def handle_data(self, data):
        if self._skip:
            return
        if not self._buf:
            self._buf_depth = self._quote
        self._buf.append(data.replace("\r", " ").replace("\n", " "))

    def text(self) -> str:
        self._flush()
        return "\n".join(self.lines).strip()


def html_to_text(html: str) -> str:
    """Tiny, safe HTML-to-text: no network, no entity expansion beyond the
    standard library's character references, scripts and styles dropped."""
    parser = _TextExtractor()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:  # malformed markup must never crash triage
        pass
    return parser.text()


# --------------------------------------------------------------------------
# 1. Normalize
# --------------------------------------------------------------------------

def _walk_parts(part: dict, collected: dict, inside_attached: bool = False) -> None:
    """Collect text/plain, text/html and message/delivery-status text. Bodies
    of an attached message/rfc822 (e.g. our original mail returned in a
    bounce) and text/rfc822-headers parts are not treated as the reply's own
    text."""
    if not isinstance(part, dict):
        return
    mime = str(part.get("mimeType") or "").lower()
    headers = _headers_dict(part.get("headers"))
    content_type = headers.get("content-type", mime)
    body = part.get("body") or {}
    is_attachment = bool(part.get("filename")) or \
        "attachment" in headers.get("content-disposition", "").lower()
    data = _b64url_decode(body.get("data")) if isinstance(body, dict) else b""

    if mime == "message/delivery-status" and data:
        collected["delivery_status"].append(_decode_text(data, content_type))
    elif data and not is_attachment and not inside_attached:
        if mime == "text/plain":
            collected["plain"].append(_decode_text(data, content_type))
        elif mime == "text/html":
            collected["html"].append(_decode_text(data, content_type))

    child_attached = inside_attached or mime == "message/rfc822"
    for child in part.get("parts") or ():
        _walk_parts(child, collected, child_attached)


def _is_normalized(msg: dict) -> bool:
    return isinstance(msg, dict) and "message_id" in msg and "body_text" in msg


def normalize_gmail_message(msg: dict) -> dict:
    """Return {message_id, thread_id, from_addr, subject, body_text,
    received_at, headers, label_ids, delivery_status}.

    Accepts the Gmail API ``users.messages.get`` "full" shape (``payload``
    with ``headers`` and nested base64url ``parts``) or a simple shape
    ``{id, threadId, sender, subject, plaintextBody, date, labelIds}``.
    text/plain is preferred; text/html is converted to text only when no
    plain part exists. ``delivery_status`` holds any message/delivery-status
    text from a bounce (empty otherwise).
    """
    if not isinstance(msg, dict):
        raise TypeError("message must be a dict")
    if _is_normalized(msg):
        return dict(msg)

    label_ids = [str(x) for x in (msg.get("labelIds") or msg.get("label_ids") or [])]
    message_id = str(msg.get("id") or msg.get("message_id") or "")
    thread_id = str(msg.get("threadId") or msg.get("thread_id") or "")

    payload = msg.get("payload")
    if isinstance(payload, dict):
        headers = _headers_dict(payload.get("headers"))
        collected = {"plain": [], "html": [], "delivery_status": []}
        _walk_parts(payload, collected)
        if collected["plain"]:
            body_text = "\n".join(_clean_newlines(t).strip("\n") for t in collected["plain"])
        elif collected["html"]:
            body_text = "\n".join(html_to_text(h) for h in collected["html"])
        else:
            body_text = ""
        delivery_status = "\n".join(collected["delivery_status"])
        from_raw = headers.get("from", "")
        subject = headers.get("subject", "")
        received = _received_at(msg.get("internalDate"), headers.get("date"))
    else:
        raw_headers = msg.get("headers") or {}
        if isinstance(raw_headers, list):
            headers = _headers_dict(raw_headers)
        else:
            headers = {str(k).lower(): str(v) for k, v in dict(raw_headers).items()}
        from_raw = msg.get("sender") or msg.get("from") or headers.get("from", "")
        subject = msg.get("subject") or headers.get("subject", "")
        body_text = str(msg.get("plaintextBody") or msg.get("body") or "")
        if not body_text and msg.get("htmlBody"):
            body_text = html_to_text(str(msg["htmlBody"]))
        delivery_status = ""
        received = _received_at(msg.get("internalDate"), msg.get("date") or headers.get("date"))

    return {
        "message_id": message_id,
        "thread_id": thread_id,
        "from_addr": _bare_address(from_raw),
        "subject": str(subject or ""),
        "body_text": _clean_newlines(body_text)[:MAX_BODY_CHARS],
        "received_at": received,
        "headers": headers,
        "label_ids": label_ids,
        "delivery_status": _clean_newlines(delivery_status)[:MAX_BODY_CHARS],
    }


# --------------------------------------------------------------------------
# 2. Match to a lead
# --------------------------------------------------------------------------

def build_sent_index(touches: Iterable[dict], leads: Iterable[dict] = ()) -> dict:
    """Build {"threads": {thread_id: lead_id}, "emails": {email: lead_id}}
    from touches that were actually sent (status "sent"). A touch's Gmail
    thread id is read from ``thread_id`` or ``gmail_thread_id``; its address
    from ``email`` or, failing that, the lead's email."""
    lead_email = {str(ld.get("id", ld.get("lead_id", ""))): (ld.get("email") or "").strip().lower()
                  for ld in leads or ()}
    threads: dict[str, object] = {}
    emails: dict[str, object] = {}
    for t in touches or ():
        if t.get("status") != outreach_sequencer.STATUS_SENT:
            continue
        lead_id = t.get("lead_id")
        if lead_id is None:
            continue
        thread = str(t.get("thread_id") or t.get("gmail_thread_id") or "").strip()
        if thread:
            threads[thread] = lead_id
        email = (t.get("email") or lead_email.get(str(lead_id), "")).strip().lower()
        if email:
            emails[email] = lead_id
    return {"threads": threads, "emails": emails}


def _split_index(sent_index) -> tuple[dict, dict]:
    """Accept {"threads": {...}, "emails": {...}} or one flat dict whose
    keys containing '@' are addresses and the rest Gmail thread ids."""
    if not sent_index:
        return {}, {}
    if isinstance(sent_index, dict) and ("threads" in sent_index or "emails" in sent_index):
        threads = {str(k): v for k, v in (sent_index.get("threads") or {}).items()}
        emails = {str(k).strip().lower(): v for k, v in (sent_index.get("emails") or {}).items()}
        return threads, emails
    threads, emails = {}, {}
    for key, value in dict(sent_index).items():
        key = str(key).strip()
        if "@" in key:
            emails[key.lower()] = value
        elif key:
            threads[key] = value
    return threads, emails


def looks_like_bounce(normalized: dict) -> bool:
    """True when the sender, headers or reply_triage rules say bounce."""
    headers = normalized.get("headers") or {}
    if _BOUNCE_SENDER.search(normalized.get("from_addr") or ""):
        return True
    if headers.get("x-failed-recipients"):
        return True
    if "delivery-status" in (headers.get("content-type") or "").lower():
        return True
    if normalized.get("delivery_status"):
        return True
    result = classify_reply(normalized.get("subject", ""), normalized.get("body_text", ""),
                            normalized.get("from_addr", ""), headers)
    return result["label"] == "bounce"


def bounced_recipients(normalized: dict) -> list[str]:
    """Addresses a bounce says delivery failed for, in the order found:
    X-Failed-Recipients header, then delivery-status, then body phrases
    (Gmail 'wasn't delivered to X', Office 365 'Your message to X couldn't
    be delivered' / 'Delivery has failed to these recipients', DSN
    Final-Recipient). Returns [] if the message is not a bounce."""
    if not looks_like_bounce(normalized):
        return []
    found: list[str] = []

    def add_from(text: str) -> None:
        for addr in _EMAIL_IN_TEXT.findall(text or ""):
            addr = _bare_address(addr)
            if addr and addr not in found:
                found.append(addr)

    headers = normalized.get("headers") or {}
    add_from(headers.get("x-failed-recipients", ""))
    sources = [normalized.get("delivery_status") or "", normalized.get("body_text") or ""]
    for text in sources:
        for pattern in _FAILED_RECIPIENT_PATTERNS:
            for match in pattern.finditer(text):
                add_from(match.group(1))
    sender = normalized.get("from_addr") or ""
    return [a for a in found if a != sender]


def match_reply(normalized: dict, leads, sent_index) -> dict:
    """Like match_reply_to_lead, but explains the match:
    {"lead_id", "method": "thread"|"sender"|"bounce_recipient"|None,
     "bounced_recipient": str|None}."""
    threads, emails = _split_index(sent_index)
    recipients = bounced_recipients(normalized)
    bounced = next((a for a in recipients if a in emails), recipients[0] if recipients else None)

    thread_id = str(normalized.get("thread_id") or "")
    if thread_id and thread_id in threads:
        return {"lead_id": threads[thread_id], "method": "thread", "bounced_recipient": bounced}
    sender = normalized.get("from_addr") or ""
    if sender and sender in emails:
        return {"lead_id": emails[sender], "method": "sender", "bounced_recipient": bounced}
    if bounced and bounced in emails:
        return {"lead_id": emails[bounced], "method": "bounce_recipient",
                "bounced_recipient": bounced}
    return {"lead_id": None, "method": None, "bounced_recipient": bounced}


def match_reply_to_lead(normalized: dict, leads, sent_index):
    """Return the lead_id this message replies to, or None.

    Order: Gmail thread id (reliable: Gmail assigns it), then the sender's
    address, then — only for messages that look like bounces — the failed
    recipient named in the bounce. ``sent_index`` must come from touches we
    actually sent (see ``build_sent_index``); ``leads`` is accepted for API
    symmetry and is not used to widen matching, so mail from a lead we never
    emailed stays unmatched.
    """
    return match_reply(normalized, leads, sent_index)["lead_id"]


# --------------------------------------------------------------------------
# 3. Batch triage
# --------------------------------------------------------------------------

def _lead_emails(leads) -> dict:
    if isinstance(leads, dict):
        items = leads.values()
    else:
        items = leads or ()
    return {str(ld.get("id", ld.get("lead_id", ""))): (ld.get("email") or "").strip().lower()
            for ld in items if isinstance(ld, dict)}


def triage_inbox_batch(messages, leads, sent_index, already_processed_ids,
                       owner_address: str | None = None) -> dict:
    """Classify a batch of Gmail messages. Pure: performs no action.

    Skips, in order: message ids in ``already_processed_ids`` (and repeats
    within the batch), our own mail (label SENT or DRAFT, or sent from
    ``owner_address``), and messages that match no lead. Unmatched messages
    are counted, never classified or acted on.

    Returns::

        {"items": [{message_id, thread_id, lead_id, lead_email, from_addr,
                    match_method, bounced_recipient, apply_to_email, triage}],
         "unmatched": int, "unmatched_message_ids": [...],
         "skipped_processed": int, "skipped_own": int,
         "sends_anything": False}

    ``apply_to_email`` is the address to pass to ``reply_triage.apply_triage``:
    the bounced recipient for a bounce, otherwise the lead's own address
    (a reply from a colleague on the thread stops the lead's sequence).
    """
    processed = {str(x) for x in (already_processed_ids or ())}
    owner = _bare_address(owner_address) if owner_address else ""
    emails_by_lead = _lead_emails(leads)
    out = {"items": [], "unmatched": 0, "unmatched_message_ids": [],
           "skipped_processed": 0, "skipped_own": 0, "sends_anything": False}
    seen: set[str] = set()

    for raw in messages or ():
        msg = normalize_gmail_message(raw)
        mid = msg["message_id"]
        if mid and (mid in processed or mid in seen):
            out["skipped_processed"] += 1
            continue
        if mid:
            seen.add(mid)
        labels = {label.upper() for label in msg["label_ids"]}
        if labels & OWN_MAIL_LABELS or (owner and msg["from_addr"] == owner):
            out["skipped_own"] += 1
            continue
        match = match_reply(msg, leads, sent_index)
        if match["lead_id"] is None:
            out["unmatched"] += 1
            out["unmatched_message_ids"].append(mid)
            continue
        body = msg["body_text"]
        if msg["delivery_status"]:
            body = f"{body}\n{msg['delivery_status']}" if body else msg["delivery_status"]
        triage = classify_reply(msg["subject"], body, msg["from_addr"], msg["headers"])
        lead_email = emails_by_lead.get(str(match["lead_id"]), "")
        if triage["label"] == "bounce" and match["bounced_recipient"]:
            apply_to = match["bounced_recipient"]
        else:
            apply_to = lead_email or msg["from_addr"]
        out["items"].append({
            "message_id": mid,
            "thread_id": msg["thread_id"],
            "lead_id": match["lead_id"],
            "lead_email": lead_email,
            "from_addr": msg["from_addr"],
            "match_method": match["method"],
            "bounced_recipient": match["bounced_recipient"],
            "apply_to_email": apply_to,
            "triage": triage,
        })
    return out


# --------------------------------------------------------------------------
# 4. Search query
# --------------------------------------------------------------------------

def gmail_search_query(since_date) -> str:
    """Gmail search string for replies (and bounces) since ``since_date``.

    Built only from a validated date, never from free text, e.g.
    ``in:inbox -from:me after:2026/12/01``. Gmail reads ``after:`` dates at
    midnight Pacific time, so callers should overlap windows by a day and
    rely on ``already_processed_ids`` to drop repeats.
    """
    if isinstance(since_date, datetime):
        day = since_date.date()
    elif isinstance(since_date, date):
        day = since_date
    elif isinstance(since_date, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", since_date.strip()):
        day = date.fromisoformat(since_date.strip())
    else:
        raise ValueError(f"since_date must be a date or YYYY-MM-DD string, got {since_date!r}")
    return f"in:inbox -from:me after:{day.year:04d}/{day.month:02d}/{day.day:02d}"


# --------------------------------------------------------------------------
# 5. Draft payload (drafts.create only)
# --------------------------------------------------------------------------

def _no_newlines(value: str, field: str) -> str:
    if "\r" in value or "\n" in value:
        raise ValueError(f"{field} must not contain line breaks")
    return value


def draft_payload_for_touch(draft: dict, from_addr: str, *, suppressions=None,
                            known_bounces: Iterable[str] = (),
                            postal_address: str | None = None) -> dict:
    """Return ``{"message": {"raw": <base64url RFC 2822>}}`` for Gmail's
    ``users.drafts.create`` — a DRAFT the owner reviews and sends themselves.

    First calls ``outreach_sequencer.assert_sendable`` (raising
    ``NotSendable``), so only an approved, unedited draft with its compliance
    footer qualifies. The message has To, From, Subject, a plain-text body
    and ``List-Unsubscribe: <mailto:{from_addr}?subject=unsubscribe>``.
    This function never builds a send request, and the caller must only ever
    pass the result to drafts.create.
    """
    outreach_sequencer.assert_sendable(draft, suppressions=suppressions,
                                       known_bounces=known_bounces,
                                       postal_address=postal_address)
    sender = (from_addr or "").strip()
    _no_newlines(sender, "from_addr")
    quality = outreach_sequencer.email_quality(sender)
    if "malformed" in quality["flags"]:
        raise ValueError("from_addr must be a plain email address")
    sender = quality["email"]
    to_addr = _no_newlines((draft.get("email") or "").strip().lower(), "recipient")
    subject = _no_newlines(str(draft.get("subject") or ""), "subject")

    message = EmailMessage()
    message["To"] = to_addr
    message["From"] = sender
    message["Subject"] = subject
    message["List-Unsubscribe"] = f"<mailto:{sender}?subject=unsubscribe>"
    message.set_content(str(draft["body"]), subtype="plain", charset="utf-8")
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    return {"message": {"raw": raw}}
