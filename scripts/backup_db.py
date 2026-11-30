#!/usr/bin/env python3
"""Create a consistent, encrypted SQLite backup. Never writes plaintext into Git."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def integrity_check(db_path: Path) -> None:
    db_path = Path(db_path)
    if db_path.is_symlink() or not db_path.is_file():
        raise FileNotFoundError("SQLite verification target must be an existing regular file")
    uri = db_path.resolve(strict=True).as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        result = con.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {result}")
    finally:
        con.close()


def snapshot_sqlite(source: Path, destination: Path) -> None:
    source = Path(source)
    destination = Path(destination)
    if source.is_symlink() or not source.is_file():
        raise FileNotFoundError("Database source must be an existing regular file")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("SQLite snapshot destination must not already exist")
    if source.resolve(strict=True) == destination.resolve(strict=False):
        raise ValueError("SQLite snapshot destination must differ from the source")
    uri = source.resolve(strict=True).as_uri() + "?mode=ro"
    src = sqlite3.connect(uri, uri=True)
    dst = sqlite3.connect(str(destination))
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    integrity_check(destination)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_publish(source: Path, destination: Path) -> None:
    """Publish a complete file with private permissions and same-dir rename."""
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix=".ghostcorp-publish-", dir=destination.parent, delete=False
        ) as target:
            temporary = Path(target.name)
            with source.open("rb") as origin:
                shutil.copyfileobj(origin, target)
            target.flush()
            os.fsync(target.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def create_backup(
    source: Path,
    backup_dir: Path,
    recipient: str,
    keep: int = 3,
    identity_file: Path | None = None,
) -> Path:
    if not isinstance(keep, int) or isinstance(keep, bool) or keep < 1:
        raise ValueError("keep must be a positive integer")
    age = shutil.which("age")
    if not age:
        raise RuntimeError("The age encryption utility is required; no plaintext backup was retained.")
    if not recipient.strip():
        raise RuntimeError("Set AGE_RECIPIENT to an owner-controlled age public recipient.")
    if identity_file is not None:
        identity_file = Path(identity_file)
        if identity_file.is_symlink() or not identity_file.is_file():
            raise FileNotFoundError("Age identity must be an existing regular file")
        identity_file = identity_file.resolve(strict=True)
    backup_dir.mkdir(parents=True, exist_ok=True)
    # Microseconds avoid same-second collisions when two scheduled backups overlap.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = backup_dir / f"agency-{stamp}.sqlite.age"

    with tempfile.TemporaryDirectory(prefix="ghostcorp-backup-") as temp:
        plain = Path(temp) / "snapshot.sqlite"
        roundtrip = Path(temp) / "verified.sqlite"
        encrypted = Path(temp) / "snapshot.sqlite.age"
        snapshot_sqlite(source, plain)

        subprocess.run(
            [age, "-r", recipient.strip(), "-o", str(encrypted), str(plain)],
            check=True,
            capture_output=True,
            text=True,
        )
        decrypt_command = [age, "-d"]
        if identity_file is not None:
            decrypt_command.extend(["-i", str(identity_file)])
        decrypt_command.extend(["-o", str(roundtrip), str(encrypted)])
        subprocess.run(
            decrypt_command,
            check=True,
            capture_output=True,
            text=True,
        )
        integrity_check(roundtrip)
        if sha256(plain) != sha256(roundtrip):
            raise RuntimeError("Encrypted backup verification mismatch; refusing to publish backup.")
        manifest = {
            "created_at": stamp,
            "file": output.name,
            "encrypted_bytes": encrypted.stat().st_size,
            "sha256": sha256(encrypted),
            "encryption": "age recipient encryption",
            "restore_verified": True,
        }
        manifest_source = Path(temp) / "manifest.json"
        manifest_source.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        # Publish data first; publish its manifest only after the encrypted
        # object is complete. A crash can leave an unreferenced backup, never
        # a manifest claiming that a partial object is verified.
        _atomic_publish(encrypted, output)
        _atomic_publish(manifest_source, output.with_name(output.name + ".json"))

    backups = sorted(
        backup_dir.glob("agency-*.sqlite.age"),
        key=lambda path: path.stat().st_mtime_ns,
        reverse=True,
    )
    for old in backups[keep:]:
        old.unlink(missing_ok=True)
        old.with_name(old.name + ".json").unlink(missing_ok=True)
    return output


def restore_backup(backup_path: Path, destination: Path, identity_file: Path) -> Path:
    """Decrypt and verify a backup into a new path without overwriting anything."""
    age = shutil.which("age")
    if not age:
        raise RuntimeError("The age encryption utility is required for restore.")
    backup_path = Path(backup_path)
    identity_file = Path(identity_file)
    destination = Path(destination)
    if backup_path.is_symlink() or not backup_path.is_file():
        raise FileNotFoundError("Encrypted backup must be an existing regular file")
    if identity_file.is_symlink() or not identity_file.is_file():
        raise FileNotFoundError("Age identity must be an existing regular file")
    if not destination.name or destination.name in {".", ".."}:
        raise ValueError("restore destination must name a new file")
    parent = destination.parent.resolve(strict=True)
    if not parent.is_dir():
        raise NotADirectoryError("restore destination parent must be a directory")
    final_path = parent / destination.name
    if final_path.exists() or final_path.is_symlink():
        raise FileExistsError("restore destination already exists; refusing to overwrite")
    backup_resolved = backup_path.resolve(strict=True)
    identity_resolved = identity_file.resolve(strict=True)
    if final_path == backup_resolved or final_path == identity_resolved:
        raise ValueError("restore destination must differ from backup and identity files")

    temporary: Path | None = None
    with tempfile.TemporaryDirectory(prefix="ghostcorp-restore-") as temp:
        plaintext = Path(temp) / "restored.sqlite"
        subprocess.run(
            [
                age, "-d", "-i", str(identity_resolved),
                "-o", str(plaintext), str(backup_resolved),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        integrity_check(plaintext)
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=".ghostcorp-restore-", dir=parent, delete=False
            ) as target:
                temporary = Path(target.name)
                with plaintext.open("rb") as source:
                    shutil.copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
            os.chmod(temporary, 0o600)
            # A hard-link publish is atomic and fails if another process has
            # created the destination since the initial existence check.
            os.link(temporary, final_path)
            directory_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    try:
        integrity_check(final_path)
    except Exception:
        final_path.unlink(missing_ok=True)
        raise
    return final_path


def main() -> int:
    source = Path(os.environ.get("AGENCY_DB_PATH", "data/agency.db"))
    backup_dir = Path(os.environ.get("BACKUP_DIR", "backups"))
    recipient = os.environ.get("AGE_RECIPIENT", "")
    try:
        identity_file = os.environ.get("AGE_IDENTITY_FILE", "").strip() or None
        result = create_backup(
            source, backup_dir, recipient,
            identity_file=Path(identity_file) if identity_file else None,
        )
        print(json.dumps({"status": "verified_encrypted_backup", "path": str(result), "sha256": sha256(result)}))
        return 0
    except Exception as exc:
        print(f"BACKUP FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
