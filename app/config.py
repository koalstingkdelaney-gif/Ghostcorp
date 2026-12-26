"""Configuration from environment. No secrets in code or Git.

Defaults enforce the brief's hard rules: $0 paid spend before revenue,
outbound calling/SMS disabled, payments disabled until the owner finishes
provider onboarding in the provider's own dashboard.
"""
import os
from dataclasses import dataclass


def _flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


OUTREACH_DAILY_CAP_DEFAULT = 25
OUTREACH_DAILY_CAP_MAX = 50


def _daily_cap() -> int:
    """GHOSTCORP_OUTREACH_DAILY_CAP: drafts queued per day, 1..50 (default 25).
    A cap limits how many drafts are QUEUED for owner review; nothing sends."""
    raw = os.environ.get("GHOSTCORP_OUTREACH_DAILY_CAP", "").strip()
    try:
        value = int(raw) if raw else OUTREACH_DAILY_CAP_DEFAULT
    except ValueError:
        value = OUTREACH_DAILY_CAP_DEFAULT
    return max(1, min(value, OUTREACH_DAILY_CAP_MAX))


def _revenue_backend() -> str:
    """REVENUE_STORE_BACKEND: sqlite|supabase; defaults to AGENCY_STORE_BACKEND."""
    raw = os.environ.get("REVENUE_STORE_BACKEND", "").strip().lower()
    return raw or os.environ.get("AGENCY_STORE_BACKEND", "sqlite").strip().lower()


@dataclass
class Settings:
    db_path: str = os.environ.get("AGENCY_DB_PATH", "data/agency.db")
    spend_cap_usd: float = float(os.environ.get("AGENCY_SPEND_CAP_USD", "0"))
    paused: bool = _flag("AGENCY_PAUSED")
    payments_mode: str = os.environ.get("PAYMENTS_MODE", "disabled")  # disabled|test|live
    calling_enabled: bool = _flag("CALLING_ENABLED")
    sms_enabled: bool = _flag("SMS_ENABLED")
    existing_leads_path: str = os.environ.get("EXISTING_LEADS_PATH", "")
    existing_optouts_path: str = os.environ.get("EXISTING_OPTOUTS_PATH", "")
    supabase_url: str = os.environ.get("SUPABASE_URL", "")
    supabase_service_role_key: str = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    agency_store_backend: str = os.environ.get("AGENCY_STORE_BACKEND", "sqlite")
    # Revenue pipeline. None of these enable sending: there is no sender in
    # this service. Sender details only fill the compliance footer of DRAFTS.
    revenue_store_backend: str = "sqlite"
    sender_business_name: str = ""
    sender_postal_address: str = ""
    booking_url: str = ""
    outreach_daily_cap: int = OUTREACH_DAILY_CAP_DEFAULT
    # GHOSTCORP_PIPELINE_STATE_BACKEND: sqlite (default) | supabase. Supabase
    # needs migration 20261226200000 applied first; see REVENUE-PIPELINE-RUNBOOK.
    pipeline_state_backend: str = "sqlite"


def load_settings() -> Settings:
    return Settings(
        db_path=os.environ.get("AGENCY_DB_PATH", "data/agency.db"),
        spend_cap_usd=float(os.environ.get("AGENCY_SPEND_CAP_USD", "0")),
        paused=_flag("AGENCY_PAUSED"),
        payments_mode=os.environ.get("PAYMENTS_MODE", "disabled"),
        calling_enabled=_flag("CALLING_ENABLED"),
        sms_enabled=_flag("SMS_ENABLED"),
        existing_leads_path=os.environ.get("EXISTING_LEADS_PATH", ""),
        existing_optouts_path=os.environ.get("EXISTING_OPTOUTS_PATH", ""),
        supabase_url=os.environ.get("SUPABASE_URL", ""),
        supabase_service_role_key=os.environ.get("SUPABASE_SERVICE_ROLE_KEY", ""),
        agency_store_backend=os.environ.get("AGENCY_STORE_BACKEND", "sqlite"),
        revenue_store_backend=_revenue_backend(),
        sender_business_name=os.environ.get("GHOSTCORP_SENDER_BUSINESS_NAME", "").strip(),
        sender_postal_address=os.environ.get("GHOSTCORP_SENDER_POSTAL_ADDRESS", "").strip(),
        booking_url=os.environ.get("GHOSTCORP_BOOKING_URL", "").strip(),
        outreach_daily_cap=_daily_cap(),
        pipeline_state_backend=os.environ.get("GHOSTCORP_PIPELINE_STATE_BACKEND",
                                              "sqlite").strip().lower() or "sqlite",
    )
