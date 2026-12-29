"""Fail-closed preflight policy for connector routine queue tasks.

This module does not execute provider calls. It validates a claimed queue task
before a future, separately reviewed read-only dispatcher may select adapters.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping
from typing import Any

TASK_TYPE = "connector_routine"
ALLOWED_ROUTINE_IDS = frozenset({
    "infra_health_15m", "connector_health_60m", "work_queue_15m",
    "security_daily", "access_weekly", "backup_weekly",
    "github_repository_inventory_15m",
})
ALLOWED_READ_CAPABILITIES = frozenset({"health_read", "inventory_read"})
_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9._:-]{8,160}$")


class ConnectorDispatchBlocked(ValueError):
    """A claimed task failed a mandatory connector-dispatch safety gate."""


def validate_connector_task(
    agent: Mapping[str, Any],
    task: Mapping[str, Any],
    routines: list[Mapping[str, Any]],
    adapter_capabilities: Mapping[str, set[str] | frozenset[str] | list[str] | tuple[str, ...]],
    *,
    paused: bool,
    owner_authorized: bool,
    lease_validator: Callable[[Mapping[str, Any], int, str], bool],
    now_epoch: int | None = None,
) -> dict[str, Any]:
    """Return a minimal read-only plan, or fail closed.

    Adapter capabilities are metadata only. No adapter is invoked and no
    provider data or credential is accepted by this function.
    """
    if paused:
        raise ConnectorDispatchBlocked("global_pause_enabled")
    if not owner_authorized:
        raise ConnectorDispatchBlocked("owner_authorization_missing")

    if agent.get("status") != "PROVISIONED" or agent.get("role") != "operator":
        raise ConnectorDispatchBlocked("worker_identity_not_authorized")
    machine_id = agent.get("machine_id")
    division = agent.get("division_slug")
    if not isinstance(machine_id, str) or not machine_id or not isinstance(division, str) or not division:
        raise ConnectorDispatchBlocked("worker_identity_incomplete")

    if task.get("task_type") != TASK_TYPE:
        raise ConnectorDispatchBlocked("unsupported_task_type")
    if task.get("division") != division:
        raise ConnectorDispatchBlocked("division_mismatch")
    task_id = task.get("task_id")
    lease = task.get("lease_token")
    expiry = task.get("lease_expires_at")
    now = int(time.time()) if now_epoch is None else int(now_epoch)
    if type(task_id) is not int or task_id <= 0:
        raise ConnectorDispatchBlocked("task_id_invalid")
    if not isinstance(lease, str) or not 20 <= len(lease) <= 256:
        raise ConnectorDispatchBlocked("lease_missing_or_invalid")
    if type(expiry) is not int or expiry <= now:
        raise ConnectorDispatchBlocked("lease_expired_or_invalid")
    if not callable(lease_validator) or not lease_validator(agent, task_id, lease):
        raise ConnectorDispatchBlocked("queue_lease_not_valid")

    payload = task.get("payload")
    if not isinstance(payload, Mapping) or set(payload) != {"routine_id", "idempotency_key"}:
        raise ConnectorDispatchBlocked("task_payload_not_minimal")
    routine_id = payload.get("routine_id")
    idempotency_key = payload.get("idempotency_key")
    if not isinstance(routine_id, str) or routine_id not in ALLOWED_ROUTINE_IDS:
        raise ConnectorDispatchBlocked("routine_not_allowlisted")
    if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_KEY.fullmatch(idempotency_key):
        raise ConnectorDispatchBlocked("idempotency_key_invalid")

    routine = next((item for item in routines if item.get("routine_id") == routine_id), None)
    if routine is None or routine.get("enabled") is not True:
        raise ConnectorDispatchBlocked("routine_missing_or_disabled")
    if routine.get("mode") != "read_only":
        raise ConnectorDispatchBlocked("routine_mode_not_read_only")
    connector_ids = routine.get("connector_ids")
    if (not isinstance(connector_ids, list) or not connector_ids
            or any(not isinstance(cid, str) or not cid for cid in connector_ids)):
        raise ConnectorDispatchBlocked("routine_connector_scope_invalid")

    required: dict[str, str] = {}
    for connector_id in connector_ids:
        available = adapter_capabilities.get(connector_id, ())
        if not isinstance(available, (set, frozenset, list, tuple)):
            raise ConnectorDispatchBlocked("adapter_capability_metadata_invalid")
        permitted = sorted(set(available) & ALLOWED_READ_CAPABILITIES)
        if not permitted:
            raise ConnectorDispatchBlocked("read_only_adapter_unavailable:" + connector_id)
        required[connector_id] = permitted[0]

    return {
        "task_id": task_id,
        "routine_id": routine_id,
        "idempotency_key": idempotency_key,
        "worker_id": machine_id,
        "division": division,
        "connector_capabilities": required,
        "execution_mode": "read_only",
        "provider_calls_executed": False,
    }
