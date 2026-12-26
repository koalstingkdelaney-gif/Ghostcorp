"""Pure revenue-workflow metrics: funnel conversion, daily rollups, health flags
and simple pipeline projections.

Nothing here touches a database, the network or money. Every function takes
plain Python values and returns plain dicts/lists, so the same logic can feed
the ``gc_agency_metrics_daily`` table, an owner dashboard, or a test.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Iterable, Mapping, Sequence


class MetricsError(ValueError):
    pass


# Ordered funnel stages; the keys match daily_rollup() output and the
# gc_agency_metrics_daily columns, so funnel(daily_rollup(...)) just works.
FUNNEL_STAGES: tuple[str, ...] = (
    "leads_found",
    "emails_sent",
    "replies",
    "positive_replies",
    "demos_booked",
    "proposals_sent",
    "deals_won",
)

ROLLUP_COUNTERS: tuple[str, ...] = (
    "leads_found",
    "emails_sent",
    "replies",
    "positive_replies",
    "bounces",
    "opt_outs",
    "demos_booked",
    "proposals_sent",
    "deals_won",
    "revenue_usd",
)

EVENT_KINDS = frozenset({
    "lead_found",
    "email_sent",
    "reply",
    "bounce",
    "opt_out",
    "demo_booked",
    "proposal_sent",
    "deal_won",
})

POSITIVE_REPLY_LABELS = frozenset({"positive", "interested", "demo_request", "meeting_request"})

# Thresholds.
BOUNCE_RATE_MAX = 0.03            # > 3% bounces: list quality / deliverability problem
OPT_OUT_RATE_MAX = 0.01           # > 1% opt-outs: pause sending
ZERO_REPLY_MIN_SENDS = 150        # 0 replies after this many sends: rewrite offer/targeting
BENCHMARK_MIN_SENDS = 150         # below this, a reply-rate comparison is noise
# Average cold-email reply rate of 0.45%, attributed to a Belkins 2026 study of
# ~7.5M cold emails. Figure supplied in the build brief; not independently
# verified in this repository. Treat it as a reference point, not a target.
REPLY_RATE_BENCHMARK = 0.0045
REPLY_RATE_BENCHMARK_SOURCE = "Belkins 2026 cold email study (~7.5M emails), as cited in the build brief"


def _nonneg_int(value: Any, name: str) -> int:
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int):
        raise MetricsError(f"{name} must be a non-negative integer")
    if value < 0:
        raise MetricsError(f"{name} must be a non-negative integer")
    return value


def _rate(num: int, den: int) -> float | None:
    """num/den, or None when the denominator is zero (undefined, not 0%)."""
    if den <= 0:
        return None
    return num / den


def funnel(counts: Mapping[str, int], stages: Sequence[str] = FUNNEL_STAGES) -> dict:
    """Stage-to-stage conversion rates.

    ``counts`` maps stage name -> count; missing stages count as 0. A step whose
    source stage is 0 has ``rate`` None (undefined) rather than raising or
    reporting a misleading 0%. Rates are not clamped: ``emails_sent`` can
    exceed ``leads_found`` because each lead gets up to three touches.
    """
    if not isinstance(counts, Mapping):
        raise MetricsError("counts must be a mapping of stage -> count")
    if len(stages) < 2:
        raise MetricsError("funnel needs at least two stages")
    if len(set(stages)) != len(stages):
        raise MetricsError("funnel stages must be unique")
    values = {stage: _nonneg_int(counts.get(stage, 0), stage) for stage in stages}
    steps = []
    for src, dst in zip(stages, stages[1:]):
        steps.append({
            "from": src,
            "to": dst,
            "from_count": values[src],
            "to_count": values[dst],
            "rate": _rate(values[dst], values[src]),
        })
    first, last = stages[0], stages[-1]
    return {
        "stages": [{"stage": s, "count": values[s]} for s in stages],
        "steps": steps,
        "overall": {"from": first, "to": last, "rate": _rate(values[last], values[first])},
    }


def _to_day(value: Any, name: str = "day") -> date:
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc)
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        text = value.strip()
        try:
            if len(text) == 10:
                return date.fromisoformat(text)
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise MetricsError(f"{name} is not an ISO date/datetime: {value!r}") from exc
        return _to_day(parsed, name)
    raise MetricsError(f"{name} must be a date, datetime or ISO string")


def daily_rollup(events: Iterable[Mapping[str, Any]], day: date | datetime | str) -> dict:
    """Count one UTC day's events into a gc_agency_metrics_daily-shaped row.

    Each event is a dict with ``kind`` and ``at`` (date, datetime or ISO
    string; naive datetimes are treated as UTC). Kinds: lead_found,
    email_sent, reply (with ``label``), bounce, opt_out, demo_booked,
    proposal_sent, deal_won (with integer USD ``amount`` >= 0). Events on other
    days are ignored. Unknown kinds or malformed events raise MetricsError so
    bad data is surfaced instead of silently dropped.
    """
    target = _to_day(day)
    row: dict[str, Any] = {"day": target.isoformat()}
    row.update({key: 0 for key in ROLLUP_COUNTERS})
    simple = {
        "lead_found": "leads_found",
        "email_sent": "emails_sent",
        "bounce": "bounces",
        "opt_out": "opt_outs",
        "demo_booked": "demos_booked",
        "proposal_sent": "proposals_sent",
    }
    for index, event in enumerate(events):
        if not isinstance(event, Mapping):
            raise MetricsError(f"event {index} must be a mapping")
        kind = event.get("kind")
        if kind not in EVENT_KINDS:
            raise MetricsError(f"event {index} has unknown kind {kind!r}")
        if "at" not in event:
            raise MetricsError(f"event {index} is missing 'at'")
        if _to_day(event["at"], f"event {index} at") != target:
            continue
        if kind in simple:
            row[simple[kind]] += 1
        elif kind == "reply":
            row["replies"] += 1
            label = event.get("label")
            if isinstance(label, str) and label.strip().lower() in POSITIVE_REPLY_LABELS:
                row["positive_replies"] += 1
        elif kind == "deal_won":
            row["deals_won"] += 1
            row["revenue_usd"] += _nonneg_int(event.get("amount", 0), f"event {index} amount")
    return row


def health_flags(rollup: Mapping[str, Any]) -> list[dict]:
    """Deliverability and offer-quality warnings for a rollup (one day or summed).

    Each flag: ``code``, ``severity`` (critical | warning | info), ``message``,
    ``action`` and the measured ``value``. Rates are per email sent. An empty
    list means nothing to flag (including when nothing was sent).
    """
    if not isinstance(rollup, Mapping):
        raise MetricsError("rollup must be a mapping")
    sent = _nonneg_int(rollup.get("emails_sent", 0), "emails_sent")
    replies = _nonneg_int(rollup.get("replies", 0), "replies")
    bounces = _nonneg_int(rollup.get("bounces", 0), "bounces")
    opt_outs = _nonneg_int(rollup.get("opt_outs", 0), "opt_outs")
    flags: list[dict] = []
    if sent == 0:
        return flags

    bounce_rate = bounces / sent
    if bounce_rate > BOUNCE_RATE_MAX:
        flags.append({
            "code": "bounce_rate_high",
            "severity": "warning",
            "value": bounce_rate,
            "message": f"Bounce rate {bounce_rate:.2%} is above {BOUNCE_RATE_MAX:.0%}.",
            "action": "verify_list_and_check_sending_domain",
        })

    opt_out_rate = opt_outs / sent
    if opt_out_rate > OPT_OUT_RATE_MAX:
        flags.append({
            "code": "opt_out_rate_high",
            "severity": "critical",
            "value": opt_out_rate,
            "message": f"Opt-out rate {opt_out_rate:.2%} is above {OPT_OUT_RATE_MAX:.0%}; pause sending.",
            "action": "pause_sending",
        })

    reply_rate = replies / sent
    if replies == 0 and sent >= ZERO_REPLY_MIN_SENDS:
        flags.append({
            "code": "zero_replies",
            "severity": "warning",
            "value": 0.0,
            "message": f"No replies after {sent} sends; rewrite the offer or change targeting.",
            "action": "rewrite_offer_or_targeting",
        })
    elif sent < BENCHMARK_MIN_SENDS:
        flags.append({
            "code": "reply_rate_sample_too_small",
            "severity": "info",
            "value": reply_rate,
            "message": (f"Only {sent} sends; need {BENCHMARK_MIN_SENDS} before comparing the reply "
                        f"rate with the {REPLY_RATE_BENCHMARK:.2%} benchmark."),
            "action": "keep_collecting",
        })
    elif reply_rate < REPLY_RATE_BENCHMARK:
        flags.append({
            "code": "reply_rate_below_benchmark",
            "severity": "warning",
            "value": reply_rate,
            "message": (f"Reply rate {reply_rate:.2%} is below the {REPLY_RATE_BENCHMARK:.2%} "
                        f"benchmark ({REPLY_RATE_BENCHMARK_SOURCE})."),
            "action": "test_new_subject_and_offer",
        })
    else:
        flags.append({
            "code": "reply_rate_at_or_above_benchmark",
            "severity": "info",
            "value": reply_rate,
            "message": (f"Reply rate {reply_rate:.2%} is at or above the {REPLY_RATE_BENCHMARK:.2%} "
                        f"benchmark ({REPLY_RATE_BENCHMARK_SOURCE})."),
            "action": "none",
        })
    return flags


def should_pause_sending(flags: Iterable[Mapping[str, Any]]) -> bool:
    """True when any flag asks to pause sending."""
    return any(flag.get("action") == "pause_sending" for flag in flags)


def _rate_arg(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MetricsError(f"{name} must be a number between 0 and 1")
    if not 0 <= value <= 1:
        raise MetricsError(f"{name} must be between 0 and 1")
    return float(value)


def _amount_arg(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise MetricsError(f"{name} must be a non-negative number")
    return float(value)


def projection(
    sends_per_week: int | float,
    reply_rate: float,
    reply_to_demo: float,
    demo_to_win: float,
    upfront: int | float,
    monthly: int | float,
) -> dict:
    """Expected weekly outcomes from a send volume and conversion rates.

    Rates are fractions (0.0045 for 0.45%). Results are expected values, not
    promises: ``wins_per_week`` will often be well below 1 at small volumes.
    ``mrr_added_per_week`` is new monthly recurring revenue signed per week.
    """
    sends = _amount_arg(sends_per_week, "sends_per_week")
    r = _rate_arg(reply_rate, "reply_rate")
    d = _rate_arg(reply_to_demo, "reply_to_demo")
    w = _rate_arg(demo_to_win, "demo_to_win")
    up = _amount_arg(upfront, "upfront")
    mo = _amount_arg(monthly, "monthly")
    replies = sends * r
    demos = replies * d
    wins = demos * w
    sends_per_win = (sends / wins) if wins > 0 else None
    return {
        "sends_per_week": sends,
        "replies_per_week": replies,
        "demos_per_week": demos,
        "wins_per_week": wins,
        "upfront_usd_per_week": wins * up,
        "mrr_added_per_week": wins * mo,
        "weeks_per_win": (1 / wins) if wins > 0 else None,
        "sends_per_win": sends_per_win,
    }
