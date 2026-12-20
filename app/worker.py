"""One-task-at-a-time worker for the GhostCorp durable queue.

The worker can only process explicitly approved internal drafting/research task
types through the loopback-only model gateway. It cannot execute tools, code,
payments, communications, deployments, or arbitrary actions.
"""
from __future__ import annotations

import json
import ssl
from urllib.parse import urlsplit, urlunsplit

import httpx

from .model_gateway import LocalModelGateway, ModelPolicyError


MAX_RESPONSE_BYTES = 1_000_000


def validate_api_base(value: str) -> str:
    """Validate at the shared worker boundary, including the one-shot entry point."""
    try:
        if not isinstance(value, str) or any(ord(c) < 33 or ord(c) == 127 for c in value) or "\\" in value:
            raise ValueError()
        parsed = urlsplit(value)
        port = parsed.port  # raises on malformed or out-of-range ports
        local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if (not parsed.hostname or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or (port is not None and not 1 <= port <= 65535)
                or not (parsed.scheme == "https" or (parsed.scheme == "http" and local))):
            raise ValueError()
        # Only the HTTP loopback exception may use localhost; avoid hosts-file overrides.
        netloc = parsed.netloc
        if parsed.scheme == "http" and parsed.hostname == "localhost":
            netloc = "127.0.0.1" + (f":{port}" if port is not None else "")
        return urlunsplit((parsed.scheme, netloc, parsed.path.rstrip("/"), "", ""))
    except (ValueError, TypeError) as exc:
        raise ValueError("worker API base must be HTTPS or loopback HTTP without credentials, query or fragment") from exc


def _request_json(url: str, token: str, method: str = "GET", body: dict | None = None,
                  *, transport=None):
    """Send credentials only to the configured endpoint; reject redirects and oversized data."""
    try:
        with httpx.Client(timeout=httpx.Timeout(20), verify=ssl.create_default_context(),
                          trust_env=False, follow_redirects=False, transport=transport) as client:
            with client.stream(method, url, json=body, headers={
                "Authorization": "Bearer " + token,
                "Accept": "application/json", "Accept-Encoding": "identity",
            }) as response:
                if not 200 <= response.status_code < 300:
                    raise RuntimeError("worker API request failed")
                if response.headers.get("content-encoding", "identity").strip().lower() != "identity":
                    raise RuntimeError("worker API returned unsupported encoding")
                raw = bytearray()
                for chunk in response.iter_raw():
                    if len(raw) + len(chunk) > MAX_RESPONSE_BYTES:
                        raise RuntimeError("worker API response too large")
                    raw.extend(chunk)
        result = json.loads(raw) if raw else {}
        if not isinstance(result, dict):
            raise RuntimeError("worker API returned an invalid response")
        return result
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError("worker API request or response failed") from exc


def run_once(api_base: str, machine_token: str, gateway: LocalModelGateway, *, transport=None) -> dict:
    """Claim and process at most one task; safe to call from a scheduled runner."""
    if not machine_token:
        raise ValueError("machine token is required")
    base = validate_api_base(api_base)
    task = _request_json(base + "/api/runtime/claim", machine_token, "POST", transport=transport)
    if task.get("outcome") == "no_matching_task":
        return {"outcome": "idle"}
    task_id = task.get("task_id")
    lease = task.get("lease_token")
    payload = task.get("payload") or {}
    if type(task_id) is not int or task_id <= 0 or not isinstance(lease, str) or not 1 <= len(lease) <= 256:
        raise RuntimeError("queue returned an invalid task lease")

    task_type = task.get("task_type", "")
    privacy = payload.get("privacy_class", "") if isinstance(payload, dict) else ""
    prompt = payload.get("prompt", "") if isinstance(payload, dict) else ""
    try:
        if not isinstance(privacy, str) or privacy not in {"public", "internal"}:
            raise ModelPolicyError("task requires an explicit eligible privacy classification")
        generated = gateway.generate(
            task_type=task_type,
            privacy_class=privacy,
            prompt=prompt,
            max_output_tokens=payload.get("max_output_tokens", 512) if isinstance(payload, dict) else 512,
        )
        result = {
            "execution_status": "completed",
            "provider": generated["provider"],
            "model": generated["model"],
            "content": generated["content"],
            "paid_api_spend_usd": 0,
            "tools_executed": False,
        }
    except ModelPolicyError as exc:
        # Preserve the task result and make policy blocks visible to operators.
        result = {
            "execution_status": "blocked_by_policy",
            "reason": str(exc)[:300],
            "paid_api_spend_usd": 0,
            "tools_executed": False,
        }

    completed = _request_json(
        base + f"/api/runtime/tasks/{task_id}/complete",
        machine_token, "POST",
        {"lease_token": lease, "result": result}, transport=transport,
    )
    return {"outcome": completed.get("outcome", "unknown"),
            "task_id": task_id, "execution_status": result["execution_status"]}
