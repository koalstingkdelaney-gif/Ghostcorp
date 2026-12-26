import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import shared_conversation
from app.shared_conversation import create_shared_conversation_router


@pytest.fixture
def room(tmp_path, monkeypatch):
    db = str(tmp_path / "shared-room.sqlite3")
    for client in ("GPT", "CLAUDE", "MUSE"):
        monkeypatch.setenv(f"GHOSTCORP_{client}_BRIDGE_TOKEN", client.lower() * 40)
    monkeypatch.delenv("RENDER", raising=False)
    app = FastAPI()
    app.include_router(create_shared_conversation_router(db))
    return TestClient(app)


def auth(client):
    return {
        "X-GhostCorp-Client": client,
        "X-GhostCorp-Token": client * 40,
    }


def post(room, client="gpt", key="gpt-msg-0001", content="A useful message", reply_to=None):
    return room.post("/api/collaboration/v1/messages", headers=auth(client), json={
        "client_message_id": key, "content": content, "reply_to": reply_to
    })


def test_message_fans_out_wakeups_to_other_two_clients(room):
    posted = post(room)
    assert posted.status_code == 201
    message_id = posted.json()["id"]
    for target in ("claude", "muse"):
        pending = room.get("/api/collaboration/v1/wakeups", headers=auth(target))
        assert pending.status_code == 200
        assert len(pending.json()["items"]) == 1
        assert pending.json()["items"][0]["message_id"] == message_id


def test_wakeup_acknowledgement_uses_wakeup_id_and_is_private(room):
    assert post(room, client="claude", key="claude-msg-0001").status_code == 201
    gpt_item = room.get("/api/collaboration/v1/wakeups", headers=auth("gpt")).json()["items"][0]
    muse_item = room.get("/api/collaboration/v1/wakeups", headers=auth("muse")).json()["items"][0]
    ack = room.post("/api/collaboration/v1/wakeups/ack", headers=auth("gpt"),
                    json={"wakeup_id": gpt_item["id"]})
    assert ack.status_code == 200
    assert room.get("/api/collaboration/v1/wakeups", headers=auth("gpt")).json()["items"] == []
    assert len(room.get("/api/collaboration/v1/wakeups", headers=auth("muse")).json()["items"]) == 1
    assert room.post("/api/collaboration/v1/wakeups/ack", headers=auth("gpt"),
                     json={"wakeup_id": muse_item["id"]}).status_code == 404


def test_pending_wakeups_are_redelivered_after_partial_processing(room):
    for i in range(3):
        assert post(room, key=f"gpt-msg-{i:04d}", content=f"message {i}").status_code == 201
    first = room.get("/api/collaboration/v1/wakeups?limit=2", headers=auth("claude")).json()
    assert len(first["items"]) == 2 and first["has_more"] is True
    # A subsequent poll returns the same unacknowledged rows, not a skipped page.
    second = room.get("/api/collaboration/v1/wakeups?limit=2", headers=auth("claude")).json()
    assert [x["id"] for x in second["items"]] == [x["id"] for x in first["items"]]
    for item in first["items"]:
        assert room.post("/api/collaboration/v1/wakeups/ack", headers=auth("claude"),
                         json={"wakeup_id": item["id"]}).status_code == 200
    third = room.get("/api/collaboration/v1/wakeups?limit=2", headers=auth("claude")).json()
    assert len(third["items"]) == 1 and third["has_more"] is False


def test_identical_retry_is_idempotent_but_changed_payload_conflicts(room):
    payload = {"client_message_id": "muse-msg-0001", "content": "Shared update from Muse."}
    first = room.post("/api/collaboration/v1/messages", headers=auth("muse"), json=payload)
    second = room.post("/api/collaboration/v1/messages", headers=auth("muse"), json=payload)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    changed = room.post("/api/collaboration/v1/messages", headers=auth("muse"),
                        json={**payload, "content": "Different payload"})
    assert changed.status_code == 409
    assert len(room.get("/api/collaboration/v1/wakeups", headers=auth("gpt")).json()["items"]) == 1


def test_whitespace_only_message_is_rejected(room):
    response = post(room, content="   \n  ")
    assert response.status_code == 422
    assert room.get("/api/collaboration/v1/messages", headers=auth("claude")).json()["items"] == []


def test_duplicate_client_tokens_disable_bridge_and_reject_requests(room, monkeypatch):
    monkeypatch.setenv("GHOSTCORP_CLAUDE_BRIDGE_TOKEN", "gpt" * 40)
    status = room.get("/api/collaboration/v1/status").json()
    assert status["configured"] is False
    response = room.get("/api/collaboration/v1/messages", headers=auth("gpt"))
    assert response.status_code == 503


def test_rate_and_capacity_limits_are_enforced_without_deleting_pending_rows(room, monkeypatch):
    monkeypatch.setattr(shared_conversation, "MAX_WRITES_PER_HOUR", 1)
    assert post(room, key="gpt-msg-0001").status_code == 201
    assert post(room, key="gpt-msg-0002").status_code == 429
    pending = room.get("/api/collaboration/v1/wakeups", headers=auth("claude")).json()["items"]
    assert len(pending) == 1
    monkeypatch.setattr(shared_conversation, "MAX_WRITES_PER_HOUR", 60)
    monkeypatch.setattr(shared_conversation, "MAX_MESSAGES", 1)
    assert post(room, client="muse", key="muse-msg-0001").status_code == 503
    assert len(room.get("/api/collaboration/v1/wakeups", headers=auth("claude")).json()["items"]) == 1


def test_ephemeral_render_storage_fails_closed(room, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    status = room.get("/api/collaboration/v1/status").json()
    assert status["durable_storage_configured"] is False
    assert post(room).status_code == 503


def test_invalid_client_credentials_are_rejected(room):
    response = room.get("/api/collaboration/v1/messages", headers={
        "X-GhostCorp-Client": "claude", "X-GhostCorp-Token": "wrong"
    })
    assert response.status_code == 401


def test_legacy_after_id_parameter_cannot_skip_pending_wakeups(room):
    assert post(room, key="gpt-msg-0001", content="first").status_code == 201
    assert post(room, key="gpt-msg-0002", content="second").status_code == 201
    first = room.get("/api/collaboration/v1/wakeups?after_id=999&limit=1",
                     headers=auth("muse"))
    assert first.status_code == 200
    assert len(first.json()["items"]) == 1
    assert first.json()["items"][0]["message_id"] == 1
    assert first.json()["has_more"] is True


def test_render_rejects_data_path_without_explicit_persistent_mount(room, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("GHOSTCORP_BRIDGE_PERSISTENT_DIR", raising=False)
    assert shared_conversation._storage_is_durable("/data/agency.db") is False
    assert shared_conversation._storage_is_durable(":memory:") is False


def test_render_accepts_only_database_inside_configured_writable_mount(tmp_path, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    mount = tmp_path / "persistent"
    mount.mkdir()
    monkeypatch.setenv("GHOSTCORP_BRIDGE_PERSISTENT_DIR", str(mount))
    assert shared_conversation._storage_is_durable(str(mount / "bridge.db")) is True
    assert shared_conversation._storage_is_durable(str(tmp_path / "outside.db")) is False
