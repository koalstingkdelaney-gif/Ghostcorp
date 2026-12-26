"""Revenue reporting: derive daily events from stored rows, roll them up into
``gc_agency_metrics_daily`` and build a weekly owner digest.

Days are business-local calendar days (``America/Indiana/Indianapolis`` by
default), so a send at 04:30Z on 2 November 2026 counts on 1 November (23:30
EST), and DST days are 23 or 25 hours long.

What this module does NOT do:
- It sends nothing, contacts no one, and never calls a mail, chat or payment
  provider. The digest is returned to the caller only.
- It changes no lead, touch, reply, deal or invoice. The only write is
  ``rollup_from_store`` upserting one ``gc_agency_metrics_daily`` row.
- It charges nothing and invents no prices: MRR and pipeline value come from
  ``app.deal_pipeline`` and the published rate card.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app import deal_pipeline
from app.outreach_sequencer import BUSINESS_TZ
from app.revenue_metrics import (
    BENCHMARK_MIN_SENDS,
    BOUNCE_RATE_MAX,
    OPT_OUT_RATE_MAX,
    REPLY_RATE_BENCHMARK,
    REPLY_RATE_BENCHMARK_SOURCE,
    ROLLUP_COUNTERS,
    ZERO_REPLY_MIN_SENDS,
    daily_rollup,
    health_flags,
    should_pause_sending,
)

__all__ = [
    "ReportingError", "BUSINESS_TZ", "local_day_window", "default_report_day",
    "events_from_store", "derive_events", "rollup_from_store", "weekly_digest", "next_action",
]

# Reply labels that are not a human reply. A bounce becomes a "bounce" event;
# an auto-reply (out of office) is not counted at all.
_BOUNCE_LABELS = frozenset({"bounce"})
_OPT_OUT_LABELS = frozenset({"stop"})
_IGNORED_LABELS = frozenset({"auto_reply"})
LEAD_SCAN_LIMIT = 5000


class ReportingError(ValueError):
    """Bad input to a report (unknown time zone, malformed or future day)."""


# --------------------------------------------------------------------------
# Days and windows
# --------------------------------------------------------------------------

def _zone(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ReportingError(f"unknown time zone: {tz!r}") from exc


def _as_day(value: Any, name: str = "day") -> date:
    if isinstance(value, datetime):
        raise ReportingError(f"{name} must be a calendar date (YYYY-MM-DD), not a datetime")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if len(text) == 10:
            try:
                return date.fromisoformat(text)
            except ValueError:
                pass
    raise ReportingError(f"{name} must be a date in YYYY-MM-DD form")


def local_day_window(day: Any, tz: str = BUSINESS_TZ, days: int = 1) -> tuple[datetime, datetime]:
    """UTC [start, end) covering ``days`` local calendar days from ``day``.

    Built from local midnights, so a DST day is 23 or 25 hours long."""
    zone = _zone(tz)
    first = _as_day(day)
    start = datetime.combine(first, time(0), tzinfo=zone)
    end = datetime.combine(first + timedelta(days=days), time(0), tzinfo=zone)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def _local_date(value: Any, zone: ZoneInfo) -> date | None:
    """Local calendar date of a stored timestamp (naive = UTC), else None."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(zone).date()


def _utc_now() -> datetime:
    """The current time; tests replace this rather than the functions below."""
    return datetime.now(timezone.utc)


def default_report_day(now: datetime | None = None, tz: str = BUSINESS_TZ) -> date:
    """Yesterday in the business time zone."""
    zone = _zone(tz)
    current = now if now is not None else _utc_now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(zone).date() - timedelta(days=1)


def local_today(now: datetime | None = None, tz: str = BUSINESS_TZ) -> date:
    return default_report_day(now, tz) + timedelta(days=1)


# --------------------------------------------------------------------------
# Deriving events from stored rows
# --------------------------------------------------------------------------

def derive_events(revenue_store, agency_store, first_day: Any, tz: str = BUSINESS_TZ,
                  days: int = 1) -> dict:
    """Events for ``days`` local days starting ``first_day``, plus notes.

    Each event's ``at`` is the LOCAL calendar date (ISO string), so
    ``revenue_metrics.daily_rollup`` buckets it on the business day rather
    than the UTC day. Returns ``{"events", "notes", "window"}``.
    """
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 31:
        raise ReportingError("days must be an integer between 1 and 31")
    zone = _zone(tz)
    first = _as_day(first_day)
    last = first + timedelta(days=days - 1)
    lo, hi = local_day_window(first, tz, days)
    events: list[dict] = []
    notes: list[str] = []

    def in_range(value: Any) -> date | None:
        local = _local_date(value, zone)
        return local if local is not None and first <= local <= last else None

    # Sends: touches recorded as sent (by a separately reviewed sender).
    for touch in revenue_store.sent_touches_between(lo, hi):
        local = in_range(touch.get("sent_at"))
        if local:
            events.append({"kind": "email_sent", "at": local.isoformat(),
                           "touch_id": touch.get("id"), "lead_id": touch.get("lead_id")})

    # Replies, bounces and opt-outs from reply labels.
    auto_replies = 0
    for reply in revenue_store.replies_received_between(lo, hi):
        local = in_range(reply.get("received_at"))
        if not local:
            continue
        label = str(reply.get("label") or "unlabeled").strip().lower()
        base = {"at": local.isoformat(), "reply_id": reply.get("id"), "lead_id": reply.get("lead_id")}
        if label in _BOUNCE_LABELS:
            events.append({"kind": "bounce", **base})
        elif label in _IGNORED_LABELS:
            auto_replies += 1
        elif label in _OPT_OUT_LABELS:
            # An unsubscribe reply is a human reply and an opt-out.
            events.append({"kind": "opt_out", **base})
            events.append({"kind": "reply", "label": label, **base})
        else:
            events.append({"kind": "reply", "label": label, **base})
    if auto_replies:
        notes.append(f"{auto_replies} auto-reply message(s) not counted as replies")

    # Deals moving to demo_booked / proposal_sent / won.
    for deal in revenue_store.list_deals():
        base = {"deal_id": deal.get("id"), "lead_id": deal.get("lead_id")}
        local = in_range(deal.get("booked_at"))
        if local:
            events.append({"kind": "demo_booked", "at": local.isoformat(), **base})
        if deal.get("stage") == "proposal_sent":
            # No proposal timestamp is stored; updated_at is when the deal last
            # changed, which for a deal still at proposal_sent is the move there.
            local = in_range(deal.get("updated_at"))
            if local:
                events.append({"kind": "proposal_sent", "at": local.isoformat(), **base})
        local = in_range(deal.get("won_at"))
        if local:
            amount = int(deal.get("upfront_usd") or 0) + int(deal.get("monthly_usd") or 0)
            events.append({"kind": "deal_won", "at": local.isoformat(), "amount": amount, **base})

    # Leads found, from the agency store's created_at when it has one.
    leads_fn = getattr(agency_store, "leads", None) if agency_store is not None else None
    if callable(leads_fn):
        leads = leads_fn(limit=LEAD_SCAN_LIMIT)
        if len(leads) >= LEAD_SCAN_LIMIT:
            notes.append(f"lead scan hit its {LEAD_SCAN_LIMIT}-row cap; leads_found may be low")
        for lead in leads:
            local = in_range(lead.get("created_at"))
            if local:
                events.append({"kind": "lead_found", "at": local.isoformat(),
                               "lead_id": lead.get("id")})
    else:
        notes.append("no agency store: leads_found not derived")

    return {"events": events, "notes": notes,
            "window": {"first_day": first.isoformat(), "last_day": last.isoformat(), "tz": tz,
                       "start_utc": lo.isoformat(), "end_utc": hi.isoformat()}}


def events_from_store(revenue_store, agency_store, day: Any,
                      tz: str = BUSINESS_TZ) -> list[dict]:
    """The daily event list for one local day, derived from stored rows."""
    return derive_events(revenue_store, agency_store, day, tz)["events"]


def rollup_from_store(revenue_store, agency_store, day: Any, tz: str = BUSINESS_TZ,
                      now: datetime | None = None) -> dict:
    """Derive one local day's events, count them with ``daily_rollup``, upsert
    the ``gc_agency_metrics_daily`` row and return it with its health flags.

    Refuses a day after the local today (nothing can have happened yet).
    Re-running for the same day replaces that day's row with fresh counts.
    """
    target = _as_day(day)
    if target > local_today(now, tz):
        raise ReportingError("day is in the future")
    derived = derive_events(revenue_store, agency_store, target, tz)
    row = daily_rollup(derived["events"], target)
    flags = health_flags(row)
    saved = revenue_store.upsert_metrics_day(row)
    return {"metrics": saved, "health_flags": flags,
            "should_pause_sending": should_pause_sending(flags),
            "events_counted": len(derived["events"]), "notes": derived["notes"],
            "window": derived["window"], "partial_day": target == local_today(now, tz)}


# --------------------------------------------------------------------------
# Weekly digest
# --------------------------------------------------------------------------

def _sum_rows(rows: Iterable[Mapping[str, Any]]) -> dict:
    total = {key: 0 for key in ROLLUP_COUNTERS}
    for row in rows:
        for key in ROLLUP_COUNTERS:
            total[key] += int(row.get(key) or 0)
    return total


def _per_100(num: int, den: int) -> float | None:
    return None if den <= 0 else round(100.0 * num / den, 3)


def next_action(totals: Mapping[str, Any]) -> dict:
    """The single most useful next step for a week's totals. First match wins:

    1. opt-out rate > 1%            -> pause_sending
    2. bounce rate > 3%             -> clean_list
    3. 0 positive replies, >=150 sends -> rewrite_offer_or_targeting
    4. nothing sent                 -> review_approval_queue
    5. otherwise                    -> keep_going
    """
    sent = int(totals.get("emails_sent") or 0)
    bounces = int(totals.get("bounces") or 0)
    opt_outs = int(totals.get("opt_outs") or 0)
    positive = int(totals.get("positive_replies") or 0)
    if sent and opt_outs / sent > OPT_OUT_RATE_MAX:
        return {"code": "pause_sending",
                "message": (f"Opt-outs are {opt_outs / sent:.2%} of sends (limit "
                            f"{OPT_OUT_RATE_MAX:.0%}). Pause sending and review targeting and copy "
                            "before resuming.")}
    if sent and bounces / sent > BOUNCE_RATE_MAX:
        return {"code": "clean_list",
                "message": (f"Bounces are {bounces / sent:.2%} of sends (limit {BOUNCE_RATE_MAX:.0%}). "
                            "Verify the lead list and check the sending domain before sending more.")}
    if sent >= ZERO_REPLY_MIN_SENDS and positive == 0:
        return {"code": "rewrite_offer_or_targeting",
                "message": (f"{sent} sends and no positive replies. Rewrite the offer or change "
                            "which businesses are targeted.")}
    if sent == 0:
        return {"code": "review_approval_queue",
                "message": "Nothing was sent this week. Review and approve the queued drafts."}
    return {"code": "keep_going",
            "message": "No problems flagged. Keep the current volume and offer."}


def _fmt_money(value: float | int) -> str:
    return f"${value:,.2f}" if isinstance(value, float) and value != int(value) else f"${int(value):,}"


def _fmt_rate(value: float | None, suffix: str = "") -> str:
    return "n/a" if value is None else f"{value:.2f}{suffix}"


def weekly_digest(revenue_store, week_ending: Any, tz: str = BUSINESS_TZ,
                  agency_store=None) -> dict:
    """A plain-text and Markdown digest of the 7 local days ending
    ``week_ending`` (inclusive), derived from stored rows. Sends nothing."""
    end_day = _as_day(week_ending, "week_ending")
    start_day = end_day - timedelta(days=6)
    derived = derive_events(revenue_store, agency_store, start_day, tz, days=7)
    per_day = [daily_rollup(derived["events"], start_day + timedelta(days=i)) for i in range(7)]
    totals = _sum_rows(per_day)
    flags = health_flags(totals)

    sent = totals["emails_sent"]
    positive_per_100 = _per_100(totals["positive_replies"], sent)
    benchmark_per_100 = round(REPLY_RATE_BENCHMARK * 100, 3)
    if sent < BENCHMARK_MIN_SENDS:
        benchmark_status = "sample_too_small"
    elif positive_per_100 is not None and positive_per_100 >= benchmark_per_100:
        benchmark_status = "at_or_above"
    else:
        benchmark_status = "below"

    deals = revenue_store.list_deals()
    won_ids = {e["deal_id"] for e in derived["events"] if e["kind"] == "deal_won"}
    mrr = deal_pipeline.mrr(deals)
    new_mrr = deal_pipeline.mrr([d for d in deals if d.get("id") in won_ids])
    pipeline = deal_pipeline.pipeline_value(deals)
    action = next_action(totals)

    numbers = {
        "leads_found": totals["leads_found"] if agency_store is not None else None,
        "emails_sent": sent,
        "replies": totals["replies"],
        "positive_replies": totals["positive_replies"],
        "positive_replies_per_100_sends": positive_per_100,
        "benchmark_per_100_sends": benchmark_per_100,
        "benchmark_status": benchmark_status,
        "benchmark_source": REPLY_RATE_BENCHMARK_SOURCE,
        "bounces": totals["bounces"],
        "bounce_rate_pct": _per_100(totals["bounces"], sent),
        "bounce_rate_limit_pct": BOUNCE_RATE_MAX * 100,
        "opt_outs": totals["opt_outs"],
        "opt_out_rate_pct": _per_100(totals["opt_outs"], sent),
        "opt_out_rate_limit_pct": OPT_OUT_RATE_MAX * 100,
        "demos_booked": totals["demos_booked"],
        "proposals_sent": totals["proposals_sent"],
        "deals_won": totals["deals_won"],
        "booked_value_usd": totals["revenue_usd"],
        "mrr_usd": mrr["mrr_usd"],
        "new_mrr_usd": new_mrr["mrr_usd"],
        "won_deals_all_time": mrr["won_deals"],
        "open_deals": pipeline["open_deals"],
        "pipeline_weighted_first_invoice_usd": pipeline["weighted_first_invoice_usd"],
        "pipeline_weighted_mrr_usd": pipeline["weighted_mrr_usd"],
        "unpriced_deal_ids": sorted({*mrr["unpriced_deal_ids"], *pipeline["unpriced_deal_ids"]},
                                    key=lambda x: (x is None, x)),
    }
    text, markdown = _render(start_day, end_day, tz, numbers, flags, action, derived["notes"])
    return {"week_start": start_day.isoformat(), "week_ending": end_day.isoformat(), "tz": tz,
            "numbers": numbers, "per_day": per_day, "health_flags": flags,
            "next_action": action, "notes": derived["notes"],
            "text": text, "markdown": markdown, "sends_anything": False}


def _render(start_day: date, end_day: date, tz: str, n: dict, flags: list[dict],
            action: dict, notes: list[str]) -> tuple[str, str]:
    bench = {"sample_too_small": f"sample too small (need {BENCHMARK_MIN_SENDS} sends)",
             "at_or_above": "at or above benchmark", "below": "below benchmark"}[n["benchmark_status"]]
    rows = [
        ("Sends", str(n["emails_sent"])),
        ("Replies", str(n["replies"])),
        ("Positive replies", f"{n['positive_replies']} "
                             f"({_fmt_rate(n['positive_replies_per_100_sends'])} per 100 sends; "
                             f"benchmark {n['benchmark_per_100_sends']:.2f}: {bench})"),
        ("Bounces", f"{n['bounces']} ({_fmt_rate(n['bounce_rate_pct'], '%')}; "
                    f"limit {n['bounce_rate_limit_pct']:.0f}%)"),
        ("Opt-outs", f"{n['opt_outs']} ({_fmt_rate(n['opt_out_rate_pct'], '%')}; "
                     f"limit {n['opt_out_rate_limit_pct']:.0f}%)"),
        ("Demos booked", str(n["demos_booked"])),
        ("Proposals sent", str(n["proposals_sent"])),
        ("Deals won", f"{n['deals_won']} (booked value {_fmt_money(n['booked_value_usd'])})"),
        ("MRR (won deals, rate card)", f"{_fmt_money(n['mrr_usd'])}/month "
                                       f"(+{_fmt_money(n['new_mrr_usd'])} this week)"),
        ("Pipeline (weighted first invoice)", f"{_fmt_money(n['pipeline_weighted_first_invoice_usd'])} "
                                              f"across {n['open_deals']} open deal(s)"),
    ]
    if n["leads_found"] is not None:
        rows.insert(0, ("Leads found", str(n["leads_found"])))
    title = f"GhostCorp revenue digest, {start_day.isoformat()} to {end_day.isoformat()} ({tz})"
    flag_lines = [f"[{f['severity']}] {f['message']}" for f in flags] or ["none"]

    text_lines = [title, ""] + [f"{k}: {v}" for k, v in rows] + ["", "Flags:"]
    text_lines += [f"- {line}" for line in flag_lines]
    text_lines += ["", f"Next action ({action['code']}): {action['message']}"]
    if notes:
        text_lines += ["", "Notes:"] + [f"- {note}" for note in notes]
    text_lines += ["", "Benchmark: " + n["benchmark_source"] + ".",
                   "This digest was generated only; nothing was sent."]

    md = [f"## {title}", "", "| Metric | Value |", "| --- | --- |"]
    md += [f"| {k} | {v} |" for k, v in rows]
    md += ["", "**Flags**", ""] + [f"- {line}" for line in flag_lines]
    md += ["", f"**Next action** (`{action['code']}`): {action['message']}"]
    if notes:
        md += ["", "**Notes**", ""] + [f"- {note}" for note in notes]
    md += ["", f"_Benchmark: {n['benchmark_source']}. Generated only; nothing was sent._"]
    return "\n".join(text_lines) + "\n", "\n".join(md) + "\n"
