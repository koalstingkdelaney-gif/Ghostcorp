from app.agent_runtime import AgentRuntime
from app.federation import FederationRegistry


def setup(tmp_path, **limits):
    db = str(tmp_path / "ghostcorp.db")
    registry = FederationRegistry(db)
    registry.create_division("research-lab", "Research Lab", "")
    registry.create_division("build-lab", "Build Lab", "")
    researcher = registry.create_agent("research-lab", "researcher")
    builder = registry.create_agent("build-lab", "builder")
    runtime = AgentRuntime(db, **limits)
    return runtime, researcher["agent_token"], builder["agent_token"]


def test_global_active_task_limit_rejects_overload(tmp_path):
    runtime, _, _ = setup(tmp_path, max_active_tasks=1)
    assert runtime.enqueue("one", "research-lab", "", "research", {}) == "queued"
    assert runtime.enqueue("two", "build-lab", "", "build", {}) == "capacity_exceeded"
    assert runtime.status()["tasks_total"] == 1


def test_division_limit_isolated_from_other_divisions(tmp_path):
    runtime, _, _ = setup(tmp_path, max_active_tasks=10,
                          max_active_tasks_per_division=1)
    assert runtime.enqueue("research-one", "research-lab", "", "research", {}) == "queued"
    assert runtime.enqueue("research-two", "research-lab", "", "research", {}) == "division_capacity_exceeded"
    assert runtime.enqueue("build-one", "build-lab", "", "build", {}) == "queued"


def test_claimed_work_still_consumes_admission_capacity(tmp_path):
    runtime, researcher_token, _ = setup(tmp_path, max_active_tasks=1)
    agent = runtime.authenticate(researcher_token)
    assert runtime.enqueue("leased", "research-lab", "researcher", "research", {}) == "queued"
    assert runtime.claim(agent) is not None
    assert runtime.enqueue("overflow", "research-lab", "", "research", {}) == "capacity_exceeded"
