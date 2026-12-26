"""Deal pipeline for the agency revenue workflow: pure, network-free helpers.

What this module does:
- ``advance`` moves a deal through the stages of ``gc_agency_deals``
  (new -> replied -> demo_booked -> proposal_sent -> won, or any open stage
  -> lost with a reason). It returns a new dict and never mutates its input.
- ``booking_reply`` fills the ``{BOOKING_LINK}`` and ``{SENDER_NAME}``
  placeholders of a reply draft made by ``app.reply_triage``. The booking URL
  must be https on an allowlisted scheduling host. The result is a draft
  waiting for the owner's approval; nothing is sent.
- ``proposal_for_deal`` wraps ``app.proposals.build_proposal``. Its optional
  AI Front Desk pilot variant deviates from the live rate card, so it is
  always marked ``requires_owner_pricing_approval=True``.
- ``invoice_lines`` / ``invoice_draft`` price a deal from
  ``app.proposals.PACKAGES`` only, in whole US dollars.
- ``mrr`` / ``pipeline_value`` summarise a list of deals.

What this module does NOT do:
- No network, no database, no email, no payment. It creates no hosted
  checkout and never handles card data: ``invoice_draft`` always returns
  ``checkout_url=''``. Creating a hosted checkout is a separate step the owner
  approves, done through an adapter that implements
  ``app.commerce_provider.CommerceProvider`` (after
  ``require_capability(provider, "hosted_checkout")``), and payment is recorded
  only from a verified provider event.
- It invents no prices. The only number not on the published rate card is the
  pilot's $0 setup, and that path is flagged for owner pricing approval.
- It is not wired to any API route or store yet.
"""
from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlsplit

from app.proposals import PACKAGES, build_proposal
from app.reply_triage import BOOKING_LINK_PLACEHOLDER

STAGES = ("new", "replied", "demo_booked", "proposal_sent", "won", "lost")
TERMINAL_STAGES = frozenset({"won", "lost"})
OPEN_STAGES = ("new", "replied", "demo_booked", "proposal_sent")

# Forward path; "lost" is reachable from any open stage (with a reason).
_NEXT = {"new": "replied", "replied": "demo_booked",
         "demo_booked": "proposal_sent", "proposal_sent": "won"}

STAGE_PROBABILITY = {
    "new": Decimal("0"),
    "replied": Decimal("0.1"),
    "demo_booked": Decimal("0.3"),
    "proposal_sent": Decimal("0.5"),
}

BOOKING_HOSTS = frozenset({"calendar.google.com", "calendar.app.google",
                           "cal.com", "calendly.com"})
SENDER_NAME_PLACEHOLDER = "{SENDER_NAME}"
OWNER_EDIT_MARKER = "[Owner: answer their question here before sending.]"
MAX_LOST_REASON = 500
MAX_SENDER_NAME = 80
MAX_URL = 2048

FRONT_DESK = "AI Front Desk"
WEBSITE = "AI Website"
PILOT_LABEL = "PILOT OFFER (not on the published rate card)"
PILOT_SETUP_USD = 0  # the one deviation from the rate card; needs owner approval
CHECKOUT_NOTE = ("No checkout created. Creating a hosted checkout is a separate, "
                 "owner-approved step through the commerce provider; card details are "
                 "never collected here or by email.")


class DealError(ValueError):
    """A deal, transition, URL or price request this module refuses."""


# --- stage machine -----------------------------------------------------------

def _timestamp(at) -> str:
    if isinstance(at, datetime):
        moment = at
    elif isinstance(at, str) and at.strip():
        try:
            moment = datetime.fromisoformat(at.strip())
        except ValueError as exc:
            raise DealError(f"invalid timestamp: {at!r}") from exc
    else:
        raise DealError("at must be a timezone-aware datetime or ISO 8601 string")
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise DealError("at must include a timezone offset")
    return moment.isoformat()


def _stage(deal: dict) -> str:
    if not isinstance(deal, dict):
        raise DealError("deal must be a dict")
    stage = deal.get("stage", "new")
    if stage not in STAGES:
        raise DealError(f"unknown deal stage: {stage!r}")
    return stage


def allowed_transitions(stage: str) -> tuple[str, ...]:
    """Stages reachable in one step from ``stage``."""
    if stage not in STAGES:
        raise DealError(f"unknown deal stage: {stage!r}")
    if stage in TERMINAL_STAGES:
        return ()
    return (_NEXT[stage], "lost")


def advance(deal: dict, to_stage: str, *, at, lost_reason: str = "") -> dict:
    """Return a copy of ``deal`` moved to ``to_stage``, or raise ``DealError``.

    Sets ``updated_at``; ``booked_at`` on demo_booked; ``won_at`` on won
    (the table requires it); ``lost_reason`` on lost (required, non-empty).
    Appends ``{"from", "to", "at"}`` to a copied ``history`` list.
    """
    current = _stage(deal)
    if to_stage not in STAGES:
        raise DealError(f"unknown target stage: {to_stage!r}")
    if current in TERMINAL_STAGES:
        raise DealError(f"deal is {current}; {current} is terminal")
    if to_stage not in allowed_transitions(current):
        raise DealError(f"cannot move a deal from {current} to {to_stage}")
    reason = (lost_reason or "").strip()
    if to_stage == "lost":
        if not reason:
            raise DealError("moving a deal to lost requires lost_reason")
        if len(reason) > MAX_LOST_REASON:
            raise DealError(f"lost_reason is longer than {MAX_LOST_REASON} characters")
    elif reason:
        raise DealError("lost_reason is only accepted when moving to lost")

    stamp = _timestamp(at)
    moved = dict(deal)
    moved["stage"] = to_stage
    moved["updated_at"] = stamp
    if to_stage == "demo_booked":
        moved["booked_at"] = stamp
    elif to_stage == "won":
        moved["won_at"] = stamp
    elif to_stage == "lost":
        moved["lost_reason"] = reason
    moved["history"] = list(deal.get("history") or []) + [
        {"from": current, "to": to_stage, "at": stamp}]
    return moved


# --- booking reply -----------------------------------------------------------

def validate_booking_url(url: str) -> str:
    """Return ``url`` if it is https on an allowlisted host, else raise."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL:
        raise DealError("booking_url must be a non-empty string")
    if url != url.strip() or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127
                                 for ch in url):
        raise DealError("booking_url must not contain whitespace or control characters")
    if any(ch in url for ch in "\\{}<>\"'"):
        raise DealError("booking_url contains characters that are not allowed")
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise DealError("booking_url must use https")
    if "@" in parts.netloc:
        raise DealError("booking_url must not contain user info")
    try:
        port = parts.port
    except ValueError as exc:
        raise DealError("booking_url has an invalid port") from exc
    if port not in (None, 443):
        raise DealError("booking_url must use the default https port")
    host = (parts.hostname or "").lower()
    if host not in BOOKING_HOSTS:
        raise DealError(f"booking_url host is not allowlisted: {host or '(none)'}")
    return url


def _validate_sender_name(name: str) -> str:
    if not isinstance(name, str):
        raise DealError("sender_name must be a string")
    clean = name.strip()
    if not clean or len(clean) > MAX_SENDER_NAME:
        raise DealError(f"sender_name must be 1-{MAX_SENDER_NAME} characters")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in clean) or "{" in clean or "}" in clean:
        raise DealError("sender_name must be one line without braces")
    return clean


def booking_reply(triage_result: dict, booking_url: str, sender_name: str) -> dict:
    """Fill the reply draft from ``reply_triage.classify_reply`` for owner review.

    Only ``interested`` and ``question`` results carry a draft. Nothing is
    sent; the returned status is ``awaiting_owner_approval``.
    """
    if not isinstance(triage_result, dict):
        raise DealError("triage_result must be a dict")
    label = triage_result.get("label")
    if label not in ("interested", "question"):
        raise DealError(f"no reply draft for triage label {label!r}")
    drafts = [a.get("suggested_reply") for a in triage_result.get("actions", [])
              if a.get("type") == "create_item" and a.get("kind") == "reply_draft_needed"]
    if len(drafts) != 1 or not isinstance(drafts[0], str):
        raise DealError("triage_result has no single reply draft")
    template = drafts[0]
    if BOOKING_LINK_PLACEHOLDER not in template or SENDER_NAME_PLACEHOLDER not in template:
        raise DealError("reply draft is missing its placeholders")
    url = validate_booking_url(booking_url)
    name = _validate_sender_name(sender_name)
    draft = (template.replace(BOOKING_LINK_PLACEHOLDER, url)
                     .replace(SENDER_NAME_PLACEHOLDER, name))
    return {
        "label": label,
        "draft": draft,
        "booking_url": url,
        "sender_name": name,
        "needs_owner_edit": OWNER_EDIT_MARKER in draft,
        "status": "awaiting_owner_approval",
        "requires_owner_approval": True,
        "sends_anything": False,
    }


# --- proposals ---------------------------------------------------------------

def _package(deal: dict) -> str:
    package = deal.get("package") or ""
    if package not in PACKAGES:
        raise DealError(f"deal package is not on the rate card: {package!r}")
    return package


def proposal_for_deal(deal: dict, lead: dict, audit: dict | None = None,
                      pilot: bool = False) -> dict:
    """Build a proposal draft for an open deal from the live rate card.

    ``pilot=True`` is only defined for AI Front Desk: $0 setup, first month
    $149, cancel anytime. It is labelled as a pilot and always carries
    ``requires_owner_pricing_approval=True``.
    """
    stage = _stage(deal)
    if stage in TERMINAL_STAGES:
        raise DealError(f"deal is {stage}; no proposal for a closed deal")
    package = _package(deal)
    if pilot and package != FRONT_DESK:
        raise DealError("a pilot variant exists only for AI Front Desk")
    base = build_proposal({**(lead or {}), "service": package}, audit)
    if base["package"] != package:  # build_proposal falls back silently; refuse
        raise DealError("proposal package mismatch")
    result = {
        **base,
        "deal_id": deal.get("id"),
        "pilot": False,
        "requires_owner_pricing_approval": False,
        "status": "draft",
        "sends_anything": False,
    }
    if not pilot:
        return result

    pkg = PACKAGES[FRONT_DESK]
    name = (lead or {}).get("name", "your business")
    pilot_price = (f"Pilot price: ${PILOT_SETUP_USD} setup (standard setup is "
                   f"${pkg['upfront_usd']}), first month ${pkg['monthly_usd']}, then "
                   f"${pkg['monthly_usd']}/month. Cancel anytime. No other charges.")
    lines = base["body"].split("\n")
    lines[0] = f"{PILOT_LABEL}: Pilot proposal for {name} — {FRONT_DESK}"
    priced = [pilot_price if line.startswith("Price:") else line for line in lines]
    if priced == lines:
        raise DealError("could not locate the price line in the proposal")
    result.update({
        "pilot": True,
        "label": PILOT_LABEL,
        "total_upfront_usd": PILOT_SETUP_USD,
        "standard_upfront_usd": pkg["upfront_usd"],
        "first_month_usd": pkg["monthly_usd"],
        "monthly_usd": pkg["monthly_usd"],
        "cancel_anytime": True,
        "requires_owner_pricing_approval": True,
        "body": "\n".join(priced),
    })
    return result


# --- invoices ----------------------------------------------------------------

def invoice_lines(deal: dict, pilot: bool = False) -> dict:
    """Line items and total in whole USD for a deal, from the rate card only.

    AI Front Desk: setup + first month. AI Website: one-time build, plus the
    first month of the optional care plan only when ``deal['care_plan']`` is
    true. Property Video Walkthroughs: one walkthrough.
    """
    package = _package(deal)
    pkg = PACKAGES[package]
    care = bool(deal.get("care_plan"))
    if pilot and package != FRONT_DESK:
        raise DealError("a pilot variant exists only for AI Front Desk")
    if care and not pkg["optional_care_monthly_usd"]:
        raise DealError(f"{package} has no care plan on the rate card")

    lines: list[dict] = []
    if package == FRONT_DESK:
        if pilot:
            lines.append({"description": f"{FRONT_DESK} setup ({PILOT_LABEL})",
                          "kind": "setup", "amount_usd": PILOT_SETUP_USD})
        else:
            lines.append({"description": f"{FRONT_DESK} setup",
                          "kind": "setup", "amount_usd": pkg["upfront_usd"]})
        lines.append({"description": f"{FRONT_DESK} first month",
                      "kind": "first_month", "amount_usd": pkg["monthly_usd"]})
    else:
        lines.append({"description": f"{package} (one-time)",
                      "kind": "one_time", "amount_usd": pkg["upfront_usd"]})
        if care:
            lines.append({"description": f"{package} care plan, first month",
                          "kind": "care_first_month",
                          "amount_usd": pkg["optional_care_monthly_usd"]})
    return {
        "package": package,
        "currency": "USD",
        "lines": lines,
        "total_usd": sum(line["amount_usd"] for line in lines),
        "pilot": bool(pilot),
        "requires_owner_pricing_approval": bool(pilot),
    }


def invoice_draft(deal: dict, *, pilot: bool = False) -> dict:
    """A ``gc_agency_invoices``-shaped draft for a won deal. Creates no checkout.

    ``checkout_url`` is always ``''`` here. A hosted checkout is created later,
    only on the owner's approval, by a ``CommerceProvider`` adapter.
    """
    stage = _stage(deal)
    if stage != "won":
        raise DealError(f"invoice drafts are only made for won deals, not {stage}")
    priced = invoice_lines(deal, pilot=pilot)
    return {
        "deal_id": deal.get("id"),
        "package": priced["package"],
        "currency": "USD",
        "amount_usd": priced["total_usd"],
        "lines": priced["lines"],
        "status": "draft",
        "checkout_url": "",
        "provider": "",
        "provider_ref": "",
        "pilot": priced["pilot"],
        "requires_owner_pricing_approval": priced["requires_owner_pricing_approval"],
        "creates_checkout": False,
        "charges_anything": False,
        "next_step": CHECKOUT_NOTE,
    }


# --- summaries ---------------------------------------------------------------

def _monthly_and_upfront(deal: dict) -> tuple[int, int]:
    """Rate-card recurring and one-time value of a deal (standard pricing)."""
    package = _package(deal)
    pkg = PACKAGES[package]
    monthly = pkg["monthly_usd"]
    if deal.get("care_plan"):
        if not pkg["optional_care_monthly_usd"]:
            raise DealError(f"{package} has no care plan on the rate card")
        monthly += pkg["optional_care_monthly_usd"]
    return monthly, pkg["upfront_usd"]


def mrr(deals) -> dict:
    """Monthly recurring revenue of won deals, from the rate card.

    Deals whose package or care flag cannot be priced are listed in
    ``unpriced_deal_ids`` and count as $0 rather than being guessed.
    """
    total = 0
    won = 0
    by_package: dict[str, int] = {}
    unpriced = []
    for deal in deals:
        if _stage(deal) != "won":
            continue
        won += 1
        try:
            monthly, _ = _monthly_and_upfront(deal)
        except DealError:
            unpriced.append(deal.get("id"))
            continue
        total += monthly
        package = deal["package"]
        by_package[package] = by_package.get(package, 0) + monthly
    return {"mrr_usd": total, "won_deals": won, "by_package": by_package,
            "unpriced_deal_ids": unpriced}


def _usd(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def pipeline_value(deals) -> dict:
    """Open deals weighted by stage probability (replied .1, demo_booked .3,
    proposal_sent .5, new 0). Won and lost deals are excluded.

    ``weighted_upfront_usd`` and ``weighted_mrr_usd`` use standard rate-card
    pricing; ``weighted_first_invoice_usd`` is upfront plus first month.
    """
    upfront = Decimal(0)
    monthly = Decimal(0)
    by_stage = {stage: {"deals": 0, "weighted_first_invoice_usd": 0.0}
                for stage in OPEN_STAGES}
    stage_totals = {stage: Decimal(0) for stage in OPEN_STAGES}
    unpriced = []
    open_deals = 0
    for deal in deals:
        stage = _stage(deal)
        if stage in TERMINAL_STAGES:
            continue
        open_deals += 1
        by_stage[stage]["deals"] += 1
        try:
            month, once = _monthly_and_upfront(deal)
        except DealError:
            unpriced.append(deal.get("id"))
            continue
        p = STAGE_PROBABILITY[stage]
        upfront += p * once
        monthly += p * month
        stage_totals[stage] += p * (once + month)
    for stage in OPEN_STAGES:
        by_stage[stage]["weighted_first_invoice_usd"] = _usd(stage_totals[stage])
    return {
        "open_deals": open_deals,
        "weighted_upfront_usd": _usd(upfront),
        "weighted_mrr_usd": _usd(monthly),
        "weighted_first_invoice_usd": _usd(upfront + monthly),
        "stage_probability": {k: float(v) for k, v in STAGE_PROBABILITY.items()},
        "by_stage": by_stage,
        "unpriced_deal_ids": unpriced,
    }
