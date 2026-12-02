import os
import sqlite3
import stat

import pytest

from app.agent_workspaces import AgentWorkspaceManager
from app.artifact_quarantine import (
    ArtifactPolicyError,
    ArtifactQuarantine,
    ArtifactQuarantineUnavailable,
)


def setup_quarantine(tmp_path, clock=None, max_bytes=1_048_576):
    db = str(tmp_path / "ghostcorp.db")
    workspace_root = tmp_path / "workspaces"
    manager = AgentWorkspaceManager(db, str(workspace_root), clock=clock)
    workspace = manager.create("agent_123", 600)
    quarantine_root = tmp_path / "quarantine"
    quarantine_root.mkdir(mode=0o700)
    quarantine = ArtifactQuarantine(
        db, str(workspace_root), str(quarantine_root),
        clock=clock, max_bytes=max_bytes,
    )
    return manager, workspace, quarantine, workspace_root, quarantine_root


def test_text_artifact_is_hashed_copied_and_kept_quarantined(tmp_path):
    _, workspace, quarantine, workspace_root, quarantine_root = setup_quarantine(tmp_path)
    artifact = workspace_root / workspace["workspace_id"] / "reports" / "build.json"
    artifact.parent.mkdir(mode=0o700)
    artifact.write_text('{"tests": 12, "result": "draft"}', encoding="utf-8")

    result = quarantine.quarantine(workspace["workspace_id"], "reports/build.json")

    assert result["detected_type"] == "JSON_TEXT"
    assert result["status"] == "QUARANTINED"
    assert result["review_required"] is True
    assert result["automatic_release"] is False
    assert "malware_scanner_not_configured" in result["risk_flags"]
    stored = list(quarantine_root.glob("*.bin"))
    assert len(stored) == 1
    assert not list(quarantine_root.glob("*.part"))
    assert stored[0].read_bytes() == artifact.read_bytes()
    assert stat.S_IMODE(stored[0].stat().st_mode) == 0o600
    listed = quarantine.list()
    assert listed[0]["sha256"] == result["sha256"]
    assert "stored_name" not in listed[0]
    assert quarantine.status()["malware_scanner"] == "NOT_CONFIGURED"


def test_archive_and_executable_content_are_flagged_without_extraction(tmp_path):
    _, workspace, quarantine, root, _ = setup_quarantine(tmp_path)
    folder = root / workspace["workspace_id"]
    (folder / "bundle.zip").write_bytes(b"PK\x03\x04fake archive")
    (folder / "program.bin").write_bytes(b"\x7fELF" + b"not-a-real-program")

    archive = quarantine.quarantine(workspace["workspace_id"], "bundle.zip")
    executable = quarantine.quarantine(workspace["workspace_id"], "program.bin")

    assert archive["detected_type"] == "ARCHIVE"
    assert "archive_not_extracted" in archive["risk_flags"]
    assert executable["detected_type"] == "EXECUTABLE_OR_SCRIPT"
    assert "executable_or_script_content" in executable["risk_flags"]
    assert len(list((root.parent / "quarantine").glob("*.bin"))) == 2


def test_symlink_artifacts_and_symlink_directories_are_rejected(tmp_path):
    _, workspace, quarantine, root, _ = setup_quarantine(tmp_path)
    folder = root / workspace["workspace_id"]
    outside = tmp_path / "outside.txt"
    outside.write_text("not inside workspace", encoding="utf-8")
    (folder / "linked.txt").symlink_to(outside)
    outside_dir = tmp_path / "outside-dir"
    outside_dir.mkdir()
    (outside_dir / "payload.txt").write_text("external", encoding="utf-8")
    (folder / "linked-dir").symlink_to(outside_dir, target_is_directory=True)

    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], "linked.txt")
    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], "linked-dir/payload.txt")


@pytest.mark.parametrize("name", [
    "../outside.txt", "/etc/passwd", ".hidden", "reports/../secret",
    "reports/./file.txt", "reports//file.txt", "reports/",
])
def test_unsafe_artifact_names_are_rejected(tmp_path, name):
    _, workspace, quarantine, _, _ = setup_quarantine(tmp_path)
    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], name)


def test_expired_workspace_cannot_supply_artifacts(tmp_path):
    clock = [1000]
    _, workspace, quarantine, root, _ = setup_quarantine(tmp_path, clock=lambda: clock[0])
    (root / workspace["workspace_id"] / "result.txt").write_text("result", encoding="utf-8")
    clock[0] = 1601
    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], "result.txt")


def test_size_limit_and_hardlinks_are_rejected(tmp_path):
    _, workspace, quarantine, root, _ = setup_quarantine(tmp_path, max_bytes=4)
    folder = root / workspace["workspace_id"]
    (folder / "large.txt").write_bytes(b"12345")
    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], "large.txt")
    assert list((tmp_path / "quarantine").iterdir()) == []

    outside = tmp_path / "outside-hardlink.txt"
    outside.write_text("data", encoding="utf-8")
    os.link(outside, folder / "linked-file.txt")
    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], "linked-file.txt")


def test_missing_configuration_fails_closed(tmp_path):
    quarantine = ArtifactQuarantine(str(tmp_path / "empty.db"))
    assert quarantine.status()["enabled"] is False
    with pytest.raises(ArtifactQuarantineUnavailable):
        quarantine.quarantine("ws_" + "a" * 32, "artifact.txt")


def test_quarantine_root_must_be_existing_private_directory(tmp_path):
    _, workspace, quarantine, root, quarantine_root = setup_quarantine(tmp_path)
    (root / workspace["workspace_id"] / "result.txt").write_text("result", encoding="utf-8")
    quarantine_root.chmod(0o755)
    assert quarantine.status()["enabled"] is False
    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], "result.txt")


def test_quarantine_root_symlink_is_rejected(tmp_path):
    _, workspace, quarantine, root, quarantine_root = setup_quarantine(tmp_path)
    (root / workspace["workspace_id"] / "result.txt").write_text("result", encoding="utf-8")
    real = tmp_path / "real-quarantine"
    real.mkdir(mode=0o700)
    quarantine_root.rmdir()
    quarantine_root.symlink_to(real, target_is_directory=True)
    assert quarantine.status()["enabled"] is False
    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], "result.txt")


def test_special_fifo_artifact_is_rejected_without_blocking(tmp_path):
    _, workspace, quarantine, root, _ = setup_quarantine(tmp_path)
    fifo = root / workspace["workspace_id"] / "named-pipe"
    os.mkfifo(fifo)
    with pytest.raises(ArtifactPolicyError):
        quarantine.quarantine(workspace["workspace_id"], "named-pipe")


@pytest.mark.parametrize(("payload", "suffix", "expected"), [
    (b"\x7fELF" + b"binary", ".bin", "EXECUTABLE_OR_SCRIPT"),
    (b"MZ" + b"binary", ".bin", "EXECUTABLE_OR_SCRIPT"),
    (b"PK\x03\x04" + b"zip", ".zip", "ARCHIVE"),
    (b"\x1f\x8b" + b"gzip", ".gz", "ARCHIVE"),
    (b"7z\xbc\xaf\x27\x1c" + b"archive", ".7z", "ARCHIVE"),
    (b"Rar!\x1a\x07" + b"archive", ".rar", "ARCHIVE"),
    (b"\x00" * 257 + b"ustar" + b"\x00" * 250, ".tar", "ARCHIVE"),
    (b"%PDF-1.7\n", ".pdf", "PDF_DOCUMENT"),
    (b"\x89PNG\r\n\x1a\n" + b"image", ".png", "IMAGE"),
    (b"\xff\xd8\xff" + b"image", ".jpg", "IMAGE"),
    (b"GIF89a" + b"image", ".gif", "IMAGE"),
    (b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP", ".webp", "IMAGE"),
    (b"text\x00binary", ".dat", "UNKNOWN_BINARY"),
    (b"\\x7fELF", ".bin", "TEXT_UNTYPED"),
])
def test_inspector_classifies_real_binary_signatures(payload, suffix, expected):
    from app.artifact_quarantine import _inspect_bytes

    assert _inspect_bytes(payload, "sample" + suffix)["detected_type"] == expected


def _quarantine_review_fixture(tmp_path):
    _, workspace, quarantine, root, _ = setup_quarantine(tmp_path)
    artifact = root / workspace["workspace_id"] / "review.txt"
    artifact.write_text("synthetic review fixture", encoding="utf-8")
    result = quarantine.quarantine(workspace["workspace_id"], "review.txt")
    return quarantine, result


@pytest.mark.parametrize("decision", ["REJECTED", "APPROVED_FOR_MANUAL_EXPORT"])
def test_owner_review_decision_is_recorded_once_without_releasing_artifact(tmp_path, decision):
    quarantine, artifact = _quarantine_review_fixture(tmp_path)

    result = quarantine.decide(artifact["artifact_id"], decision, actor="owner_admin")

    assert result["decision"] == decision
    assert result["previous_status"] == "QUARANTINED"
    assert result["status"] == decision
    assert result["artifact_sha256"] == artifact["sha256"]
    assert result["idempotent"] is False
    assert result["automatic_release"] is False
    assert result["export_performed"] is False
    assert quarantine.list()[0]["status"] == decision
    assert quarantine.list()[0]["review_required"] is False
    assert quarantine.list()[0]["automatic_release"] is False
    history = quarantine.decision_history(artifact["artifact_id"])
    assert len(history) == 1
    assert history[0]["artifact_sha256"] == artifact["sha256"]
    assert "stored_name" not in history[0]
    assert "artifact_name" not in history[0]


def test_repeated_same_decision_is_idempotent_and_does_not_append_history(tmp_path):
    quarantine, artifact = _quarantine_review_fixture(tmp_path)

    first = quarantine.decide(artifact["artifact_id"], "REJECTED")
    second = quarantine.decide(artifact["artifact_id"], "REJECTED")

    assert first["idempotent"] is False
    assert second["idempotent"] is True
    assert first["created_at"] == second["created_at"]
    assert len(quarantine.decision_history(artifact["artifact_id"])) == 1


def test_terminal_artifact_decision_cannot_be_changed(tmp_path):
    quarantine, artifact = _quarantine_review_fixture(tmp_path)
    quarantine.decide(artifact["artifact_id"], "REJECTED")

    with pytest.raises(ArtifactPolicyError, match="cannot be changed"):
        quarantine.decide(artifact["artifact_id"], "APPROVED_FOR_MANUAL_EXPORT")


def test_decision_ledger_rows_are_immutable(tmp_path):
    quarantine, artifact = _quarantine_review_fixture(tmp_path)
    quarantine.decide(artifact["artifact_id"], "REJECTED")

    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        quarantine.conn.execute(
            "UPDATE artifact_review_decisions SET actor='tampered' WHERE artifact_id=?",
            (artifact["artifact_id"],),
        )
    quarantine.conn.rollback()
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        quarantine.conn.execute(
            "DELETE FROM artifact_review_decisions WHERE artifact_id=?",
            (artifact["artifact_id"],),
        )
    quarantine.conn.rollback()


def test_decision_rejects_unknown_artifact_and_invalid_decision(tmp_path):
    quarantine = ArtifactQuarantine(str(tmp_path / "empty.db"))

    with pytest.raises(ArtifactPolicyError, match="unsupported"):
        quarantine.decide("gca_" + "a" * 32, "PUBLISHED")
    with pytest.raises(LookupError, match="not found"):
        quarantine.decide("gca_" + "a" * 32, "REJECTED")
