"""Small opt-in telemetry client for GhostCorp-published Python tools.

Telemetry is disabled unless GHOSTCORP_TELEMETRY_ENABLED=true and both
GHOSTCORP_TELEMETRY_URL and GHOSTCORP_TOOL_TOKEN are configured. Events contain
operational metadata only; never pass prompts, files, secrets, or command output.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any

EVENTS = {
    "tool.installed", "tool.uninstalled", "tool.run.started",
    "tool.run.completed", "tool.run.failed", "tool.run.cancelled",
    "tool.heartbeat",
}


def emit(event_type: str, *, tool_id: str, tool_version: str,
         installation_id: str, origin: str = "external_user",
         run_id: str | None = None, duration_ms: int | None = None,
         platform: str | None = None, timeout: float = 2.0) -> bool:
    """Send one metadata-only event. Returns True only after HTTP acknowledgement."""
    if event_type not in EVENTS:
        raise ValueError("unsupported telemetry event")
    if origin not in {"owner", "external_user", "agent", "system"}:
        raise ValueError("unsupported origin")
    if os.getenv("GHOSTCORP_TELEMETRY_ENABLED", "").lower() != "true":
        return False
    endpoint = os.getenv("GHOSTCORP_TELEMETRY_URL", "").strip()
    token = os.getenv("GHOSTCORP_TOOL_TOKEN", "").strip()
    if not endpoint.startswith("https://") or not token:
        return False

    event: dict[str, Any] = {
        "schema_version": 1,
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "tool_id": tool_id[:120],
        "tool_version": tool_version[:80],
        "installation_id": installation_id[:120],
        "origin": origin,
        "status": "emitted",
    }
    if run_id:
        event["run_id"] = run_id[:120]
    if duration_ms is not None:
        event["duration_ms"] = max(0, min(int(duration_ms), 86_400_000))
    if platform:
        event["platform"] = platform[:80]

    body = json.dumps(event, separators=(",", ":"), sort_keys=True).encode()
    timestamp = str(int(time.time()))
    signature = hmac.new(token.encode(), timestamp.encode() + b"." + body,
                         hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/api/telemetry/events",
        data=body, method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token,
            "X-GhostCorp-Timestamp": timestamp,
            "X-GhostCorp-Signature": signature,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=max(0.2, min(timeout, 5.0))) as response:
            return 200 <= response.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        return False
