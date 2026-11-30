import pytest

from app.supabase_store import SupabaseCoreStore, SupabaseNotConfigured


class Response:
    def __init__(self, payload=None, headers=None):
        self._payload = payload or []
        self.headers = headers or {}
    def raise_for_status(self):
        return None
    def json(self):
        return self._payload


class FakeClient:
    def __init__(self, response=None):
        self.calls = []
        self.response = response or Response()
    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


def test_missing_credentials_is_not_configured():
    store = SupabaseCoreStore(url="", service_role_key="")
    assert store.configured is False
    with pytest.raises(SupabaseNotConfigured):
        store.health()


def test_partial_credentials_fail_closed():
    with pytest.raises(SupabaseNotConfigured):
        SupabaseCoreStore(url="https://example.supabase.co", service_role_key="")


def test_rejects_non_https_url():
    with pytest.raises(SupabaseNotConfigured):
        SupabaseCoreStore(url="http://example.test", service_role_key="secret")


def test_health_uses_private_server_credentials_and_returns_no_rows():
    client = FakeClient()
    store = SupabaseCoreStore("https://example.supabase.co", "service-secret", client=client)
    assert store.health() == {
        "configured": True, "reachable": True, "schema": "ghostcorp_core_v1"
    }
    method, url, kwargs = client.calls[0]
    assert method == "GET"
    assert url.endswith("/rest/v1/gc_divisions?select=id&limit=1")
    assert kwargs["headers"]["Authorization"] == "Bearer service-secret"


def test_create_division_posts_only_validated_fields():
    client = FakeClient(Response([{"id": "uuid-1", "slug": "research-lab"}]))
    store = SupabaseCoreStore("https://example.supabase.co", "secret", client=client)
    assert store.create_division("research-lab", "Research Lab") == {
        "id": "uuid-1", "slug": "research-lab"
    }
    assert client.calls[0][2]["json"]["status"] == "active"


def test_task_payload_and_retry_limits_are_bounded():
    client = FakeClient()
    store = SupabaseCoreStore("https://example.supabase.co", "secret", client=client)
    with pytest.raises(ValueError):
        store.enqueue_task("division", "task-1", "research", {"x": "x" * 70000})
    with pytest.raises(ValueError):
        store.enqueue_task("division", "task-1", "research", {}, max_attempts=99)
    assert client.calls == []


def test_migration_preflight_reads_only_counts_for_all_core_tables():
    class CountClient:
        def __init__(self):
            self.calls = []
        def request(self, method, url, **kwargs):
            self.calls.append((method, url, kwargs))
            from types import SimpleNamespace
            return SimpleNamespace(
                headers={"content-range": "*/0"},
                raise_for_status=lambda: None,
            )

    client = CountClient()
    store = SupabaseCoreStore("https://example.supabase.co", "secret", client=client)
    result = store.migration_preflight()
    assert result["read_only"] is True
    assert result["writes_performed"] is False
    assert result["all_counts_available"] is True
    assert set(result["destination_counts"]) == {
        "gc_divisions", "gc_agents", "gc_tasks", "gc_audit_events"
    }
    assert all(item[0] == "GET" for item in client.calls)
    assert len(client.calls) == 4
    assert all(item[2]["headers"]["Prefer"] == "count=exact" for item in client.calls)


def test_migration_preflight_marks_unknown_counts_incomplete():
    client = FakeClient()
    store = SupabaseCoreStore("https://example.supabase.co", "secret", client=client)
    result = store.migration_preflight()
    assert result["all_counts_available"] is False
    assert set(result["destination_counts"].values()) == {None}
