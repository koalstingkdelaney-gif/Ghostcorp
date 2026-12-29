"""Policy primitives for Jarvis's visible, owner-supervised browser operator.

This module does not launch a browser. It validates targets and classifies
browser actions so a future isolated browser worker can fail closed.
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

_CONTROL = re.compile(r"[\x00-\x20\x7f]")

OWNER_ONLY_ACTIONS = frozenset({
    "payment", "purchase", "checkout", "publish", "send_message",
    "send_email", "change_permissions", "invite_user", "delete_data",
    "accept_terms", "enable_billing", "change_payout", "submit_legal",
})
OWNER_HANDOFF_ONLY_ACTIONS = frozenset({
    "enter_password", "enter_mfa", "complete_captcha", "recovery_flow",
})
AGENT_SAFE_ACTIONS = frozenset({
    "observe", "read_page", "click", "navigate", "scroll", "select",
    "fill_non_secret", "download_public",
})


class BrowserPolicyError(ValueError):
    """A browser action violates the owner-supervised browser policy."""


def validate_browser_url(value: str) -> str:
    """Accept only public HTTPS destinations; reject credentials and local hosts."""
    if not isinstance(value, str) or not value or len(value) > 2048 or _CONTROL.search(value):
        raise BrowserPolicyError("browser URL is invalid")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise BrowserPolicyError("browser URL is malformed") from exc
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise BrowserPolicyError("browser navigation requires an absolute HTTPS URL")
    if parsed.username or parsed.password or port not in (None, 443):
        raise BrowserPolicyError("browser URL must not contain credentials or a custom port")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".lan",
                                              ".internal", ".home.arpa")) or "." not in host:
        raise BrowserPolicyError("browser URL must identify a public host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise BrowserPolicyError("browser URL must identify a public host")
    return value


def domain_matches(host: str, approved_domains: list[str]) -> bool:
    host = host.rstrip(".").lower()
    for domain in approved_domains:
        domain = str(domain).rstrip(".").lower()
        if domain and (host == domain or host.endswith("." + domain)):
            return True
    return False


def authorize_browser_action(action: str, *, mode: str,
                             owner_approved: bool = False) -> dict:
    """Return a deterministic policy decision for one browser action."""
    action = str(action or "").strip().lower()
    if mode not in {"OWNER_HANDOFF", "AGENT_CONTROL", "PAUSED", "CLOSED"}:
        raise BrowserPolicyError("unknown browser session mode")
    if mode in {"PAUSED", "CLOSED"}:
        return {"allowed": False, "reason": "session is not active", "approval_required": False}
    if action in OWNER_HANDOFF_ONLY_ACTIONS:
        return {
            "allowed": mode == "OWNER_HANDOFF",
            "reason": "owner must enter verification material directly in the browser",
            "approval_required": False,
        }
    if action in OWNER_ONLY_ACTIONS:
        return {
            "allowed": bool(owner_approved),
            "reason": "explicit owner approval is required for consequential actions",
            "approval_required": not bool(owner_approved),
        }
    if action in AGENT_SAFE_ACTIONS:
        return {
            "allowed": mode == "AGENT_CONTROL",
            "reason": "owner handoff prevents agent input while the owner is signing in",
            "approval_required": False,
        }
    return {"allowed": False, "reason": "action is not in the browser allowlist",
            "approval_required": False}
