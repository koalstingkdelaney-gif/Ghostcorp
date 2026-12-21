"""Owner-only operational snapshot for reconnectable GhostCorp control clients."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends


def build_operations_snapshot(settings, governor, store, agent_runtime, federation, ledger):
    """Return sanitized operational state; never expose task payloads or credentials."""
    queue = agent_runtime.status()
    recent = agent_runtime.tasks(20)
    recent_tasks = [
        {
            "task_id": item["id"],
            "task_key": item["task_key"],
            "division": item["division_slug"],
            "role": item["required_role"],
            "task_type": item["task_type"],
            "status": item["status"],
            "created_at": item["created_at"],
            "updated_at": item["updated_at"],
            "attempt_count": item["attempt_count"],
            "max_attempts": item["max_attempts"],
        }
        for item in recent
    ]
    registry = federation.status()
    ledger_state = ledger.summary()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "service": {
            "api_configuration": "configured",
            "paused": bool(settings.paused),
            "spend_cap_usd": governor.cap_usd,
            "spent_usd": governor.spent_usd,
            "payments_mode": settings.payments_mode,
            "calling_enabled": bool(settings.calling_enabled),
            "sms_enabled": bool(settings.sms_enabled),
        },
        "business": store.summary(),
        "agents": {
            "registry_mode": registry["mode"],
            "counts": registry["counts"],
            "provisioned_agents": registry["agents"],
            "execution_status": "NOT_VERIFIED_BY_WORKER_HEARTBEAT",
        },
        "queue": queue,
        "recent_tasks": recent_tasks,
        "money": {
            "mode": ledger_state["mode"],
            "live_money_enabled": ledger_state["live_money_enabled"],
            "ledger_event_count": ledger_state["event_count"],
            "event_groups": ledger_state["groups"],
            "verified_customer_revenue_minor": None,
            "verified_payouts_minor": None,
            "verified_deposits_minor": None,
            "note": "No live payment, payout, or destination-deposit integration is verified.",
        },
        "availability": {
            "phone_independent_design": True,
            "cloud_runtime_verified": False,
            "worker_heartbeat_verified": False,
            "persistent_production_database_verified": False,
            "backup_restore_verified": False,
        },
    }


def build_owner_operations_router(settings, governor, store, agent_runtime,
                                  federation, ledger, require_owner):
    router = APIRouter(prefix="/api/owner/operations", tags=["owner-operations"])

    @router.get("/overview", dependencies=[Depends(require_owner)])
    def overview():
        return build_operations_snapshot(
            settings, governor, store, agent_runtime, federation, ledger
        )

    return router
