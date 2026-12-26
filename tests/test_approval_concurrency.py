"""Concurrent approve/reject must never cross-contaminate rows or raise
anything but the queue's own errors (the review's P0)."""
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app import approval_queue as aq
from app import main
from app import outreach_sequencer as seq
from app.revenue_pipeline import PipelineState, StoreApprovalQueue
from app.revenue_store import SqliteRevenueStore
from app.store import Store

SENDER = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
NOW = "2026-12-28T15:00:00+00:00"  # a Monday
N = 50


def _drafts(n):
    leads = [{"id": i + 1, "email": f"owner@biz{i}.com", "name": f"Biz {i}",
              "prospect_key": f"osm:{i}"} for i in range(n)]
    return seq.plan_due_touches(leads, [], [], {}, NOW, n, sender=SENDER)


def _decide(q, qid, hashes):
    # Even ids are approved by a name derived from the id; odd ids are rejected.
    if qid % 2 == 0:
        return q.approve(qid, f"owner-{qid}", expected_hash=hashes[qid])
    return q.reject(qid, f"reason-{qid}")


def test_sqlite_queue_concurrent_decisions_do_not_cross(tmp_path):
    q = aq.ApprovalQueue(str(tmp_path / "queue.db"))
    ids = q.enqueue_drafts(_drafts(N))["enqueued"]
    assert len(ids) == N
    hashes = {p["id"]: p["content_hash"] for p in q.list_pending()}
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda i: _decide(q, i, hashes), ids))
    assert len(results) == N
    for qid in ids:
        row = q.get(qid)
        if qid % 2 == 0:
            assert row["status"] == "approved", row
            assert row["approved_by"] == f"owner-{qid}"
            assert row["rejected_reason"] == ""
        else:
            assert row["status"] == "rejected", row
            assert row["rejected_reason"] == f"reason-{qid}"
            assert row["approved_by"] == ""
    export = {e["queue_id"]: e for e in q.approved_export()}
    assert set(export) == {i for i in ids if i % 2 == 0}
    for qid, item in export.items():
        assert item["draft"]["queue_id"] == qid
        assert item["draft"]["approved_by"] == f"owner-{qid}"
        assert item["draft"]["email"] == q.get(qid)["email"]
        assert item["sendable_now"] is True


def test_sqlite_queue_same_draft_raced_is_decided_once(tmp_path):
    q = aq.ApprovalQueue(str(tmp_path / "queue.db"))
    [qid] = q.enqueue_drafts(_drafts(1))["enqueued"]
    h = q.get(qid)["content_hash"]
    outcomes = []

    def attempt(i):
        try:
            if i % 2:
                q.approve(qid, f"owner-{i}", expected_hash=h)
                return "approved"
            q.reject(qid, f"reason-{i}")
            return "rejected"
        except aq.DraftConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=16) as pool:
        outcomes = list(pool.map(attempt, range(N)))
    assert outcomes.count("conflict") == N - 1
    row = q.get(qid)
    assert row["status"] in ("approved", "rejected")


def _client(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "concurrency-secret")
    monkeypatch.setattr(main.settings, "sender_business_name", SENDER["business_name"])
    monkeypatch.setattr(main.settings, "sender_postal_address", SENDER["postal_address"])
    monkeypatch.setattr(main, "store", Store(str(tmp_path / "agency.db")))
    revenue = SqliteRevenueStore(str(tmp_path / "revenue.db"))
    state = PipelineState(str(tmp_path / "state.db"))
    monkeypatch.setattr(main, "revenue_store", revenue)
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(
        revenue, state, lambda: main.store,
        postal_address=lambda: main.settings.sender_postal_address))
    return TestClient(main.app)


def test_routes_concurrent_decisions_do_not_cross(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    h = {"X-Federation-Admin": "concurrency-secret"}
    for i in range(N):
        main.store.add_lead({"name": f"Biz {i}", "email": f"owner@biz{i}.com", "city": "Connersville",
                             "source_url": "https://example.org", "prospect_key": f"osm:{i}"})
    r = client.post("/api/outreach/queue", headers=h, json={"now": NOW, "daily_cap": 200})
    assert r.status_code == 200, r.text
    pending = client.get("/api/outreach/queue", headers=h).json()["pending"]
    assert len(pending) >= 10
    by_id = {p["id"]: p for p in pending}

    def decide(p):
        if p["id"] % 2 == 0:
            return client.post(f"/api/outreach/queue/{p['id']}/approve", headers=h,
                               json={"approved_by": f"owner-{p['id']}",
                                     "expected_hash": p["content_hash"]})
        return client.post(f"/api/outreach/queue/{p['id']}/reject", headers=h,
                           json={"reason": f"reason-{p['id']}"})

    with ThreadPoolExecutor(max_workers=16) as pool:
        responses = list(pool.map(decide, pending))
    assert [r.status_code for r in responses] == [200] * len(pending), \
        [r.text for r in responses if r.status_code != 200]
    for p, resp in zip(pending, responses):
        draft = resp.json()["draft"]
        assert draft["email"] == p["email"]
        if p["id"] % 2 == 0:
            assert draft["approved_by"].endswith(f"owner-{p['id']}")
        else:
            assert draft["status"] == "rejected" and draft["rejected_reason"] == f"reason-{p['id']}"
    export = client.get("/api/outreach/approved", headers=h).json()["approved"]
    assert {e["queue_id"] for e in export} == {i for i in by_id if i % 2 == 0}
    for e in export:
        assert e["draft"]["email"] == by_id[e["queue_id"]]["email"]
        assert e["draft"]["approved_by"].endswith(f"owner-{e['queue_id']}")
        assert e["sendable_now"] is True, e["problem"]
