from types import SimpleNamespace

from app.owner_operations import build_operations_snapshot


class FakeRuntime:
    def status(self):
        return {"mode": "DURABLE_QUEUE_NO_WORKERS_CONFIGURED",
                "counts": {"queued": 2}, "tasks_total": 2}

    def tasks(self, limit):
        assert limit == 20
        return [{
            "id": 7, "task_key": "daily-audit", "division_slug": "research",
            "required_role": "analyst", "task_type": "research_summary",
            "status": "queued", "created_at": "2026-12-21T00:00:00Z",
            "updated_at": "2026-12-21T00:00:00Z", "attempt_count": 0,
            "max_attempts": 3, "payload": {"private": "must-not-leak"},
            "result": {"private": "must-not-leak"},
        }]


class FakeFederation:
    def status(self):
        return {"mode": "registry_provisioned_not_running",
                "counts": {"divisions": 1, "agents": 1},
                "agents": [{"machine_id": "gca_test", "division_slug": "research",
                            "role": "analyst", "status": "PROVISIONED"}]}


class FakeLedger:
    def summary(self):
        return {"mode": "SIMULATED_ONLY", "live_money_enabled": False,
                "event_count": 1, "groups": [{"event_type": "payment_pending",
                                               "currency": "USD", "count": 1}]}


def test_owner_snapshot_is_sanitized_and_honest_about_unverified_runtime():
    settings = SimpleNamespace(paused=False, payments_mode="disabled",
                               calling_enabled=False, sms_enabled=False)
    governor = SimpleNamespace(cap_usd=0, spent_usd=0)
    store = SimpleNamespace(summary=lambda: {"leads_total": 4})
    result = build_operations_snapshot(settings, governor, store, FakeRuntime(),
                                       FakeFederation(), FakeLedger())

    assert result["queue"]["tasks_total"] == 2
    assert result["agents"]["execution_status"] == "NOT_VERIFIED_BY_WORKER_HEARTBEAT"
    assert result["money"]["live_money_enabled"] is False
    assert result["money"]["verified_customer_revenue_minor"] is None
    assert result["availability"]["cloud_runtime_verified"] is False
    assert "payload" not in result["recent_tasks"][0]
    assert "result" not in result["recent_tasks"][0]
    assert "private" not in str(result)
