#!/usr/bin/env python3
"""Offline, deterministic DRY RUN of the whole agency revenue loop.

Simulates N business days of the outreach -> reply -> deal -> invoice loop
against a THROWAWAY SQLite database, using the real modules end to end:

    outreach_sequencer.plan_due_touches  (daily cap, 3-touch rules, footer)
    approval_queue.ApprovalQueue          (auto-approved as "dryrun-owner")
    outreach_sequencer.assert_sendable    (send guard, checked on every touch)
    gmail_bridge.draft_payload_for_touch  (payload built, never submitted)
    revenue_store.SqliteRevenueStore      (save_draft/approve/mark_sent, replies,
                                           deals, invoices, daily metrics)
    gmail_bridge.triage_inbox_batch       (over simulated Gmail-shaped replies)
    reply_triage.apply_triage             (suppressions + audit log)
    deal_pipeline                         (stage machine, booking reply draft,
                                           proposals, invoice drafts, MRR)
    revenue_metrics                       (daily_rollup, health_flags, funnel)

THIS IS A SIMULATION. It never sends an email, never contacts anyone, never
opens a network connection (a socket guard is installed for the whole run and
its counter is reported), and never touches Supabase or any live database:
it refuses to start if a Supabase/Postgres connection variable is set.

Every business in it is fictional and lives on a reserved documentation
domain (example.com, example.org or .test). "Approval" is done by the fixed
pseudo-owner ``dryrun-owner`` so the loop can run unattended; a real touch is
only ever approved by the real owner, by name, in the approval queue.

Usage:
    python scripts/revenue_pipeline_dryrun.py [--days 15] [--seed 7]
        [--leads 200] [--reply-rate-scale 1.0] [--daily-cap 25] [--json]
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import random
import socket
import sys
import tempfile
from base64 import urlsafe_b64encode
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import deal_pipeline, gmail_bridge, outreach_sequencer as seq, revenue_metrics  # noqa: E402
from app.approval_queue import ApprovalQueue  # noqa: E402
from app.proposals import PACKAGES  # noqa: E402
from app.reply_triage import apply_triage, strip_quoted  # noqa: E402
from app.revenue_pipeline import HEALTH_WINDOW_DAYS  # noqa: E402
from app.revenue_store import SqliteRevenueStore  # noqa: E402
from app.store import Store  # noqa: E402

# --------------------------------------------------------------------------
# Fixed, clearly fictional sample identities
# --------------------------------------------------------------------------

DRYRUN_APPROVER = "dryrun-owner"  # pseudo-owner: DRY RUN ONLY, never a real approval
DRYRUN_LABEL = "DRY RUN - simulated, nothing was sent"

# The build brief asked for 'PO Box 0000, Example City, IN 00000'. The
# sequencer's placeholder guard (correctly) refuses any footer address
# containing "example", so the simulation uses an equally fictional address
# that is still visibly marked as a sample.
BRIEF_SAMPLE_ADDRESS = "PO Box 0000, Example City, IN 00000"
SAMPLE_POSTAL_ADDRESS = "PO Box 0000, Sample City, IN 00000 (SAMPLE ADDRESS - DRY RUN ONLY)"
SAMPLE_SENDER = {
    "business_name": "GhostCorp Agency (DRY-RUN SAMPLE SENDER)",
    "postal_address": SAMPLE_POSTAL_ADDRESS,
    "from_name": "Sample Sender (dry run)",
}
SAMPLE_FROM_ADDR = "sender@dryrun.example.com"
SAMPLE_BOUNCE_SENDER = "mailer-daemon@mail.example.org"
SAMPLE_BOOKING_URL = "https://cal.com/example-dryrun-not-real"  # validated string, never opened
SAMPLE_CITY = "Example City"

DOMAIN_SUFFIXES = ("example.com", "example.org", "test")
_ADJECTIVES = ("Maple", "Cedar", "Harbor", "Juniper", "Willow", "Granite", "Copper",
               "Meadow", "Summit", "Birch", "Prairie", "Lantern")
_TRADES = ("Bakery", "Plumbing", "Dental", "Auto Repair", "Florist", "Roofing",
           "Salon", "Landscaping", "Realty", "Pet Grooming", "Cafe", "HVAC")
_FINDINGS = ("No mobile viewport tag", "No contact form on the home page",
             "Page title is missing", "No click-to-call phone link",
             "Home page loads slowly on mobile")

GUARDED_ENV_PREFIXES = ("SUPABASE_",)
GUARDED_ENV_NAMES = ("DATABASE_URL", "POSTGRES_URL", "POSTGRES_PRISMA_URL",
                     "POSTGRES_URL_NON_POOLING", "PGHOST", "PGPASSWORD", "PGDATABASE")

# Simulated per-send reply rates (before --reply-rate-scale).
DEFAULT_RATES = {
    "bounce": 0.02,       # applied to first touches (a bad address bounces once)
    "opt_out": 0.005,
    "auto_reply": 0.03,
    "interested": 0.01,
    "not_now": 0.01,
}
OUTCOME_ORDER = ("bounce", "opt_out", "auto_reply", "interested", "not_now")
MAX_DAILY_CAP = 25


class DryRunRefused(RuntimeError):
    """The environment points at something live; the dry run will not start."""


class NetworkBlocked(RuntimeError):
    """Raised by the socket guard if anything tries to open a connection."""


# --------------------------------------------------------------------------
# Config and guards
# --------------------------------------------------------------------------

@dataclass
class DryRunConfig:
    days: int = 15                      # business days (3 weeks)
    seed: int = 7
    leads: int = 200
    reply_rate_scale: float = 1.0
    daily_cap: int = 25
    start: date = date(2027, 1, 4)      # a Monday
    demo_rate: float = 0.6              # interested -> demo booked
    proposal_rate: float = 0.75         # demo -> proposal sent
    win_rate: float = 0.4               # proposal -> won
    honor_pause: bool = False           # skip sending after a pause_sending flag
    rates: dict = field(default_factory=lambda: dict(DEFAULT_RATES))

    def validate(self) -> None:
        if not 1 <= self.days <= 260:
            raise ValueError("days must be between 1 and 260 business days")
        if not 1 <= self.leads <= 5000:
            raise ValueError("leads must be between 1 and 5000")
        if not 1 <= self.daily_cap <= MAX_DAILY_CAP:
            raise ValueError(f"daily_cap must be between 1 and {MAX_DAILY_CAP}")
        if self.reply_rate_scale < 0:
            raise ValueError("reply_rate_scale must be >= 0")
        for name in ("demo_rate", "proposal_rate", "win_rate"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if sum(self.scaled_rates().values()) > 1:
            raise ValueError("scaled reply rates add up to more than 100%")

    def scaled_rates(self) -> dict:
        return {k: self.rates[k] * self.reply_rate_scale for k in OUTCOME_ORDER}


def check_environment(environ=None) -> None:
    """Refuse to run if any live-database variable is set (non-sqlite)."""
    env = os.environ if environ is None else environ
    offending = []
    for name, value in env.items():
        if not str(value).strip():
            continue
        if name.startswith(GUARDED_ENV_PREFIXES):
            offending.append(name)
        elif name in GUARDED_ENV_NAMES and not str(value).strip().lower().startswith("sqlite"):
            offending.append(name)
    if offending:
        raise DryRunRefused(
            "refusing to run the revenue dry run while live database settings are present: "
            + ", ".join(sorted(offending))
            + ". Unset them (the dry run only ever uses a temporary SQLite file).")


@contextlib.contextmanager
def network_guard():
    """Block every outbound connection for the duration of the run."""
    attempts = {"count": 0}
    originals = (socket.socket.connect, socket.socket.connect_ex,
                 socket.create_connection, socket.getaddrinfo)

    def blocked(*_args, **_kwargs):
        attempts["count"] += 1
        raise NetworkBlocked("network access is disabled during the revenue dry run")

    socket.socket.connect = blocked
    socket.socket.connect_ex = blocked
    socket.create_connection = blocked
    socket.getaddrinfo = blocked
    try:
        yield attempts
    finally:
        (socket.socket.connect, socket.socket.connect_ex,
         socket.create_connection, socket.getaddrinfo) = originals


# --------------------------------------------------------------------------
# Fictional data
# --------------------------------------------------------------------------

def sample_leads(count: int, rng: random.Random) -> list[dict]:
    """Fictional businesses on reserved documentation domains only."""
    leads = []
    for n in range(1, count + 1):
        adj = _ADJECTIVES[(n * 7) % len(_ADJECTIVES)]
        trade = _TRADES[(n * 5) % len(_TRADES)]
        slug = f"{adj}-{trade}".lower().replace(" ", "-")
        suffix = DOMAIN_SUFFIXES[n % len(DOMAIN_SUFFIXES)]
        local = "info" if n % 9 == 0 else "owner"
        findings = rng.sample(_FINDINGS, k=2) if rng.random() < 0.4 else []
        leads.append({
            "name": f"{adj} {trade} (sample #{n:03d})",
            "email": f"{local}@{slug}-{n:03d}.{suffix}",
            "city": SAMPLE_CITY,
            "vertical": trade.lower(),
            "score": rng.randint(40, 95),
            "source": "dryrun-fictional",
            "prospect_key": f"dryrun-{n:04d}",
            "contact_permission": "not_recorded",
            "audit": {"findings": findings} if findings else None,
        })
    return leads


def _b64(text: str) -> str:
    return urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def _gmail_message(msg_id: str, thread_id: str, from_addr: str, subject: str, body: str,
                   received: datetime, extra_headers: dict | None = None) -> dict:
    """A users.messages.get(format=full)-shaped message (simulated)."""
    headers = [{"name": "From", "value": from_addr},
               {"name": "To", "value": SAMPLE_FROM_ADDR},
               {"name": "Subject", "value": subject}]
    for name, value in (extra_headers or {}).items():
        headers.append({"name": name, "value": value})
    return {
        "id": msg_id,
        "threadId": thread_id,
        "labelIds": ["INBOX", "UNREAD"],
        "internalDate": str(int(received.timestamp() * 1000)),
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": headers,
            "parts": [{"mimeType": "text/plain",
                       "headers": [{"name": "Content-Type",
                                    "value": "text/plain; charset=utf-8"}],
                       "body": {"data": _b64(body)}}],
        },
    }


def _quoted(original_body: str) -> str:
    quoted = "\n".join("> " + line for line in original_body.splitlines())
    return f"\n\nOn Mon, sample date, Sample Sender wrote:\n{quoted}\n"


def simulated_reply(outcome: str, msg_id: str, sent: dict, received: datetime) -> dict:
    """Gmail-shaped reply for one outcome to one sent touch."""
    to = sent["email"]
    subject = sent["subject"]
    thread = sent["thread_id"]
    if outcome == "bounce":
        body = (f"Address not found\n\nYour message wasn't delivered to {to} because the "
                "address couldn't be found, or is unable to receive mail.\n\n"
                "550 5.1.1 The email account that you tried to reach does not exist.")
        return _gmail_message(msg_id, thread, SAMPLE_BOUNCE_SENDER,
                              "Delivery Status Notification (Failure)", body, received,
                              {"X-Failed-Recipients": to})
    if outcome == "auto_reply":
        body = ("Thank you for your email. I am currently out of the office with limited "
                "access to email and will respond when I return.")
        return _gmail_message(msg_id, thread, to, f"Automatic reply: {subject}", body, received,
                              {"Auto-Submitted": "auto-replied"})
    own = {
        "opt_out": "Please stop emailing me.",
        "interested": "Yes please, send the scan over. How much does the front desk cost?",
        "not_now": "Not right now - maybe after the holidays.",
    }[outcome]
    return _gmail_message(msg_id, thread, to, f"Re: {subject}", own + _quoted(sent["body"]),
                          received)


def noise_message(msg_id: str, received: datetime) -> dict:
    """Unrelated inbox mail from a sender we never emailed (must stay unmatched)."""
    return _gmail_message(msg_id, f"dryrun-noise-thread-{msg_id}", "newsletter@news.example.org",
                          "Sample newsletter", "This month's sample newsletter.", received)


# --------------------------------------------------------------------------
# Simulation
# --------------------------------------------------------------------------

class SimClock:
    def __init__(self) -> None:
        self.now = datetime(2000, 1, 1, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def set(self, day: date, hour: int, minute: int = 0) -> datetime:
        self.now = datetime.combine(day, time(hour, minute), tzinfo=timezone.utc)
        return self.now


def business_days(start: date, count: int) -> list[date]:
    """Weekdays from ``start`` that are not US federal holidays (as observed),
    the same calendar the live planning routes use."""
    hol = seq.planning_holidays(start) | seq.planning_holidays(start + timedelta(days=366))
    days, current = [], start
    while not seq.is_business_day(current, hol):
        current += timedelta(days=1)
    while len(days) < count:
        if seq.is_business_day(current, hol):
            days.append(current)
        current += timedelta(days=1)
    return days


def _pick_package(rng: random.Random) -> tuple[str, bool]:
    roll = rng.random()
    if roll < 0.6:
        return deal_pipeline.FRONT_DESK, False
    if roll < 0.9:
        return deal_pipeline.WEBSITE, rng.random() < 0.5
    return "Property Video Walkthroughs", False


def _sum_rollups(rows: list[dict]) -> dict:
    total = {key: 0 for key in revenue_metrics.ROLLUP_COUNTERS}
    for row in rows:
        for key in revenue_metrics.ROLLUP_COUNTERS:
            total[key] += int(row.get(key, 0))
    return total


def run_simulation(config: DryRunConfig, db_dir: str | os.PathLike | None = None,
                   environ=None) -> dict:
    """Run the dry run and return the report dict.

    ``db_dir``: directory for the throwaway database (a temporary directory
    that is deleted afterwards when omitted). The report includes
    ``database_path`` only when ``db_dir`` is given.
    """
    check_environment(environ)
    config.validate()
    if db_dir is None:
        with tempfile.TemporaryDirectory(prefix="revenue-dryrun-") as tmp:
            report = _run(config, Path(tmp) / "dryrun.db")
        report.pop("database_path", None)
        return report
    return _run(config, Path(db_dir) / "dryrun.db")


def _run(config: DryRunConfig, db_path: Path) -> dict:
    if db_path.exists():
        raise DryRunRefused(f"{db_path} already exists; the dry run needs a fresh database")
    with network_guard() as net:
        report = _simulate(config, str(db_path))
    report["safety"]["network_connections_attempted"] = net["count"]
    report["safety"]["network_used"] = net["count"] > 0
    return report


def _simulate(config: DryRunConfig, db: str) -> dict:  # noqa: C901 - one linear story
    rng = random.Random(config.seed)
    rates = config.scaled_rates()
    clock = SimClock()
    days = business_days(config.start, config.days)

    store = Store(db)
    revenue = SqliteRevenueStore(db, clock=clock)
    queue = ApprovalQueue(db, postal_address=SAMPLE_POSTAL_ADDRESS)
    holidays = seq.planning_holidays(days[0]) | seq.planning_holidays(days[-1])

    clock.set(days[0], 8)
    for lead in sample_leads(config.leads, rng):
        if store.add_lead(lead) != "added":
            raise RuntimeError(f"sample lead was not added: {lead['email']}")
    leads = store.leads(config.leads)
    leads_by_id = {int(ld["id"]): ld for ld in leads}

    events: list[dict] = [{"kind": "lead_found", "at": days[0].isoformat()} for _ in leads]
    sent_touches: list[dict] = []          # simulated "sent" ledger for the Gmail index
    inbox_by_day: dict[int, list[dict]] = {}
    pending_reply_leads: set[int] = set()
    deal_events: dict[int, list[tuple]] = {}
    deals: dict[int, dict] = {}            # deal_id -> pure deal dict (deal_pipeline shape)
    processed_ids: set[str] = set()
    msg_counter = 0

    counters = {
        "drafts_planned": 0, "drafts_approved_dryrun": 0, "assert_sendable_passed": 0,
        "gmail_draft_payloads_built_not_submitted": 0, "touches_recorded_sent": 0,
        "sent_by_touch": {"1": 0, "2": 0, "3": 0}, "inbox_messages_seen": 0,
        "inbox_unmatched": 0, "inbox_skipped_already_processed": 0,
        "replies_generated_by_outcome": {k: 0 for k in OUTCOME_ORDER},
        "replies_by_label": {}, "booking_reply_drafts": 0, "proposal_drafts": 0,
        "invoice_drafts": 0, "invoice_draft_total_usd": 0, "planner_skipped_blocked": 0,
    }
    daily: list[dict] = []
    daily_flag_counts: dict[str, int] = {}
    days_would_pause: list[str] = []
    paused_days: list[str] = []
    pause_next_day = False

    def next_id(prefix: str) -> str:
        nonlocal msg_counter
        msg_counter += 1
        return f"dryrun-{prefix}-{msg_counter:06d}"

    def schedule_deal(day_index: int, item: tuple) -> None:
        deal_events.setdefault(day_index, []).append(item)

    def lag(lo: int, hi: int) -> int:
        return rng.randint(lo, hi)

    for index, today in enumerate(days):
        day_iso = today.isoformat()

        # 1. Morning inbox: triage simulated Gmail replies (plus yesterday's
        #    again, as an overlapping search window would return them).
        clock.set(today, 9)
        batch = list(inbox_by_day.get(index - 1, [])) + list(inbox_by_day.get(index, []))
        if rng.random() < 0.15:
            batch.append(noise_message(next_id("noise"), clock.now))
        counters["inbox_messages_seen"] += len(batch)
        sent_index = gmail_bridge.build_sent_index(sent_touches)
        result = gmail_bridge.triage_inbox_batch(batch, leads, sent_index, processed_ids,
                                                 owner_address=SAMPLE_FROM_ADDR)
        if result["sends_anything"] is not False:
            raise RuntimeError("gmail_bridge reported that it would send something")
        counters["inbox_unmatched"] += result["unmatched"]
        counters["inbox_skipped_already_processed"] += result["skipped_processed"]
        processed_ids.update(m for m in result["unmatched_message_ids"] if m)
        for item in result["items"]:
            processed_ids.add(item["message_id"])
            triage = item["triage"]
            label = triage["label"]
            lead_id = int(item["lead_id"])
            pending_reply_leads.discard(lead_id)
            counters["replies_by_label"][label] = counters["replies_by_label"].get(label, 0) + 1
            apply_triage(store, item["apply_to_email"], triage, today=today)
            raw = next(m for m in batch if m["id"] == item["message_id"])
            message = gmail_bridge.normalize_gmail_message(raw)
            revenue.record_reply(lead_id, item["from_addr"], message["subject"],
                                 strip_quoted(message["body_text"])[:500], label,
                                 triage["confidence"])
            if label == "bounce":
                events.append({"kind": "bounce", "at": day_iso})
            elif label == "auto_reply":
                pass  # not a human reply: excluded from reply-rate metrics
            else:
                events.append({"kind": "reply", "at": day_iso, "label": label})
                if label == "stop":
                    events.append({"kind": "opt_out", "at": day_iso})
            if label in ("interested", "question"):
                package, care = _pick_package(rng)
                pkg = PACKAGES[package]
                deal_id = revenue.upsert_deal(lead_id, "replied", package,
                                              pkg["upfront_usd"], pkg["monthly_usd"])
                deals[deal_id] = deal_pipeline.advance(
                    {"id": deal_id, "lead_id": lead_id, "stage": "new", "package": package,
                     "care_plan": care}, "replied", at=clock.now)
                deal_pipeline.booking_reply(triage, SAMPLE_BOOKING_URL,
                                            SAMPLE_SENDER["from_name"])
                counters["booking_reply_drafts"] += 1
                if rng.random() < config.demo_rate:
                    schedule_deal(index + lag(1, 3), (deal_id, "demo_booked"))
                else:
                    schedule_deal(index + lag(3, 6), (deal_id, "lost"))

        # 2. Deal progress scheduled for today.
        clock.set(today, 9, 30)
        for deal_id, target in deal_events.pop(index, []):
            deal = deals[deal_id]
            if deal["stage"] in deal_pipeline.TERMINAL_STAGES:
                continue
            if target == "lost":
                reason = "simulated: no response after reply" if deal["stage"] == "replied" \
                    else "simulated: chose not to proceed"
                deals[deal_id] = deal_pipeline.advance(deal, "lost", at=clock.now,
                                                       lost_reason=reason)
                revenue.set_deal_stage(deal_id, "lost", reason)
                continue
            deals[deal_id] = deal = deal_pipeline.advance(deal, target, at=clock.now)
            revenue.set_deal_stage(deal_id, target)
            if target == "demo_booked":
                events.append({"kind": "demo_booked", "at": day_iso})
                if rng.random() < config.proposal_rate:
                    schedule_deal(index + lag(1, 2), (deal_id, "proposal_sent"))
                else:
                    schedule_deal(index + lag(2, 4), (deal_id, "lost"))
            elif target == "proposal_sent":
                deal_pipeline.proposal_for_deal(deal, leads_by_id[deal["lead_id"]])
                counters["proposal_drafts"] += 1
                events.append({"kind": "proposal_sent", "at": day_iso})
                if rng.random() < config.win_rate:
                    schedule_deal(index + lag(2, 5), (deal_id, "won"))
                else:
                    schedule_deal(index + lag(3, 6), (deal_id, "lost"))
            elif target == "won":
                invoice = deal_pipeline.invoice_draft(deal)
                if invoice["charges_anything"] is not False or invoice["checkout_url"]:
                    raise RuntimeError("invoice draft unexpectedly carries a charge or checkout")
                revenue.create_invoice_draft(deal_id, invoice["amount_usd"])
                counters["invoice_drafts"] += 1
                counters["invoice_draft_total_usd"] += invoice["amount_usd"]
                events.append({"kind": "deal_won", "at": day_iso,
                               "amount": invoice["amount_usd"]})

        # 3. Plan today's drafts -> dry-run approval -> record as sent (simulated).
        clock.set(today, 10)
        if pause_next_day and config.honor_pause:
            paused_days.append(day_iso)
            drafts = []
        else:
            suppressions = seq.suppressions_from_store(store, leads)
            drafts = seq.plan_due_touches(
                leads, revenue.touch_history_for_planner(), revenue.replies_for_planner(),
                suppressions, today, config.daily_cap, sender=SAMPLE_SENDER,
                holidays=holidays)
        counters["drafts_planned"] += len(drafts)
        blocked = revenue.blocked_lead_ids()
        for minute, draft in enumerate(drafts):
            lead_id = int(draft["lead_id"])
            if lead_id in blocked:
                counters["planner_skipped_blocked"] += 1
                continue
            clock.set(today, 10 + minute // 60, minute % 60)
            sequence_id = revenue.start_sequence(lead_id)
            touch_id = revenue.save_draft(sequence_id, draft)
            queued = queue.enqueue_drafts([draft], now=clock.now)
            if not queued["enqueued"]:
                raise RuntimeError(f"draft was not queued: {queued['skipped']}")
            queue_id = queued["enqueued"][0]
            reviewed = queue.get(queue_id)
            # DRY RUN ONLY: the pseudo-owner approves so the loop can run unattended.
            approved = queue.approve(queue_id, DRYRUN_APPROVER,
                                     expected_hash=reviewed["content_hash"], now=clock.now)
            counters["drafts_approved_dryrun"] += 1
            seq.assert_sendable(approved, suppressions, postal_address=SAMPLE_POSTAL_ADDRESS)
            counters["assert_sendable_passed"] += 1
            gmail_bridge.draft_payload_for_touch(approved, SAMPLE_FROM_ADDR,
                                                 suppressions=suppressions,
                                                 postal_address=SAMPLE_POSTAL_ADDRESS)
            counters["gmail_draft_payloads_built_not_submitted"] += 1
            revenue.approve_touch(touch_id, DRYRUN_APPROVER, postal_address=SAMPLE_POSTAL_ADDRESS)
            message_id = next_id("sent")
            revenue.mark_sent(touch_id, message_id)  # records a SIMULATED send only
            queue.mark_sent(queue_id, message_id, now=clock.now)
            counters["touches_recorded_sent"] += 1
            counters["sent_by_touch"][str(draft["touch_number"])] += 1
            events.append({"kind": "email_sent", "at": day_iso})
            sent = {"lead_id": lead_id, "status": "sent", "email": draft["email"],
                    "thread_id": f"dryrun-thread-{lead_id:05d}", "subject": approved["subject"],
                    "body": approved["body"], "touch_number": draft["touch_number"]}
            sent_touches.append(sent)

            # Decide (seeded) whether this simulated recipient replies, and when.
            if lead_id in pending_reply_leads:
                continue
            roll, cumulative, outcome = rng.random(), 0.0, None
            for name in OUTCOME_ORDER:
                if name == "bounce" and draft["touch_number"] != 1:
                    continue
                cumulative += rates[name]
                if roll < cumulative:
                    outcome = name
                    break
            if outcome is None:
                continue
            arrive = index + (1 if outcome in ("bounce", "auto_reply") else lag(1, 3))
            if arrive >= len(days):
                continue  # would arrive after the simulated period
            pending_reply_leads.add(lead_id)
            counters["replies_generated_by_outcome"][outcome] += 1
            arrival = datetime.combine(days[arrive], time(7, 30), tzinfo=timezone.utc)
            inbox_by_day.setdefault(arrive, []).append(
                simulated_reply(outcome, next_id("in"), sent, arrival))

        # 4. End of day: rollup, persist, health flags.
        clock.set(today, 18)
        row = revenue_metrics.daily_rollup(events, today)
        revenue.upsert_metrics_day(row)
        flags = revenue_metrics.health_flags(row)
        cumulative_row = _sum_rollups(daily + [row])
        cumulative_flags = revenue_metrics.health_flags(cumulative_row)
        # Mirror the app's pause decision (revenue_pipeline.pause_state): the
        # day's own flags OR the trailing 7-day window (no resumes here).
        window_start = (today - timedelta(days=HEALTH_WINDOW_DAYS - 1)).isoformat()
        window_row = _sum_rollups([r for r in daily + [row] if str(r["day"]) >= window_start])
        window_flags = revenue_metrics.health_flags(window_row)
        for flag in flags:
            daily_flag_counts[flag["code"]] = daily_flag_counts.get(flag["code"], 0) + 1
        pause_next_day = (revenue_metrics.should_pause_sending(flags)
                          or revenue_metrics.should_pause_sending(window_flags))
        if pause_next_day:
            days_would_pause.append(day_iso)
        daily.append({**row, "flags": [f["code"] for f in flags],
                      "window_flags": [f["code"] for f in window_flags],
                      "cumulative_flags": [f["code"] for f in cumulative_flags]})

    # ---------------------------------------------------------------- report
    totals = _sum_rollups(daily)
    final_flags = revenue_metrics.health_flags(totals)
    stages: dict[str, int] = {}
    for deal in deals.values():
        stages[deal["stage"]] = stages.get(deal["stage"], 0) + 1
    suppressions_by_reason = {
        r["reason"]: r["n"] for r in store.conn.execute(
            "SELECT reason, COUNT(*) AS n FROM suppressions GROUP BY reason ORDER BY reason")}
    sequence_status = {
        r["status"]: r["n"] for r in revenue.conn.execute(
            "SELECT status, COUNT(*) AS n FROM gc_agency_sequences GROUP BY status ORDER BY status")}
    max_per_day = max((d["emails_sent"] for d in daily), default=0)
    mrr = deal_pipeline.mrr(list(deals.values()))
    pipeline = deal_pipeline.pipeline_value(list(deals.values()))

    store.conn.close()
    revenue.close()
    queue.conn.close()

    return {
        "label": DRYRUN_LABEL,
        "config": {**{k: v for k, v in asdict(config).items() if k != "start"},
                   "start": config.start.isoformat(), "scaled_rates": rates},
        "period": {"first_day": days[0].isoformat(), "last_day": days[-1].isoformat(),
                   "business_days": len(days)},
        "leads": len(leads),
        "outreach": {
            "drafts_planned": counters["drafts_planned"],
            "drafts_approved_by_dryrun_owner": counters["drafts_approved_dryrun"],
            "assert_sendable_passed": counters["assert_sendable_passed"],
            "touches_recorded_sent_simulated": counters["touches_recorded_sent"],
            "sent_by_touch": counters["sent_by_touch"],
            "max_sent_in_one_day": max_per_day,
            "daily_cap": config.daily_cap,
            "planner_skipped_blocked": counters["planner_skipped_blocked"],
            "sequences_by_status": sequence_status,
        },
        "inbox": {
            "messages_seen": counters["inbox_messages_seen"],
            "unmatched": counters["inbox_unmatched"],
            "skipped_already_processed": counters["inbox_skipped_already_processed"],
            "replies_generated_by_outcome": counters["replies_generated_by_outcome"],
            "replies_by_label": dict(sorted(counters["replies_by_label"].items())),
        },
        "suppressions_by_reason": suppressions_by_reason,
        "deals": {
            "by_stage": dict(sorted(stages.items())),
            "demos_booked": totals["demos_booked"],
            "proposals_sent": totals["proposals_sent"],
            "won": totals["deals_won"],
            "booking_reply_drafts": counters["booking_reply_drafts"],
            "proposal_drafts": counters["proposal_drafts"],
            "invoice_drafts": counters["invoice_drafts"],
            "invoice_draft_total_usd": counters["invoice_draft_total_usd"],
            "mrr_usd": mrr["mrr_usd"],
            "mrr_by_package": mrr["by_package"],
            "pipeline_weighted_first_invoice_usd": pipeline["weighted_first_invoice_usd"],
            "open_deals": pipeline["open_deals"],
        },
        "metrics": {
            "totals": totals,
            "funnel": revenue_metrics.funnel(totals),
            "daily": daily,
        },
        "health": {
            "daily_flag_counts": dict(sorted(daily_flag_counts.items())),
            "final_flags": [{"code": f["code"], "severity": f["severity"],
                             "message": f["message"]} for f in final_flags],
            "days_where_sending_would_pause": days_would_pause,
            "paused_days": paused_days,
        },
        "safety": {
            "real_emails_sent": 0,
            "gmail_api_calls": 0,
            "gmail_draft_payloads_built_not_submitted":
                counters["gmail_draft_payloads_built_not_submitted"],
            "approver": f"{DRYRUN_APPROVER} (simulation only, not a real approval)",
            "sample_sender_address": SAMPLE_POSTAL_ADDRESS,
            "lead_domains": "reserved documentation domains only (example.com, example.org, .test)",
            "database": "temporary SQLite file",
            "network_connections_attempted": None,   # filled in by _run
            "network_used": None,
        },
        "database_path": db,
    }


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def format_summary(report: dict) -> str:
    out, deals, inbox, safety = report["outreach"], report["deals"], report["inbox"], report["safety"]
    lines = [
        f"=== Revenue pipeline DRY RUN ({report['label']}) ===",
        f"Period: {report['period']['first_day']} .. {report['period']['last_day']} "
        f"({report['period']['business_days']} business days), seed {report['config']['seed']}, "
        f"{report['leads']} fictional leads, reply-rate scale {report['config']['reply_rate_scale']}",
        "",
        f"Sends (simulated): {out['touches_recorded_sent_simulated']}  by touch {out['sent_by_touch']}"
        f"  max/day {out['max_sent_in_one_day']} (cap {out['daily_cap']})",
        f"Drafts planned {out['drafts_planned']}, approved by {DRYRUN_APPROVER} "
        f"{out['drafts_approved_by_dryrun_owner']}, passed assert_sendable "
        f"{out['assert_sendable_passed']}",
        f"Sequences: {out['sequences_by_status']}",
        f"Replies by label: {inbox['replies_by_label']}",
        f"Inbox: {inbox['messages_seen']} seen, {inbox['unmatched']} unmatched, "
        f"{inbox['skipped_already_processed']} already processed",
        f"Suppressions: {report['suppressions_by_reason']}",
        f"Deals by stage: {deals['by_stage']}",
        f"Demos {deals['demos_booked']}, proposals {deals['proposals_sent']}, wins {deals['won']}, "
        f"invoice drafts {deals['invoice_drafts']} (${deals['invoice_draft_total_usd']})",
        f"MRR: ${deals['mrr_usd']}/month {deals['mrr_by_package']}; "
        f"weighted open pipeline ${deals['pipeline_weighted_first_invoice_usd']}",
        f"Health flags fired (days): {report['health']['daily_flag_counts']}",
        "Final flags: " + (", ".join(f"{f['code']} ({f['severity']})"
                                     for f in report["health"]["final_flags"]) or "none"),
        f"Days where sending would pause: {len(report['health']['days_where_sending_would_pause'])}",
        "",
        f"SAFETY: real emails sent = {safety['real_emails_sent']}; Gmail API calls = "
        f"{safety['gmail_api_calls']}; network connections attempted = "
        f"{safety['network_connections_attempted']} (network used: {safety['network_used']}); "
        f"Gmail draft payloads built but never submitted = "
        f"{safety['gmail_draft_payloads_built_not_submitted']}; database = {safety['database']}.",
    ]
    return "\n".join(lines)


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=15, help="business days to simulate (15)")
    parser.add_argument("--seed", type=int, default=7, help="RNG seed (7)")
    parser.add_argument("--leads", type=int, default=200, help="fictional leads (200)")
    parser.add_argument("--reply-rate-scale", type=float, default=1.0,
                        help="multiply every simulated reply rate (1.0)")
    parser.add_argument("--daily-cap", type=int, default=25, help="max sends per day (<= 25)")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2027, 1, 4),
                        help="first simulated day, YYYY-MM-DD (2027-01-04)")
    parser.add_argument("--honor-pause", action="store_true",
                        help="skip a day's sends after a pause_sending health flag")
    parser.add_argument("--json", action="store_true", help="print the full JSON report")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    config = DryRunConfig(days=args.days, seed=args.seed, leads=args.leads,
                          reply_rate_scale=args.reply_rate_scale, daily_cap=args.daily_cap,
                          start=args.start, honor_pause=args.honor_pause)
    try:
        report = run_simulation(config)
    except DryRunRefused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"invalid configuration: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(format_summary(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
