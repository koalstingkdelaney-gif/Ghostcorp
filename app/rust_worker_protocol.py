"""Strict JSON boundary for the Rust worker protocol.

This mirrors the fields returned by AgentRuntime.claim. It validates and
serializes a leased task; it does not claim tasks, execute work, or authorize
a worker. Lease tokens are secrets and must never be logged.
"""
import json

MAX_PAYLOAD_BYTES = 64 * 1024
MAX_TASK_KEY_BYTES = 128
MAX_SLUG_BYTES = 64
ALLOWED_FIELDS = {
    "task_id", "task_key", "division", "task_type", "payload",
    "lease_token", "lease_expires_at", "attempt", "max_attempts",
}


def _valid_slug(value: str, limit: int) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value.encode("utf-8")) <= limit
        and all(c.isascii() and (c.islower() or c.isdigit() or c in "-_") for c in value)
    )


def validate_worker_task(task: dict) -> dict:
    if not isinstance(task, dict) or set(task) != ALLOWED_FIELDS:
        raise ValueError("worker task fields do not match protocol version 1")
    if isinstance(task["task_id"], bool) or not isinstance(task["task_id"], int) or task["task_id"] <= 0:
        raise ValueError("task_id must be a positive integer")
    key = task["task_key"]
    if not isinstance(key, str) or not key.strip() or len(key.encode("utf-8")) > MAX_TASK_KEY_BYTES:
        raise ValueError("task_key is empty or too long")
    if not _valid_slug(task["division"], MAX_SLUG_BYTES):
        raise ValueError("division slug is invalid")
    if not _valid_slug(task["task_type"], MAX_SLUG_BYTES):
        raise ValueError("task_type is invalid")
    token = task["lease_token"]
    if not isinstance(token, str) or not 32 <= len(token) <= 256:
        raise ValueError("lease token length is invalid")
    expiry = task["lease_expires_at"]
    if isinstance(expiry, bool) or not isinstance(expiry, int) or expiry <= 0:
        raise ValueError("lease expiry is invalid")
    attempt, maximum = task["attempt"], task["max_attempts"]
    if (
        isinstance(attempt, bool) or not isinstance(attempt, int)
        or isinstance(maximum, bool) or not isinstance(maximum, int)
        or maximum < 1 or maximum > 20 or attempt < 1 or attempt > maximum
    ):
        raise ValueError("attempt counters are invalid")
    try:
        encoded_payload = json.dumps(task["payload"], separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("payload must be JSON serializable") from exc
    if len(encoded_payload) > MAX_PAYLOAD_BYTES:
        raise ValueError("payload exceeds configured size limit")
    return dict(task)


def encode_worker_task(task: dict) -> bytes:
    validated = validate_worker_task(task)
    return json.dumps(validated, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
