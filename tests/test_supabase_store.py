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


def test_agency_store_persists_email_free_prospect_and_never_assumes_contact_consent():
    from app.supabase_store import SupabaseAgencyStore

    class SequenceClient:
        def __init__(self):
            self.calls = []
            self.responses = [
                Response([]),  # prospect suppression lookup
                Response([{"id": 17, "name": "Local Contractor"}]),
            ]
        def request(self, method, url, **kwargs):
            self.calls.append((method, url, kwargs))
            return self.responses.pop(0)

    client = SequenceClient()
    store = SupabaseAgencyStore("https://example.supabase.co", "service-secret", client=client)
    result = store.add_lead({
        "name": "Local Contractor",
        "city": "Connersville",
        "public_phone": "(765) 555-0123",
        "contact_url": "https://example.org/contact",
        "source_url": "https://www.openstreetmap.org/node/123",
        "contact_permission": "not_recorded",
    })
    assert result == "added"
    payload = client.calls[-1][2]["json"]
    assert payload["email"] is None
    assert payload["contact_permission"] == "not_recorded"
    assert payload["public_phone"] == "(765) 555-0123"
    assert payload["prospect_key"]


def test_agency_store_lead_reads_restore_json_fields_for_existing_interface():
    from app.supabase_store import SupabaseAgencyStore

    client = FakeClient(Response([{
        "id": 5, "name": "Example", "email": None, "score_reasons": ["reason"],
        "audit": {"status": "checked"}, "evidence_json": [{"source": "osm"}],
    }]))
    store = SupabaseAgencyStore("https://example.supabase.co", "secret", client=client)
    lead = store.lead(5)
    import json
    assert json.loads(lead["score_reasons"]) == ["reason"]
    assert json.loads(lead["audit"]) == {"status": "checked"}
    assert json.loads(lead["evidence_json"]) == [{"source": "osm"}]


def test_agency_store_drafts_proposal_and_updates_job_state():
    from app.supabase_store import SupabaseAgencyStore

    class SequenceClient:
        def __init__(self):
            self.calls = []
            self.responses = [
                Response([{"id": 41}]),
                Response([]),
            ]
        def request(self, method, url, **kwargs):
            self.calls.append((method, url, kwargs))
            return self.responses.pop(0)

    client = SequenceClient()
    store = SupabaseAgencyStore("https://example.supabase.co", "secret", client=client)
    proposal_id = store.add_proposal(5, "AI Front Desk", 299, 149, "Draft only")
    assert proposal_id == 41
    assert client.calls[0][1].endswith("/gc_agency_proposals")
    store.finish_job(9, "done")
    assert client.calls[1][0] == "PATCH"
    assert client.calls[1][2]["json"]["status"] == "done"
    assert client.calls[1][2]["json"]["result"] == ""
    assert client.calls[1][2]["json"]["updated_at"]


def test_agency_store_uses_idempotency_for_jobs():
    from app.supabase_store import SupabaseAgencyStore

    class SequenceClient:
        def __init__(self):
            self.calls = []
            self.responses = [Response([{"id": 8}]), Response([])]
        def request(self, method, url, **kwargs):
            self.calls.append((method, url, kwargs))
            return self.responses.pop(0)

    client = SequenceClient()
    store = SupabaseAgencyStore("https://example.supabase.co", "secret", client=client)
    assert store.enqueue("audit_lead", "same-key", {"lead_id": 5}) == "queued"
    assert store.enqueue("audit_lead", "same-key", {"lead_id": 5}) == "duplicate"
    assert client.calls[0][2]["params"]["on_conflict"] == "idempotency_key"


def test_agency_lead_by_email_filters_on_normalized_email():
    from app.supabase_store import SupabaseAgencyStore
    client = FakeClient(Response([{"id": 4, "name": "Acme", "email": "owner@acme.com"}]))
    store = SupabaseAgencyStore("https://example.supabase.co", "secret", client=client)
    assert store.lead_by_email(" Owner@Acme.com ")["id"] == 4
    method, url, kwargs = client.calls[0]
    assert method == "GET" and url.endswith("/rest/v1/gc_agency_leads")
    assert kwargs["params"]["email"] == "eq.owner@acme.com"
    assert store.lead_by_email("") is None and len(client.calls) == 1


class _EchoSuppressions:
    """Fake PostgREST: answers in.(...) lookups from a fixed suppressed set."""
    def __init__(self, column, suppressed):
        self.column, self.suppressed, self.calls = column, set(suppressed), []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        flt = kwargs["params"][self.column]
        assert flt.startswith('in.("') and flt.endswith('")')
        values = [v.replace('\\"', '"') for v in flt[len('in.("'):-2].split('","')]
        return Response([{self.column: v} for v in values if v in self.suppressed])


def test_agency_bulk_email_suppression_lookup_is_chunked():
    from app.supabase_store import SupabaseAgencyStore
    emails = [f"owner{i}@biz{i}.com" for i in range(170)]
    client = _EchoSuppressions("email", {"owner3@biz3.com", "owner150@biz150.com"})
    store = SupabaseAgencyStore("https://example.supabase.co", "secret", client=client)
    found = store.suppressed_emails([e.upper() for e in emails] + ["", None])
    assert found == {"owner3@biz3.com", "owner150@biz150.com"}
    assert len(client.calls) == 3  # 80 + 80 + 10, not 170
    assert all(url.endswith("/rest/v1/gc_agency_suppressions") for _, url, _ in client.calls)
    assert store.suppressed_emails([]) == set() and len(client.calls) == 3


def test_agency_bulk_prospect_lookup_quotes_values():
    from app.supabase_store import SupabaseAgencyStore
    client = _EchoSuppressions("prospect_key", {'osm:node/1,2', 'x"y'})
    store = SupabaseAgencyStore("https://example.supabase.co", "secret", client=client)
    assert store.suppressed_prospect_keys(["osm:node/1,2", 'x"y', "osm:3"]) == {"osm:node/1,2", 'x"y'}
    flt = client.calls[0][2]["params"]["prospect_key"]
    assert flt == 'in.("osm:3","osm:node/1,2","x\\"y")'


def test_suppressions_from_store_uses_bulk_lookups_when_available():
    from app import outreach_sequencer
    from app.supabase_store import SupabaseAgencyStore

    class Both:
        def __init__(self):
            self.calls = []

        def request(self, method, url, **kwargs):
            self.calls.append(url)
            params = kwargs["params"]
            if "email" in params:
                return Response([{"email": "a@one.com"}])
            return Response([{"prospect_key": "osm:2"}])

    client = Both()
    store = SupabaseAgencyStore("https://example.supabase.co", "secret", client=client)
    leads = [{"email": f"x{i}@d{i}.com", "prospect_key": f"osm:{i}"} for i in range(50)]
    leads.append({"email": "a@one.com", "prospect_key": ""})
    sup = outreach_sequencer.suppressions_from_store(store, leads)
    assert sup == {"emails": {"a@one.com"}, "prospect_keys": {"osm:2"}, "domains": set()}
    assert len(client.calls) == 2  # not 2 per lead
