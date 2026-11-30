"""Pure, fail-closed SQLite-to-Supabase row planning helpers.

These functions transform individual source rows for a future dry-run/import
workflow. They perform no database or network I/O and never migrate credentials.
"""
from __future__ import annotations

import json
import re
from typing import Any

MAX_TASK_JSON_BYTES = 65_536
MAX_AUDIT_DETAIL_CHARS = 4_000
LIFECYCLE_STATES = {
    "INITIALIZING", "WORKING", "SLEEPING", "DREAMING", "WAKING", "PAUSED"
}


class MigrationMappingError(ValueError):
    """Raised when a source row cannot be mapped without guessing."""


def _required_text(row: dict, key: str, maximum: int) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise MigrationMappingError(f"invalid {key}")
    return value.strip()


def _source_status(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MigrationMappingError("missing source status")
    return value.strip()


def _json_value(value: Any, field: str, *, allow_empty: bool = False) -> Any:
    if value in (None, "") and allow_empty:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise MigrationMappingError(f"{field} is not valid JSON") from exc
    try:
        encoded = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise MigrationMappingError(f"{field} is not JSON serializable") from exc
    if len(encoded.encode("utf-8")) > MAX_TASK_JSON_BYTES:
        raise MigrationMappingError(f"{field} exceeds the 64 KiB migration limit")
    return value


def plan_division(row: dict) -> dict:
    """Map one SQLite division, retaining its original status for review."""
    slug = _required_text(row, "slug", 40)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,38}[a-z0-9]", slug):
        raise MigrationMappingError("invalid division slug")
    source_status = _source_status(row.get("status"))
    status_map = {
        "ACTIVE": "active",
        "PAUSED": "paused",
        "ARCHIVED": "archived",
        # Provisioned is not proof of operational readiness; fail safe.
        "PROVISIONED": "paused",
    }
    if source_status.upper() not in status_map:
        raise MigrationMappingError("unmapped division status")
    display_name = _required_text(row, "display_name", 100)
    purpose = row.get("purpose", "")
    if not isinstance(purpose, str):
        raise MigrationMappingError("invalid division purpose")
    return {
        "slug": slug,
        "display_name": display_name,
        "purpose": purpose[:2000],
        "status": status_map[source_status.upper()],
        "source_status": source_status,
        "created_at": row.get("created_at"),
    }


def plan_agent(row: dict, lifecycle: dict | None = None) -> dict:
    """Map identity metadata only; intentionally excludes token_hash."""
    machine_id = _required_text(row, "machine_id", 80)
    division_slug = _required_text(row, "division_slug", 40)
    role = _required_text(row, "role", 60)
    source_status = _source_status(row.get("status"))
    status_map = {
        "PROVISIONED": "provisioned",
        "ACTIVE": "active",
        "PAUSED": "paused",
        "REVOKED": "revoked",
    }
    if source_status.upper() not in status_map:
        raise MigrationMappingError("unmapped agent status")
    lifecycle = lifecycle or {}
    mode = lifecycle.get("mode", "INITIALIZING")
    if mode not in LIFECYCLE_STATES:
        raise MigrationMappingError("unmapped lifecycle state")
    cycle = lifecycle.get("cycle", 0)
    if not isinstance(cycle, int) or isinstance(cycle, bool) or cycle < 0:
        raise MigrationMappingError("invalid lifecycle cycle")
    return {
        "machine_id": machine_id,
        "division_slug": division_slug,  # importer resolves to destination UUID
        "role": role,
        "status": status_map[source_status.upper()],
        "source_status": source_status,
        "lifecycle_state": mode,
        "lifecycle_cycle": cycle,
        "lifecycle_last_transition": lifecycle.get("last_transition"),
        "lifecycle_current_goal": str(lifecycle.get("current_goal", ""))[:200],
        "lifecycle_sleep_reason": str(lifecycle.get("sleep_reason", ""))[:300],
        "lifecycle_updated_at": lifecycle.get("updated_at"),
        "created_at": row.get("created_at"),
        # Never include token_hash, even if present on the source row.
    }


def plan_task(row: dict, *, claimed_policy: str | None = None) -> dict:
    """Map a task; claimed work must be explicitly requeued or quarantined."""
    source_status = _source_status(row.get("status")).lower()
    status_map = {
        "queued": "pending",
        "completed": "done",
        "dead_letter": "dead_letter",
        "failed": "failed",
        "cancelled": "cancelled",
    }
    if source_status == "claimed":
        if claimed_policy not in {"requeue", "quarantine"}:
            raise MigrationMappingError(
                "claimed task requires claimed_policy='requeue' or 'quarantine'"
            )
        if claimed_policy == "quarantine":
            return {"action": "quarantine", "source_status": source_status}
        destination_status = "pending"
    elif source_status in status_map:
        destination_status = status_map[source_status]
    else:
        raise MigrationMappingError("unmapped task status")

    task_key = _required_text(row, "task_key", 120)
    kind = _required_text(row, "task_type", 80)
    division_slug = _required_text(row, "division_slug", 40)
    payload = _json_value(row.get("payload", "{}"), "payload")
    if not isinstance(payload, dict):
        raise MigrationMappingError("task payload must be a JSON object")
    payload = _sanitize_json(payload)
    result = _json_value(row.get("result", ""), "result", allow_empty=True)
    result = _sanitize_json(result)
    max_attempts = row.get("max_attempts", 5)
    attempt_count = row.get("attempt_count", 0)
    if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or not 1 <= max_attempts <= 10:
        raise MigrationMappingError("max_attempts outside destination bounds")
    if not isinstance(attempt_count, int) or isinstance(attempt_count, bool) or attempt_count < 0:
        raise MigrationMappingError("invalid attempt_count")
    return {
        "task_key": task_key,
        "division_slug": division_slug,  # importer resolves to destination UUID
        "required_role": str(row.get("required_role", ""))[:60],
        "kind": kind,
        "payload": payload,
        "status": destination_status,
        "source_status": source_status,
        "source_task_id": row.get("id"),
        "priority": 0,
        "attempt_count": attempt_count,
        "max_attempts": max_attempts,
        # A requeued task receives a fresh lease only when claimed after cutover.
        "assigned_agent_id": None,
        "lease_token_hash": None,
        "lease_expires_at": None,
        "result": result,
        "last_error": _redact_audit_text(str(row.get("last_error", ""))[:2000]),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


_EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(token|secret|password|api[_-]?key|authorization)\s*[:=]\s*[^\s,;]+"
)

_SENSITIVE_JSON_KEYS = {
    "email", "phone", "name", "address", "customer", "contact",
    "token", "secret", "password", "api_key", "authorization",
}


def _sanitize_json(value: Any) -> Any:
    """Recursively redact common identity and credential fields in JSON."""
    if isinstance(value, dict):
        clean = {}
        for key, item in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            clean[key] = "[REDACTED]" if normalized in _SENSITIVE_JSON_KEYS else _sanitize_json(item)
        return clean
    if isinstance(value, list):
        return [_sanitize_json(item) for item in value]
    if isinstance(value, str):
        return _redact_audit_text(value)
    return value



def _redact_audit_text(value: str) -> str:
    value = _EMAIL_RE.sub("[REDACTED_EMAIL]", value)
    value = _BEARER_RE.sub("Bearer [REDACTED]", value)
    return _SECRET_ASSIGNMENT_RE.sub(r"\1=[REDACTED]", value)


def plan_audit_event(row: dict) -> dict:
    """Map one legacy audit row with conservative actor classification/redaction."""
    source_id = row.get("id")
    if not isinstance(source_id, int) or isinstance(source_id, bool) or source_id < 1:
        raise MigrationMappingError("invalid audit source id")
    actor = _required_text(row, "actor", 120)
    action = _required_text(row, "action", 100)
    detail = row.get("detail", "")
    if not isinstance(detail, str):
        detail = json.dumps(detail, separators=(",", ":"), ensure_ascii=False)
    detail = _redact_audit_text(detail[:MAX_AUDIT_DETAIL_CHARS])
    return {
        "occurred_at": row.get("at"),
        # Do not infer owner/agent identity from free-form legacy actor text.
        "actor_type": "system",
        "actor_id": actor,
        "action": action,
        "resource_type": "sqlite.audit_log",
        "resource_id": str(source_id),
        "details": {"source_detail": detail},
        "source_event_key": f"sqlite.audit_log:{source_id}",
        "source_table": "audit_log",
        "source_primary_key": str(source_id),
    }
