import json

import pytest

from app import approval_queue as aq
from app import outreach_sequencer as seq

SENDER = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
NOW = "2026-12-28T15:00:00+00:00"  # a Monday


def _h(q, qid):
    return q.get(qid)["content_hash"]


def _drafts(*emails):
    leads = [{"id": i + 1, "email": e, "name": f"Biz {i}", "prospect_key": f"osm:{i}"}
             for i, e in enumerate(emails)]
    return seq.plan_due_touches(leads, [], [], {}, NOW, 25, sender=SENDER)


@pytest.fixture
def q():
    return aq.ApprovalQueue(":memory:")


def test_enqueue_and_list_pending(q):
    res = q.enqueue_drafts(_drafts("a@one.com", "b@two.com"))
    assert len(res["enqueued"]) == 2 and res["skipped"] == []
    pending = q.list_pending()
    assert [p["email"] for p in pending] == ["a@one.com", "b@two.com"]
    p = pending[0]
    assert p["status"] == "awaiting_approval"
    assert p["subject"] and p["footer"] and p["body"].rstrip().endswith(p["footer"].rstrip())
    assert len(p["content_hash"]) == 64


def test_duplicate_enqueue_is_skipped(q):
    q.enqueue_drafts(_drafts("a@one.com"))
    res = q.enqueue_drafts(_drafts("a@one.com"))
    assert res["enqueued"] == [] and len(res["skipped"]) == 1
    assert len(q.list_pending()) == 1


def test_enqueue_rejects_unrendered_draft_and_stores_nothing(q):
    leads = [{"id": 1, "email": "a@one.com", "name": "A"}]
    bare = seq.plan_due_touches(leads, [], [], {}, NOW, 25)  # no sender -> no body
    good = _drafts("b@two.com")
    with pytest.raises(aq.DraftInvalid):
        q.enqueue_drafts(good + bare)
    assert q.list_pending() == []


def test_approve_records_approval_and_export_is_sendable(q):
    [qid] = q.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    approved = q.approve(qid, "Owner Name", expected_hash=_h(q, qid), now="2026-12-28T16:00:00+00:00")
    assert approved["status"] == "approved" and approved["approved_by"] == "Owner Name"
    seq.assert_sendable(approved)  # passes the sequencer's own send guard
    assert q.list_pending() == []
    export = q.approved_export()
    assert len(export) == 1 and export[0]["sendable_now"] is True
    assert export[0]["draft"]["queue_id"] == qid


def test_approve_requires_name_and_pending_status(q):
    [qid] = q.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    with pytest.raises(aq.DraftInvalid):
        q.approve(qid, "  ", expected_hash=_h(q, qid))
    with pytest.raises(aq.DraftInvalid):
        q.approve(qid, "Owner")  # the reviewed hash is required
    with pytest.raises(aq.DraftInvalid):
        q.approve(qid, "Owner", expected_hash="")
    q.approve(qid, "Owner", expected_hash=_h(q, qid))
    with pytest.raises(aq.DraftConflict):
        q.approve(qid, "Owner", expected_hash=_h(q, qid))
    with pytest.raises(aq.DraftConflict):
        q.reject(qid, "too late")
    with pytest.raises(aq.DraftNotFound):
        q.approve(999, "Owner", expected_hash="0" * 64)


def test_approve_refuses_tampered_content(q):
    [qid] = q.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    reviewed = _h(q, qid)
    row = q.conn.execute("SELECT draft_json FROM outreach_approval_queue WHERE id=?", (qid,)).fetchone()
    d = json.loads(row["draft_json"])
    d["email"] = "attacker@evil.example"
    q.conn.execute("UPDATE outreach_approval_queue SET draft_json=? WHERE id=?", (json.dumps(d), qid))
    with pytest.raises(aq.DraftConflict):
        q.approve(qid, "Owner", expected_hash=reviewed)
    assert q.get(qid)["status"] == "awaiting_approval"


def test_approve_refuses_stale_reviewed_hash(q):
    [qid] = q.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    with pytest.raises(aq.DraftConflict):
        q.approve(qid, "Owner", expected_hash="0" * 64)
    good = q.get(qid)["content_hash"]
    assert q.approve(qid, "Owner", expected_hash=good)["status"] == "approved"


def test_reject_needs_reason_and_stops_sequence(q):
    [qid] = q.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    with pytest.raises(aq.DraftInvalid):
        q.reject(qid, "")
    out = q.reject(qid, "wrong business")
    assert out["status"] == "rejected" and out["rejected_reason"] == "wrong business"
    leads = [{"id": 1, "email": "a@one.com", "name": "Biz 0", "prospect_key": "osm:0"}]
    assert seq.plan_due_touches(leads, q.touch_history(), [], {}, NOW, 25, sender=SENDER) == []


def test_pending_and_approved_block_replanning(q):
    [qid] = q.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    leads = [{"id": 1, "email": "a@one.com", "name": "Biz 0", "prospect_key": "osm:0"}]
    assert seq.plan_due_touches(leads, q.touch_history(), [], {}, NOW, 25, sender=SENDER) == []
    q.approve(qid, "Owner", expected_hash=_h(q, qid))
    assert seq.plan_due_touches(leads, q.touch_history(), [], {}, NOW, 25, sender=SENDER) == []


def test_export_flags_suppression_added_after_approval(q):
    [qid] = q.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    q.approve(qid, "Owner", expected_hash=_h(q, qid))
    [item] = q.approved_export({"emails": ["a@one.com"]})
    assert item["sendable_now"] is False and "suppressed" in item["problem"]


def test_mark_sent_releases_in_flight_and_plans_touch_two(q):
    leads = [{"id": 1, "email": "a@one.com", "name": "Biz", "prospect_key": "osm:1"}]
    [qid] = q.enqueue_drafts(seq.plan_due_touches(leads, [], [], {}, NOW, 25, sender=SENDER))["enqueued"]
    q.approve(qid, "Owner", expected_hash=q.get(qid)["content_hash"])
    thursday = "2026-12-31T15:00:00+00:00"
    # Approved but unsent stays in flight: no touch 2, however late.
    assert seq.plan_due_touches(leads, q.touch_history(), [], {}, thursday, 25, sender=SENDER) == []
    with pytest.raises(aq.DraftInvalid):
        q.mark_sent(qid, "  ")
    row = q.mark_sent(qid, "gmail-1", now=NOW)
    assert row["sent_at"].startswith("2026-12-28")
    assert q.mark_sent(qid, "gmail-1")["sent_at"] == row["sent_at"]  # idempotent replay
    with pytest.raises(aq.DraftConflict):
        q.mark_sent(qid, "gmail-2")
    assert q.approved_export() == []  # a sent draft is no longer offered for sending
    history = q.touch_history()
    assert history == [{"lead_id": "1", "touch_number": 1, "status": "sent", "sent_at": row["sent_at"]}]
    assert seq.plan_due_touches(leads, history, [], {}, "2026-12-30", 25, sender=SENDER) == []
    [nxt] = seq.plan_due_touches(leads, history, [], {}, thursday, 25, sender=SENDER)
    assert nxt["touch_number"] == 2


def test_mark_sent_refuses_pending_and_unknown(q):
    [qid] = q.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    with pytest.raises(aq.DraftConflict):
        q.mark_sent(qid, "gmail-1")
    with pytest.raises(aq.DraftNotFound):
        q.mark_sent(999, "gmail-1")


def test_old_queue_file_gains_sent_columns(tmp_path):
    import sqlite3
    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE outreach_approval_queue (
      id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT NOT NULL DEFAULT '',
      email TEXT NOT NULL, touch_number INTEGER NOT NULL, planned_for TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL, draft_json TEXT NOT NULL, content_hash TEXT NOT NULL,
      approved_json TEXT, approved_by TEXT NOT NULL DEFAULT '', approved_at TEXT NOT NULL DEFAULT '',
      rejected_reason TEXT NOT NULL DEFAULT '', rejected_at TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL)""")
    conn.commit()
    conn.close()
    queue = aq.ApprovalQueue(path)
    [qid] = queue.enqueue_drafts(_drafts("a@one.com"))["enqueued"]
    assert queue.get(qid)["sent_at"] == ""


def test_default_db_path_env(monkeypatch, tmp_path):
    monkeypatch.setenv("GHOSTCORP_DB_PATH", str(tmp_path / "x" / "q.db"))
    queue = aq.ApprovalQueue()
    queue.enqueue_drafts(_drafts("a@one.com"))
    assert (tmp_path / "x" / "q.db").exists()


def test_module_has_no_network_or_send_surface():
    import ast
    tree = ast.parse(open(aq.__file__, encoding="utf-8").read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not imported & {"smtplib", "socket", "requests", "httpx", "urllib", "http", "ssl"}
