import json
from pathlib import Path

import pytest

from app.agent_lifecycle import AgentLifecycle
from app.agent_runtime import AgentRuntime
from app.federation import FederationRegistry
from app.rust_worker_protocol import encode_worker_task, validate_worker_task


def _claimed_task(tmp_path):
    db = str(tmp_path / "ghostcorp.db")
    registry = FederationRegistry(db)
    registry.create_division("research-lab", "Research Lab", "")
    agent = registry.create_agent("research-lab", "researcher")
    runtime = AgentRuntime(db)
    lifecycle = AgentLifecycle(db)
    identity = runtime.authenticate(agent["agent_token"])
    lifecycle.register(identity["machine_id"])
    lifecycle.transition(identity["machine_id"], "WORKING", goal="Protocol contract test")
    runtime.enqueue("rust-contract-1", "research-lab", "researcher",
                    "customer-research", {"topic": "open standards"})
    return runtime.claim(identity)


def test_python_agent_claim_matches_rust_worker_wire_contract(tmp_path):
    claimed = _claimed_task(tmp_path)
    assert claimed is not None
    encoded = encode_worker_task(claimed)
    decoded = json.loads(encoded)
    assert decoded == claimed
    assert validate_worker_task(decoded) == claimed


def test_worker_protocol_rejects_extra_fields(tmp_path):
    claimed = _claimed_task(tmp_path)
    claimed["unreviewed_command"] = "not allowed"
    with pytest.raises(ValueError):
        encode_worker_task(claimed)


def test_worker_protocol_rejects_bad_lease(tmp_path):
    claimed = _claimed_task(tmp_path)
    claimed["lease_token"] = "short"
    with pytest.raises(ValueError):
        validate_worker_task(claimed)


def test_worker_protocol_rejects_payload_over_limit(tmp_path):
    claimed = _claimed_task(tmp_path)
    claimed["payload"] = {"data": "x" * (64 * 1024)}
    with pytest.raises(ValueError):
        validate_worker_task(claimed)


def test_shared_rust_fixture_matches_python_contract():
    fixture = Path(__file__).parent / "fixtures" / "worker_task_v1.json"
    task = json.loads(fixture.read_text(encoding="utf-8"))
    assert validate_worker_task(task) == task
    assert json.loads(encode_worker_task(task)) == task
