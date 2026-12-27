import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.shared_conversation import create_shared_conversation_router


@pytest.fixture
def room(tmp_path, monkeypatch):
    db = str(tmp_path / "shared-room.sqlite3")
    for client in ("GPT", "CLAUDE", "MUSE"):
        monkeypatch.setenv(f"GHOSTCORP_{client}_BRIDGE_TOKEN", client.lower() * 40)
    app = FastAPI()
    app.include_router(create_shared_conversation_router(db))
    return TestClient(app)


def auth(client):
    return {
        "X-GhostCorp-Client": client,
        "X-GhostCorp-Token": client * 40,
    }


def test_message_fans_out_wakeups_to_other_two_clients(room):
    posted = room.post("/api/collaboration/v1/messages", headers=auth("gpt"), json={
        "client_message_id": "gpt-msg-0001",
        "content": "Please review this shared task."
    })
    assert posted.status_code == 201
    message_id = posted.json()["id"]

    for target in ("claude", "muse"):
        pending = room.get("/api/collaboration/v1/wakeups", headers=auth(target))
        assert pending.status_code == 200
        assert len(pending.json()["items"]) == 1
        assert pending.json()["items"][0]["message_id"] == message_id
        assert pending.json()["items"][0]["source"] == "gpt"


def test_wakeup_is_private_to_target_and_acknowledgeable(room):
    room.post("/api/collaboration/v1/messages", headers=auth("claude"), json={
        "client_message_id": "claude-msg-0001",
        "content": "I have a finding for the group."
    })
    gpt_items = room.get("/api/collaboration/v1/wakeups", headers=auth("gpt")).json()["items"]
    muse_items = room.get("/api/collaboration/v1/wakeups", headers=auth("muse")).json()["items"]
    assert len(gpt_items) == len(muse_items) == 1

    wake_id = gpt_items[0]["id"]
    ack = room.post("/api/collaboration/v1/wakeups/ack", headers=auth("gpt"),
                    json={"message_id": wake_id})
    assert ack.status_code == 200
    assert room.get("/api/collaboration/v1/wakeups", headers=auth("gpt")).json()["items"] == []
    assert len(room.get("/api/collaboration/v1/wakeups", headers=auth("muse")).json()["items"]) == 1


def test_idempotent_message_does_not_duplicate_wakeups(room):
    payload = {"client_message_id": "muse-msg-0001", "content": "Shared update from Muse."}
    first = room.post("/api/collaboration/v1/messages", headers=auth("muse"), json=payload)
    second = room.post("/api/collaboration/v1/messages", headers=auth("muse"), json=payload)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert len(room.get("/api/collaboration/v1/wakeups", headers=auth("gpt")).json()["items"]) == 1


def test_invalid_client_credentials_are_rejected(room):
    response = room.get("/api/collaboration/v1/messages", headers={
        "X-GhostCorp-Client": "claude",
        "X-GhostCorp-Token": "wrong"
    })
    assert response.status_code == 401
