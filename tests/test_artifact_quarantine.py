import os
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



def test_recovery_report_detects_partial_orphan_and_missing_metadata_without_mutation(tmp_path):
    _, workspace, quarantine, root, quarantine_root = setup_quarantine(tmp_path)
    source = root / workspace["workspace_id"] / "report.txt"
    source.write_text("recorded artifact", encoding="utf-8")
    stored = quarantine.quarantine(workspace["workspace_id"], "report.txt")
    recorded_path = quarantine_root / (stored["artifact_id"] + ".bin")

    partial = quarantine_root / ("gca_" + "a" * 32 + ".part")
    partial.write_bytes(b"unfinished")
    orphan = quarantine_root / ("gca_" + "b" * 32 + ".bin")
    orphan.write_bytes(b"unregistered")
    recorded_path.unlink()

    before = sorted((p.name, p.read_bytes()) for p in quarantine_root.iterdir())
    report = quarantine.recovery_report()
    after = sorted((p.name, p.read_bytes()) for p in quarantine_root.iterdir())

    assert report["mode"] == "READ_ONLY_RECONCILIATION"
    assert report["read_only"] is True
    assert report["automatic_repair"] is False
    assert report["automatic_deletion"] is False
    assert report["counts"]["interrupted_partial"] == 1
    assert report["counts"]["orphan_final_object"] == 1
    assert report["counts"]["missing_metadata_object"] == 1
    assert {item["state"] for item in report["items"]} >= {
        "INTERRUPTED_PARTIAL", "ORPHAN_FINAL_OBJECT", "MISSING_QUARANTINE_OBJECT"
    }
    assert before == after


def test_recovery_report_flags_unsafe_symlink_without_following_it(tmp_path):
    _, _, quarantine, _, quarantine_root = setup_quarantine(tmp_path)
    outside = tmp_path / "outside"
    outside.write_text("do not read", encoding="utf-8")
    link = quarantine_root / ("gca_" + "c" * 32 + ".part")
    link.symlink_to(outside)

    report = quarantine.recovery_report()

    assert report["counts"]["unsafe_entry"] == 1
    assert any(item["state"] == "UNSAFE_ENTRY" for item in report["items"])
    assert outside.read_text(encoding="utf-8") == "do not read"


def test_recovery_report_is_bounded_and_rejects_non_integer_limit(tmp_path):
    _, _, quarantine, _, quarantine_root = setup_quarantine(tmp_path)
    for index in range(4):
        (quarantine_root / (f"gca_{index:032x}.part")).write_bytes(b"partial")

    report = quarantine.recovery_report(limit=2)
    assert report["finding_limit"] == 2
    assert len(report["items"]) == 2
    with pytest.raises(ValueError):
        quarantine.recovery_report("all")
    with pytest.raises(ValueError):
        quarantine.recovery_report(hash_budget_bytes=-1)


def test_recovery_report_classifies_partial_files_by_age(tmp_path):
    now = 1_800_000_000
    _, _, quarantine, _, quarantine_root = setup_quarantine(
        tmp_path, clock=lambda: now
    )
    stale = quarantine_root / ("gca_" + "d" * 32 + ".part")
    recent = quarantine_root / ("gca_" + "e" * 32 + ".part")
    stale.write_bytes(b"interrupted")
    recent.write_bytes(b"interrupted")
    os.utime(stale, (now - 7200, now - 7200))
    os.utime(recent, (now - 60, now - 60))

    report = quarantine.recovery_report(partial_stale_after_seconds=3600)

    states = {item["state"]: item["age_seconds"] for item in report["items"]}
    assert states["STALE_PARTIAL"] == 7200
    assert states["RECENT_PARTIAL"] == 60
    assert report["counts"]["stale_partial"] == 1
    assert report["counts"]["recent_partial"] == 1


def test_recovery_report_verifies_sha256_and_detects_same_size_tampering(tmp_path):
    _, workspace, quarantine, root, quarantine_root = setup_quarantine(tmp_path)
    source = root / workspace["workspace_id"] / "integrity.txt"
    source.write_bytes(b"integrity-check")
    stored = quarantine.quarantine(workspace["workspace_id"], "integrity.txt")
    object_path = quarantine_root / (stored["artifact_id"] + ".bin")

    verified = quarantine.recovery_report()
    assert verified["counts"]["hash_verified"] == 1
    assert verified["counts"]["sha256_mismatch"] == 0

    object_path.write_bytes(b"X" * len(b"integrity-check"))
    tampered = quarantine.recovery_report()
    assert tampered["counts"]["sha256_mismatch"] == 1
    assert any(item["state"] == "SHA256_MISMATCH" for item in tampered["items"])


def test_recovery_report_hashing_respects_total_byte_budget(tmp_path):
    _, workspace, quarantine, root, _ = setup_quarantine(tmp_path)
    folder = root / workspace["workspace_id"]
    for name in ("first.txt", "second.txt"):
        (folder / name).write_bytes(b"123456")
        quarantine.quarantine(workspace["workspace_id"], name)

    report = quarantine.recovery_report(hash_budget_bytes=6)

    assert report["hash_bytes_used"] == 6
    assert report["counts"]["hash_verified"] == 1
    assert report["counts"]["hash_skipped_budget"] == 1
    assert any(item["state"] == "HASH_BUDGET_EXHAUSTED" for item in report["items"])
