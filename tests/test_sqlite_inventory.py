import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from app.sqlite_inventory import SQLiteInventoryError, inventory_sqlite


def _database(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.executescript("""
        PRAGMA user_version=7;
        PRAGMA application_id=1234;
        CREATE TABLE divisions (
            id INTEGER PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE
        );
        CREATE TABLE agents (
            id INTEGER PRIMARY KEY,
            division_id INTEGER NOT NULL REFERENCES divisions(id),
            status TEXT NOT NULL DEFAULT 'PROVISIONED'
        );
        CREATE INDEX idx_agents_status ON agents(status);
        INSERT INTO divisions(slug) VALUES ('research-lab');
        INSERT INTO agents(division_id, status) VALUES (1, 'PROVISIONED');
    """)
    connection.commit()
    connection.close()


def test_inventory_reports_schema_and_counts_without_row_values(tmp_path):
    path = tmp_path / "ghostcorp.sqlite"
    _database(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    result = inventory_sqlite(path)

    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert result["read_only"] is True
    assert result["writes_performed"] is False
    assert result["path_redacted"] is True
    assert str(path) not in json.dumps(result)
    assert result["user_version"] == 7
    assert result["application_id"] == 1234
    assert result["sqlite_quick_check"] == "ok"
    tables = {table["name"]: table for table in result["tables"]}
    assert tables["divisions"]["row_count"] == 1
    assert tables["agents"]["row_count"] == 1
    assert tables["agents"]["foreign_keys"][0]["table"] == "divisions"
    assert tables["agents"]["indexes"][0]["name"] == "idx_agents_status"
    assert "research-lab" not in json.dumps(result)
    status = tables["agents"]["status_values"][0]
    assert status["column"] == "status"
    assert status["values"] == [{
        "sqlite_type": "text", "row_count": 1, "value": "PROVISIONED"
    }]
    assert before == after


def test_inventory_fingerprint_is_deterministic_for_same_database(tmp_path):
    path = tmp_path / "fingerprint.sqlite"
    _database(path)
    first = inventory_sqlite(path)
    second = inventory_sqlite(path)
    assert first["database_fingerprint_sha256"] == second["database_fingerprint_sha256"]


def test_inventory_fingerprint_changes_when_aggregate_count_changes(tmp_path):
    path = tmp_path / "count.sqlite"
    _database(path)
    first = inventory_sqlite(path)
    connection = sqlite3.connect(path)
    connection.execute("INSERT INTO divisions(slug) VALUES ('build-lab')")
    connection.commit()
    connection.close()
    second = inventory_sqlite(path)
    assert first["database_fingerprint_sha256"] != second["database_fingerprint_sha256"]


def test_inventory_never_creates_a_missing_database(tmp_path):
    path = tmp_path / "missing.sqlite"
    with pytest.raises(SQLiteInventoryError, match="does not exist"):
        inventory_sqlite(path)
    assert not path.exists()


def test_inventory_rejects_memory_and_symlink_paths(tmp_path):
    with pytest.raises(SQLiteInventoryError, match="file-backed"):
        inventory_sqlite(":memory:")
    path = tmp_path / "real.sqlite"
    _database(path)
    link = tmp_path / "linked.sqlite"
    link.symlink_to(path)
    with pytest.raises(SQLiteInventoryError, match="symbolic-link"):
        inventory_sqlite(link)


def test_inventory_does_not_modify_database(tmp_path):
    path = tmp_path / "readonly.sqlite"
    _database(path)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.commit()
    connection.close()
    before = path.read_bytes()
    inventory_sqlite(path)
    assert path.read_bytes() == before



def test_inventory_reports_status_counts_and_redacts_non_enum_values(tmp_path):
    path = tmp_path / "status-values.sqlite"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE agent_tasks (status TEXT)")
    connection.executemany(
        "INSERT INTO agent_tasks(status) VALUES (?)",
        [("queued",), ("queued",), ("secret value must not appear",), ("x" * 90,)],
    )
    connection.commit()
    connection.close()

    result = inventory_sqlite(path)
    summary = result["tables"][0]["status_values"][0]
    assert summary["column"] == "status"
    assert summary["distinct_value_count"] == 3
    safe = [item for item in summary["values"] if item.get("value") == "queued"]
    assert safe == [{
        "sqlite_type": "text", "row_count": 2, "value": "queued"
    }]
    serialized = json.dumps(result)
    assert "secret value must not appear" not in serialized
    assert "x" * 90 not in serialized
    assert serialized.count("[REDACTED_NON_ENUM]") == 2
