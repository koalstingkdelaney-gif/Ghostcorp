import pytest
import sqlite3

from app.platform_registry import PlatformRegistry


def test_capability_catalogue_is_trackable_and_not_claimed_live(tmp_path):
    registry = PlatformRegistry(str(tmp_path / "platform.db"))
    items = registry.capabilities()
    assert len(items) == 12
    allowed = {"PLANNED", "IN_PROGRESS", "IMPLEMENTED", "CI_TESTED", "DEVICE_VERIFIED",
               "DEPLOYED", "OPERATIONAL", "BLOCKED", "REGRESSED"}
    assert all(item["status"] in allowed for item in items)
    assert all(isinstance(item["dependencies"], list) for item in items)
    assert all(isinstance(item["permissions"], list) for item in items)
    assert all("last_test" in item and "owner_action" in item for item in items)
    assert {item["slug"]: item["status"] for item in items}["distributed-compute"] == "IN_PROGRESS"


def test_contributor_requires_review_and_token_is_revocable(tmp_path):
    registry = PlatformRegistry(str(tmp_path / "platform.db"))
    pending = registry.enroll(
        "Community workstation",
        "ghostcorp-compute-v1",
        {"cpu_cores": 8, "ram_mb": 16384, "disk_mb": 50000, "gpu": True},
    )
    assert pending["status"] == "PENDING_REVIEW"
    assert registry.authenticate("not-a-token") is None

    approved = registry.approve(pending["node_id"])
    token = approved["node_token"]
    assert registry.authenticate(token)["node_id"] == pending["node_id"]

    heartbeat = registry.heartbeat(
        pending["node_id"], {"cpu_percent": 42, "ram_used_mb": 1024, "paused": False}
    )
    assert heartbeat["metrics"]["cpu_percent"] == 42.0

    registry.revoke(pending["node_id"])
    assert registry.authenticate(token) is None


def test_pending_and_duplicate_approval_are_rejected(tmp_path):
    registry = PlatformRegistry(str(tmp_path / "platform.db"))
    pending = registry.enroll("Contributor", "ghostcorp-compute-v1", {})
    with pytest.raises(LookupError):
        registry.approve("gcnode_missing")
    registry.approve(pending["node_id"])
    with pytest.raises(ValueError):
        registry.approve(pending["node_id"])


def test_resource_metrics_are_persisted_and_capacity_is_labelled(tmp_path):
    registry = PlatformRegistry(str(tmp_path / "platform.db"))
    pending = registry.enroll(
        "Compute donor",
        "ghostcorp-compute-v1",
        {"cpu_cores": 4, "ram_mb": 8192, "disk_mb": 20000, "gpu": False},
    )
    registry.approve(pending["node_id"])
    registry.heartbeat(
        pending["node_id"],
        {"cpu_percent": 25, "ram_used_mb": 2048, "paused": True},
    )
    node = registry.list_nodes()[0]
    assert node["metrics"]["cpu_percent"] == 25.0
    assert node["metrics"]["paused"] is True
    capacity = registry.capacity_snapshot()
    assert capacity["declared_cpu_cores"] == 4
    assert capacity["declared_ram_mb"] == 8192
    assert capacity["nodes_reporting"] == 1
    assert capacity["nodes_paused"] == 1
    assert "not independently verified" in capacity["note"]


def test_enrollment_rejects_invalid_display_name_and_gpu_type(tmp_path):
    registry = PlatformRegistry(str(tmp_path / "platform.db"))
    with pytest.raises(ValueError):
        registry.enroll("  ", "ghostcorp-compute-v1", {})
    with pytest.raises(ValueError):
        registry.enroll("Contributor", "ghostcorp-compute-v1", {"gpu": "yes"})


def test_two_coordinators_cannot_approve_same_node_twice(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    path = str(tmp_path / 'platform.db')
    registry = PlatformRegistry(path)
    node_id = registry.enroll('Node', 'ghostcorp-compute-v1', {})['node_id']
    peers = [PlatformRegistry(path), PlatformRegistry(path)]
    def approve(peer):
        try:
            return peer.approve(node_id)
        except ValueError:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(approve, peers))
    tokens = [item['node_token'] for item in result if item]
    assert len(tokens) == 1
    assert registry.authenticate(tokens[0])['node_id'] == node_id
    registry.revoke(node_id)
    with pytest.raises(ValueError):
        peers[0].approve(node_id)



def test_legacy_capability_schema_is_upgraded_and_partial_states_normalized(tmp_path):
    path = tmp_path / "legacy-platform.db"
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE platform_capabilities(
        slug TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL
    )""")
    conn.execute("""INSERT INTO platform_capabilities
        (slug,title,status,detail,updated_at)
        VALUES('distributed-compute','Opt-in contributor compute registry','PARTIAL','legacy','2026-11-01T00:00:00Z')""")
    conn.execute("""CREATE TABLE compute_contributors(
        node_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
        consent_version TEXT NOT NULL, resources TEXT NOT NULL,
        status TEXT NOT NULL, token_hash TEXT NOT NULL DEFAULT '',
        last_seen TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
    )""")
    conn.commit()
    conn.close()

    registry = PlatformRegistry(str(path))
    capability = next(item for item in registry.capabilities()
                      if item["slug"] == "distributed-compute")
    assert capability["status"] == "IN_PROGRESS"
    assert capability["dependencies"] == []
    assert capability["permissions"] == []
    assert capability["last_test"] == ""
    assert capability["owner_action"]


def test_legacy_unknown_status_is_blocked_and_bad_metadata_is_safe(tmp_path):
    path = tmp_path / "invalid-metadata.db"
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE platform_capabilities(
        slug TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
        dependencies TEXT NOT NULL DEFAULT '[]', permissions TEXT NOT NULL DEFAULT '[]'
    )""")
    conn.execute("""INSERT INTO platform_capabilities
        (slug,title,status,detail,updated_at,dependencies,permissions)
        VALUES('legacy-unknown','Legacy unknown','MAGIC','legacy','2026-11-01T00:00:00Z','not-json','{}')""")
    conn.execute("""CREATE TABLE compute_contributors(
        node_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, consent_version TEXT NOT NULL,
        resources TEXT NOT NULL, status TEXT NOT NULL, token_hash TEXT NOT NULL DEFAULT '',
        last_seen TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
    )""")
    conn.commit()
    conn.close()

    registry = PlatformRegistry(str(path))
    item = next(row for row in registry.capabilities() if row["slug"] == "legacy-unknown")
    assert item["status"] == "BLOCKED"
    assert item["dependencies"] == []
    assert item["permissions"] == []
