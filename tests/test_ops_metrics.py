from app.ops_metrics import collect_ops_metrics


class FakeRuntime:
    def status(self):
        return {
            "mode": "DURABLE_QUEUE_NO_WORKERS_CONFIGURED",
            "tasks_total": 3,
            "counts": {"queued": 2, "completed": 1},
            "max_attempts": 5,
            "payload_limit_bytes": 65536,
        }


def test_metrics_are_versioned_and_privacy_minimized(tmp_path):
    result = collect_ops_metrics(FakeRuntime(), str(tmp_path / "agency.db"))
    assert result["schema_version"] == 1
    assert result["runtime"]["tasks_total"] == 3
    assert result["runtime"]["counts"] == {"queued": 2, "completed": 1}
    assert result["worker_presence"] == "NOT_REPORTED"
    assert result["privacy"] == {
        "task_payloads_included": False,
        "task_results_included": False,
        "credentials_included": False,
        "filesystem_paths_included": False,
    }
    assert "database_volume" in result["host"]


def test_metrics_do_not_expose_database_path(tmp_path):
    secret_path = tmp_path / "private-ghostcorp-db" / "agency.db"
    secret_path.parent.mkdir()
    result = collect_ops_metrics(FakeRuntime(), str(secret_path))
    assert str(secret_path) not in repr(result)
    assert result["host"]["database_volume"]["total_bytes"] > 0
