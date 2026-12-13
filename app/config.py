"""Configuration from environment. No secrets in code or Git.

Defaults enforce the brief's hard rules: $0 paid spend before revenue,
outbound calling/SMS disabled, payments disabled until the owner finishes
provider onboarding in the provider's own dashboard.
"""
import math
import os
from dataclasses import dataclass


def _flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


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


def load_settings() -> Settings:
    """Load and validate safety-critical runtime settings without exposing secrets."""
    try:
        spend_cap = float(os.environ.get("AGENCY_SPEND_CAP_USD", "0"))
    except (TypeError, ValueError) as exc:
        raise ValueError("AGENCY_SPEND_CAP_USD must be a finite non-negative number") from exc
    if not math.isfinite(spend_cap) or spend_cap < 0:
        raise ValueError("AGENCY_SPEND_CAP_USD must be a finite non-negative number")

    payments_mode = os.environ.get("PAYMENTS_MODE", "disabled").strip().lower()
    if payments_mode not in {"disabled", "test", "live"}:
        raise ValueError("PAYMENTS_MODE must be disabled, test, or live")

    settings = Settings(
        db_path=os.environ.get("AGENCY_DB_PATH", "data/agency.db"),
        spend_cap_usd=spend_cap,
        paused=_flag("AGENCY_PAUSED"),
        payments_mode=payments_mode,
        calling_enabled=_flag("CALLING_ENABLED"),
        sms_enabled=_flag("SMS_ENABLED"),
        existing_leads_path=os.environ.get("EXISTING_LEADS_PATH", ""),
        existing_optouts_path=os.environ.get("EXISTING_OPTOUTS_PATH", ""),
        supabase_url=os.environ.get("SUPABASE_URL", ""),
        supabase_service_role_key=os.environ.get("SUPABASE_SERVICE_ROLE_KEY", ""),
    )

    if os.environ.get("GHOSTCORP_ENV", "development").strip().lower() == "production":
        required = (
            "OWNER_GITHUB_LOGIN",
            "OWNER_SESSION_SECRET",
            "GITHUB_OAUTH_CLIENT_ID",
            "GITHUB_OAUTH_CLIENT_SECRET",
            "GITHUB_OAUTH_REDIRECT_URI",
            "GHOSTCORP_SITE_ORIGIN",
        )
        missing = [name for name in required if not os.environ.get(name, "").strip()]
        if missing:
            raise ValueError("production configuration missing required owner-auth settings: " + ", ".join(missing))
        if not os.path.isabs(settings.db_path):
            raise ValueError("production AGENCY_DB_PATH must be an absolute persistent-volume path")
    return settings
