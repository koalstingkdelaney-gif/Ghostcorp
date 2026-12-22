from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.agent_runtime import AgentRuntime
from app.federation import FederationRegistry
from app.ghostmind import GhostMindStore, build_ghostmind_router


class Audit:
    def __init__(self):
        self.events = []

    def log(self, actor, action, detail=""):
        self.events.append((actor, action, detail))


def setup(tmp_path):
    db = str(tmp_path / "ghostmind.db")
    federation = FederationRegistry(db)
    federation.create_division("research-lab", "Research Lab", "Idea research")
    runtime = AgentRuntime(db)
    ideas = GhostMindStore(db)
    audit = Audit()
    app = FastAPI()
    app.include_router(build_ghostmind_router(
        ideas, runtime, federation, audit,
        lambda: True, lambda: None, lambda: False,
    ))
    return TestClient(app), ideas, runtime, audit


def test_capture_requires_explicit_storage_consent(tmp_path):
    client, _, _, _ = setup(tmp_path)
    response = client.post("/api/ghostmind/ideas", json={
        "capture_kind": "text", "content": "Build a private VR workspace"
    })
    assert response.status_code == 422


def test_capture_persists_private_idea_and_classifies_intent(tmp_path):
    client, ideas, _, audit = setup(tmp_path)
    response = client.post("/api/ghostmind/ideas", json={
        "capture_kind": "voice_transcript",
        "content": "Build a better GhostCorp VR command center",
        "consent_to_store": True,
    })
    assert response.status_code == 200
    item = response.json()
    assert item["intent"] == "build"
    assert item["status"] == "CAPTURED"
    assert ideas.get(item["id"])["content"].startswith("Build")
    assert audit.events[0][1] == "ghostmind_idea_captured"


def test_neural_event_requires_confidence_and_stores_decoded_metadata_only(tmp_path):
    client, ideas, _, _ = setup(tmp_path)
    missing = client.post("/api/ghostmind/ideas", json={
        "capture_kind": "neural_event", "content": "trained focus command",
        "consent_to_store": True,
    })
    assert missing.status_code == 422
    accepted = client.post("/api/ghostmind/ideas", json={
        "capture_kind": "neural_event", "content": "trained focus command",
        "signal_confidence": 0.82, "source_device": "prototype-eeg",
        "consent_to_store": True,
    })
    assert accepted.status_code == 200
    item = ideas.get(accepted.json()["id"])
    assert item["signal_confidence"] == 0.82
    assert "raw_signal" not in item


def test_dispatch_creates_idempotent_sandbox_queue_task(tmp_path):
    client, _, runtime, audit = setup(tmp_path)
    created = client.post("/api/ghostmind/ideas", json={
        "capture_kind": "text", "content": "Research a new business opportunity",
        "consent_to_store": True,
    }).json()
    dispatched = client.post(f"/api/ghostmind/ideas/{created['id']}/dispatch", json={})
    assert dispatched.status_code == 200
    result = dispatched.json()
    assert result["execution_mode"] == "sandbox_only"
    assert result["approval_required"] is True
    task = runtime.tasks()[0]
    assert task["task_type"] == "research_summary"
    assert task["required_role"] == "researcher"
    payload_row = runtime.conn.execute(
        "SELECT payload FROM agent_tasks WHERE task_key=?", (task["task_key"],)
    ).fetchone()
    payload = __import__("json").loads(payload_row["payload"])
    assert payload["privacy_class"] == "internal"
    assert "Idea: Research a new business opportunity" in payload["prompt"]
    assert payload["execution_mode"] == "sandbox_only"
    assert task["division_slug"] == "research-lab"
    assert task["status"] == "queued"
    assert task["result"] == {}
    listed = client.get("/api/ghostmind/ideas").json()["items"][0]
    assert listed["task_status"] == "queued"
    assert listed["task_result"] is None
    assert audit.events[-1][1] == "ghostmind_idea_dispatched"


def test_idea_cannot_be_dispatched_twice(tmp_path):
    client, _, _, _ = setup(tmp_path)
    created = client.post("/api/ghostmind/ideas", json={
        "capture_kind": "text", "content": "Plan an internal research project",
        "consent_to_store": True,
    }).json()
    path = f"/api/ghostmind/ideas/{created['id']}/dispatch"
    assert client.post(path, json={}).status_code == 200
    assert client.post(path, json={}).status_code == 409


def test_status_does_not_claim_thought_decoding_or_model_execution(tmp_path):
    client, _, _, _ = setup(tmp_path)
    status = client.get("/api/ghostmind/status").json()
    assert status["thought_decoding"] == "NOT_AVAILABLE"
    assert status["model_execution"] == "OPTIONAL_LOCAL_WORKER_ONLY"
    assert status["model_gateway_default"] == "DISABLED"
    assert status["raw_neural_signal_storage"] is False
    assert status["default_spend_usd"] == 0


def test_blank_and_public_capture_are_rejected(tmp_path):
    client, _, _, _ = setup(tmp_path)
    blank = client.post("/api/ghostmind/ideas", json={
        "capture_kind": "text", "content": "   ", "consent_to_store": True,
    })
    assert blank.status_code == 422
    public = client.post("/api/ghostmind/ideas", json={
        "capture_kind": "text", "content": "private thought",
        "privacy_class": "public", "consent_to_store": True,
    })
    assert public.status_code == 422


def test_concurrent_idea_capture_serializes_shared_sqlite_connection(tmp_path):
    store = GhostMindStore(str(tmp_path / "concurrent.db"))
    with ThreadPoolExecutor(max_workers=8) as pool:
        items = list(pool.map(
            lambda i: store.capture("text", f"idea {i}", "internal"),
            range(24),
        ))
    assert len({item["id"] for item in items}) == 24
    assert len(store.list(100)) == 24
