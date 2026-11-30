import json
import os
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

from scripts import backup_db
from scripts.backup_db import integrity_check, restore_backup, snapshot_sqlite


def _database(path: Path, value: str = "checkpoint") -> None:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)")
    con.execute("INSERT INTO notes(body) VALUES (?)", (value,))
    con.commit()
    con.close()


def test_snapshot_sqlite_is_consistent_and_readable(tmp_path: Path):
    source = tmp_path / "source.db"
    snapshot = tmp_path / "snapshot.db"
    _database(source)

    snapshot_sqlite(source, snapshot)
    integrity_check(snapshot)
    restored = sqlite3.connect(snapshot)
    try:
        assert restored.execute("SELECT body FROM notes").fetchone()[0] == "checkpoint"
    finally:
        restored.close()


def test_atomic_publish_replaces_complete_file_with_private_mode(tmp_path: Path):
    source = tmp_path / "payload"
    destination = tmp_path / "backup.age"
    source.write_bytes(b"complete encrypted payload")
    destination.write_bytes(b"old")
    backup_db._atomic_publish(source, destination)
    assert destination.read_bytes() == source.read_bytes()
    assert destination.stat().st_mode & 0o777 == 0o600
    assert not list(tmp_path.glob(".ghostcorp-publish-*"))


def test_create_backup_publishes_encrypted_file_and_manifest_atomically(tmp_path: Path, monkeypatch):
    source = tmp_path / "source.db"
    backup_dir = tmp_path / "backups"
    _database(source, "restore me")
    monkeypatch.setattr(backup_db.shutil, "which", lambda _: "/fake/age")

    def fake_age(command, check, capture_output, text):
        assert check and capture_output and text
        output = Path(command[command.index("-o") + 1])
        source_file = Path(command[-1])
        if "-r" in command:
            output.write_bytes(b"FAKE-ENCRYPTED:" + source_file.read_bytes())
        else:
            output.write_bytes(source_file.read_bytes().removeprefix(b"FAKE-ENCRYPTED:"))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(backup_db.subprocess, "run", fake_age)
    result = backup_db.create_backup(source, backup_dir, "age1testrecipient")
    manifest_path = result.with_name(result.name + ".json")
    manifest = json.loads(manifest_path.read_text())
    assert result.read_bytes().startswith(b"FAKE-ENCRYPTED:")
    assert manifest["file"] == result.name
    assert manifest["restore_verified"] is True
    assert manifest["sha256"] == backup_db.sha256(result)
    assert result.stat().st_mode & 0o777 == 0o600
    assert manifest_path.stat().st_mode & 0o777 == 0o600


def test_create_backup_rejects_invalid_retention(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(backup_db.shutil, "which", lambda _: "/fake/age")
    with pytest.raises(ValueError, match="positive integer"):
        backup_db.create_backup(tmp_path / "missing.db", tmp_path / "backups", "age1test", keep=0)



def test_snapshot_refuses_existing_destination(tmp_path: Path):
    source = tmp_path / "source.db"
    snapshot = tmp_path / "snapshot.db"
    _database(source)
    snapshot.write_bytes(b"do not overwrite")
    with pytest.raises(FileExistsError, match="must not already exist"):
        snapshot_sqlite(source, snapshot)
    assert snapshot.read_bytes() == b"do not overwrite"


@pytest.mark.skipif(
    not shutil.which("age") or not shutil.which("age-keygen"),
    reason="age and age-keygen are installed in the repository CI workflow",
)
def test_real_age_backup_restores_to_new_path_without_mutating_source(tmp_path: Path):
    identity = tmp_path / "ci-test.agekey"
    subprocess.run(
        ["age-keygen", "-o", str(identity)],
        check=True,
        capture_output=True,
        text=True,
    )
    match = re.search(r"^# public key: (age1[^\s]+)$", identity.read_text(), re.MULTILINE)
    assert match, "age-keygen did not write a public recipient"
    recipient = match.group(1)

    source = tmp_path / "active-source.db"
    backup_dir = tmp_path / "backups"
    _database(source, "synthetic restore checkpoint")
    source_before = source.read_bytes()
    source_hash = backup_db.sha256(source)

    encrypted = backup_db.create_backup(
        source, backup_dir, recipient, keep=1, identity_file=identity
    )
    restore_dir = tmp_path / "isolated-restore"
    restore_dir.mkdir()
    destination = restore_dir / "restored.db"
    restored = restore_backup(encrypted, destination, identity)

    assert restored == destination
    assert backup_db.sha256(source) == source_hash
    assert source.read_bytes() == source_before
    assert destination.stat().st_mode & 0o777 == 0o600
    integrity_check(destination)
    connection = sqlite3.connect(destination)
    try:
        assert connection.execute("SELECT body FROM notes").fetchone()[0] == "synthetic restore checkpoint"
    finally:
        connection.close()

    destination.write_bytes(b"owner data")
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        restore_backup(encrypted, destination, identity)
    assert destination.read_bytes() == b"owner data"
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        restore_backup(encrypted, source, identity)
    assert source.read_bytes() == source_before


@pytest.mark.skipif(
    not shutil.which("age") or not shutil.which("age-keygen"),
    reason="age and age-keygen are installed in the repository CI workflow",
)
def test_failed_age_restore_never_creates_destination_or_changes_source(tmp_path: Path):
    identity = tmp_path / "ci-test.agekey"
    subprocess.run(
        ["age-keygen", "-o", str(identity)],
        check=True,
        capture_output=True,
        text=True,
    )
    invalid_backup = tmp_path / "invalid.sqlite.age"
    invalid_backup.write_bytes(b"not an age file")
    source = tmp_path / "active-source.db"
    _database(source, "still active")
    before = source.read_bytes()
    destination = tmp_path / "restore" / "must-not-exist.db"
    destination.parent.mkdir()

    with pytest.raises(subprocess.CalledProcessError):
        restore_backup(invalid_backup, destination, identity)
    assert not destination.exists()
    assert source.read_bytes() == before
