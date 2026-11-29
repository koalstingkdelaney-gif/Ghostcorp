"""Bounded, non-executing quarantine for artifacts produced in agent workspaces.

Artifacts are copied into a private directory, hashed and classified by a small
built-in content inspector. Nothing is extracted, rendered, executed, promoted,
or described as malware-free. A real malware scanner is not configured here.
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
import threading
import time
from pathlib import Path

from .workload_governance import WorkloadPolicyError, validate_artifact_name

_WORKSPACE_ID = re.compile(r"^ws_[a-f0-9]{32}$")
_ARTIFACT_ID = "gca_"
_DEFAULT_MAX_BYTES = 1_048_576
_RECOVERY_SCAN_LIMIT = 5000
_RECOVERY_PARTIAL_STALE_SECONDS = 3600
_RECOVERY_HASH_BYTE_BUDGET = 50 * 1024 * 1024
_RECOVERY_HASH_CHUNK_BYTES = 64 * 1024
_ALLOWED_TEXT = {".txt", ".md", ".csv", ".log", ".json"}
_SCRIPT_SUFFIXES = {".py", ".js", ".mjs", ".cjs", ".sh", ".bash", ".bat", ".cmd", ".ps1", ".html", ".htm"}
_ARCHIVE_MAGICS = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08",
                   b"\x1f\x8b", b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07")


class ArtifactPolicyError(ValueError):
    """An artifact or filesystem path violates quarantine policy."""


class ArtifactQuarantineUnavailable(RuntimeError):
    """Quarantine is not configured or its prerequisites are unavailable."""


def _inspect_bytes(data, artifact_name):
    """Classify content without parsing archives or executing/rendering it."""
    suffix = Path(artifact_name).suffix.lower()
    flags = ["malware_scanner_not_configured"]
    if data.startswith((b"\x7fELF", b"MZ")) or data.startswith(b"#!") or suffix in _SCRIPT_SUFFIXES:
        detected = "EXECUTABLE_OR_SCRIPT"
        flags.append("executable_or_script_content")
    elif data.startswith(_ARCHIVE_MAGICS) or (len(data) > 262 and data[257:262] == b"ustar"):
        detected = "ARCHIVE"
        flags.append("archive_not_extracted")
    elif data.startswith(b"%PDF-"):
        detected = "PDF_DOCUMENT"
        flags.append("binary_document_not_scanned")
    elif data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff") or data.startswith((b"GIF87a", b"GIF89a")) or (data.startswith(b"RIFF") and data[8:12] == b"WEBP"):
        detected = "IMAGE"
        flags.append("binary_image_not_scanned")
    else:
        try:
            text = data.decode("utf-8")
            if "\x00" in text:
                raise UnicodeDecodeError("utf-8", data, 0, 1, "NUL byte")
        except UnicodeDecodeError:
            detected = "UNKNOWN_BINARY"
            flags.append("unknown_binary_format")
        else:
            if suffix == ".json":
                try:
                    json.loads(text)
                    detected = "JSON_TEXT"
                except (ValueError, TypeError):
                    detected = "TEXT_UNTYPED"
                    flags.append("malformed_json")
            elif suffix in _ALLOWED_TEXT:
                detected = "TEXT"
            else:
                detected = "TEXT_UNTYPED"
                flags.append("unrecognized_text_extension")
    return {"detected_type": detected, "risk_flags": flags,
            "review_required": True, "automatic_release": False}


class ArtifactQuarantine:
    """Copy bounded regular files from active workspaces into private quarantine."""

    def __init__(self, db_path, workspace_root=None, quarantine_root=None,
                 clock=None, max_bytes=_DEFAULT_MAX_BYTES):
        if not isinstance(max_bytes, int) or not 1 <= max_bytes <= 10_485_760:
            raise ValueError("artifact size limit must be between 1 byte and 10 MiB")
        self.workspace_root = Path(workspace_root).expanduser().absolute() if workspace_root else None
        self.quarantine_root = Path(quarantine_root).expanduser().absolute() if quarantine_root else None
        self.clock = clock or time.time
        self.max_bytes = max_bytes
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=10)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=10000")
        self.conn.execute("""CREATE TABLE IF NOT EXISTS quarantined_artifacts (
            artifact_id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            artifact_name TEXT NOT NULL,
            stored_name TEXT NOT NULL UNIQUE,
            sha256 TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            detected_type TEXT NOT NULL,
            risk_flags TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )""")
        self.conn.commit()

    @staticmethod
    def _private_directory_ready(path):
        if path is None:
            return False
        try:
            info = path.lstat()
        except OSError:
            return False
        return (stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                and not (stat.S_IMODE(info.st_mode) & 0o077))

    def status(self):
        configured = bool(self.workspace_root and self.quarantine_root)
        workspace_ready = self._private_directory_ready(self.workspace_root)
        quarantine_ready = self._private_directory_ready(self.quarantine_root)
        return {
            "enabled": configured and workspace_ready and quarantine_ready,
            "configured": configured,
            "workspace_root_ready": workspace_ready,
            "quarantine_root_ready": quarantine_ready,
            "workspace_root_configured": bool(self.workspace_root),
            "quarantine_root_configured": bool(self.quarantine_root),
            "max_file_bytes": self.max_bytes,
            "malware_scanner": "NOT_CONFIGURED",
            "automatic_extraction": False,
            "automatic_execution": False,
            "automatic_release": False,
            "note": "Quarantined files remain private and pending review; built-in inspection is not antivirus scanning.",
        }

    @staticmethod
    def _directory_flags():
        if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
            raise ArtifactQuarantineUnavailable("safe no-follow directory operations are unavailable on this host")
        return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    def _open_directory(self, path, create=False):
        if path is None:
            raise ArtifactQuarantineUnavailable("workspace and quarantine roots must both be configured")
        if create:
            path.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            info = path.lstat()
        except FileNotFoundError as exc:
            raise ArtifactQuarantineUnavailable("configured directory does not exist") from exc
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise ArtifactPolicyError("configured root must be a real directory")
        if stat.S_IMODE(info.st_mode) & 0o077:
            raise ArtifactPolicyError("configured root permissions must be private (0700 or stricter)")
        try:
            return os.open(str(path), self._directory_flags())
        except OSError as exc:
            raise ArtifactPolicyError("configured root could not be opened without following links") from exc

    def _open_workspace_file(self, workspace_id, artifact_name):
        if not isinstance(workspace_id, str) or not _WORKSPACE_ID.fullmatch(workspace_id):
            raise ArtifactPolicyError("invalid workspace identity")
        if not isinstance(artifact_name, str) or artifact_name.startswith("/") or artifact_name.endswith("/") or "//" in artifact_name or any(part in {"", ".", ".."} for part in artifact_name.split("/")):
            raise ArtifactPolicyError("artifact path must be a strict relative path")
        try:
            safe_name = validate_artifact_name(artifact_name)
        except WorkloadPolicyError as exc:
            raise ArtifactPolicyError(str(exc)) from exc

        with self._lock:
            try:
                row = self.conn.execute(
                    "SELECT agent_id,status,expires_at FROM agent_workspaces WHERE workspace_id=?",
                    (workspace_id,),
                ).fetchone()
            except sqlite3.OperationalError as exc:
                raise ArtifactQuarantineUnavailable("agent workspace registry is not initialized") from exc
        if not row:
            raise LookupError("workspace not found")
        if row["status"] != "ACTIVE" or int(row["expires_at"]) <= int(self.clock()):
            raise ArtifactPolicyError("workspace is not active")

        root_fd = self._open_directory(self.workspace_root)
        opened_dirs = [root_fd]
        source_fd = None
        try:
            workspace_fd = os.open(workspace_id, self._directory_flags(), dir_fd=root_fd)
            opened_dirs.append(workspace_fd)
            workspace_info = os.fstat(workspace_fd)
            if stat.S_IMODE(workspace_info.st_mode) & 0o077:
                raise ArtifactPolicyError("workspace permissions are not private")
            marker_fd = os.open(".ghostcorp-workspace", os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=workspace_fd)
            try:
                marker_info = os.fstat(marker_fd)
                if not stat.S_ISREG(marker_info.st_mode) or os.read(marker_fd, 128).decode("utf-8", "replace") != workspace_id:
                    raise ArtifactPolicyError("workspace ownership marker is missing or invalid")
            finally:
                os.close(marker_fd)

            parts = safe_name.split("/")
            parent_fd = workspace_fd
            for part in parts[:-1]:
                next_fd = os.open(part, self._directory_flags(), dir_fd=parent_fd)
                opened_dirs.append(next_fd)
                parent_fd = next_fd
            source_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=parent_fd)
            info = os.fstat(source_fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ArtifactPolicyError("artifact must be a single-link regular file")
            if info.st_size < 1 or info.st_size > self.max_bytes:
                raise ArtifactPolicyError("artifact is empty or exceeds the configured size limit")
            return source_fd, dict(row), info
        except FileNotFoundError as exc:
            if source_fd is not None:
                os.close(source_fd)
            raise LookupError("artifact or workspace path not found") from exc
        except OSError as exc:
            if source_fd is not None:
                os.close(source_fd)
            raise ArtifactPolicyError("artifact path contains a link or cannot be opened safely") from exc
        except Exception:
            if source_fd is not None:
                os.close(source_fd)
            raise
        finally:
            for fd in reversed(opened_dirs):
                os.close(fd)

    def quarantine(self, workspace_id, artifact_name):
        source_fd, workspace, before = self._open_workspace_file(workspace_id, artifact_name)
        try:
            quarantine_fd = self._open_directory(self.quarantine_root)
        except Exception:
            os.close(source_fd)
            raise
        artifact_id = _ARTIFACT_ID + secrets.token_hex(16)
        stored_name = artifact_id + ".bin"
        partial_name = artifact_id + ".part"
        destination_fd = None
        partial_created = False
        final_created = False
        try:
            destination_fd = os.open(
                partial_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600, dir_fd=quarantine_fd,
            )
            partial_created = True
            digest = hashlib.sha256()
            chunks = []
            total = 0
            while True:
                chunk = os.read(source_fd, 65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > self.max_bytes:
                    raise ArtifactPolicyError("artifact grew beyond the configured size limit")
                digest.update(chunk)
                chunks.append(chunk)
                view = memoryview(chunk)
                while view:
                    written = os.write(destination_fd, view)
                    if written <= 0:
                        raise OSError("quarantine write made no progress")
                    view = view[written:]
            after = os.fstat(source_fd)
            if total < 1 or after.st_size != before.st_size or after.st_mtime_ns != before.st_mtime_ns or total != before.st_size:
                raise ArtifactPolicyError("artifact changed while it was being quarantined")
            os.fsync(destination_fd)
            os.close(destination_fd)
            destination_fd = None
            os.rename(partial_name, stored_name, src_dir_fd=quarantine_fd,
                      dst_dir_fd=quarantine_fd)
            partial_created = False
            final_created = True
            inspected = _inspect_bytes(b"".join(chunks), artifact_name)
            now = int(self.clock())
            record = {
                "artifact_id": artifact_id,
                "workspace_id": workspace_id,
                "agent_id": workspace["agent_id"],
                "artifact_name": artifact_name,
                "sha256": digest.hexdigest(),
                "size_bytes": total,
                **inspected,
                "status": "QUARANTINED",
                "created_at": now,
            }
            with self._lock:
                self.conn.execute("BEGIN IMMEDIATE")
                try:
                    self.conn.execute(
                        """INSERT INTO quarantined_artifacts
                        (artifact_id,workspace_id,agent_id,artifact_name,stored_name,sha256,
                         size_bytes,detected_type,risk_flags,status,created_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                        (artifact_id, workspace_id, workspace["agent_id"], artifact_name,
                         stored_name, record["sha256"], total, inspected["detected_type"],
                         json.dumps(inspected["risk_flags"]), "QUARANTINED", now),
                    )
                    self.conn.commit()
                except Exception:
                    self.conn.rollback()
                    raise
            return record
        except Exception:
            for name, exists in ((partial_name, partial_created), (stored_name, final_created)):
                if exists:
                    try:
                        os.unlink(name, dir_fd=quarantine_fd)
                    except OSError:
                        pass
            raise
        finally:
            if destination_fd is not None:
                os.close(destination_fd)
            os.close(quarantine_fd)
            os.close(source_fd)

    def list(self, limit=100):
        if not isinstance(limit, int):
            raise ValueError("limit must be an integer")
        limit = max(1, min(limit, 500))
        with self._lock:
            rows = self.conn.execute(
                """SELECT artifact_id,workspace_id,agent_id,artifact_name,sha256,size_bytes,
                          detected_type,risk_flags,status,created_at
                   FROM quarantined_artifacts ORDER BY created_at DESC,artifact_id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["risk_flags"] = json.loads(item["risk_flags"])
            item["review_required"] = True
            item["automatic_release"] = False
            result.append(item)
        return result


    def recovery_report(
        self,
        limit=100,
        *,
        partial_stale_after_seconds=_RECOVERY_PARTIAL_STALE_SECONDS,
        hash_budget_bytes=_RECOVERY_HASH_BYTE_BUDGET,
    ):
        """Return bounded, read-only age and integrity reconciliation findings."""
        if not isinstance(limit, int) or isinstance(limit, bool):
            raise ValueError("limit must be an integer")
        if (not isinstance(partial_stale_after_seconds, int)
                or isinstance(partial_stale_after_seconds, bool)
                or partial_stale_after_seconds < 0):
            raise ValueError("partial stale threshold must be a non-negative integer")
        if (not isinstance(hash_budget_bytes, int) or isinstance(hash_budget_bytes, bool)
                or hash_budget_bytes < 0 or hash_budget_bytes > _RECOVERY_HASH_BYTE_BUDGET):
            raise ValueError("hash budget must be between 0 and 50 MiB")
        limit = max(1, min(limit, 500))
        directory_fd = self._open_directory(self.quarantine_root)
        try:
            names = os.listdir(directory_fd)
            if len(names) > _RECOVERY_SCAN_LIMIT:
                raise ArtifactQuarantineUnavailable(
                    "quarantine directory exceeds the bounded reconciliation scan"
                )
            with self._lock:
                rows = self.conn.execute(
                    """SELECT artifact_id,stored_name,sha256,size_bytes,created_at
                       FROM quarantined_artifacts"""
                ).fetchall()
            records = {row["stored_name"]: dict(row) for row in rows}
            findings = []
            seen = set()
            now = int(self.clock())
            hash_bytes_used = 0
            counts = {
                "interrupted_partial": 0,
                "stale_partial": 0,
                "recent_partial": 0,
                "orphan_final_object": 0,
                "missing_metadata_object": 0,
                "metadata_size_mismatch": 0,
                "unsafe_entry": 0,
                "unrecognized_entry": 0,
                "hash_verified": 0,
                "sha256_mismatch": 0,
                "hash_unverified": 0,
                "hash_skipped_budget": 0,
            }

            def add_finding(artifact_id, state, **details):
                if len(findings) < limit:
                    findings.append({"artifact_id": artifact_id, "state": state, **details})

            def same_file(left, right):
                return (
                    left.st_dev == right.st_dev
                    and left.st_ino == right.st_ino
                    and left.st_size == right.st_size
                    and left.st_mtime_ns == right.st_mtime_ns
                    and left.st_ctime_ns == right.st_ctime_ns
                    and left.st_nlink == right.st_nlink
                )

            for name in sorted(names):
                record = records.get(name)
                is_partial = bool(re.fullmatch(r"gca_[a-f0-9]{32}\.part", name))
                is_final = bool(re.fullmatch(r"gca_[a-f0-9]{32}\.bin", name))
                if not is_partial and not is_final and record is None:
                    counts["unrecognized_entry"] += 1
                    continue
                try:
                    info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                except FileNotFoundError:
                    # A metadata-backed object removed during the scan is caught below.
                    continue

                if record is not None:
                    seen.add(name)
                artifact_id = record["artifact_id"] if record else (
                    name[:36] if is_partial or is_final else None
                )
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    counts["unsafe_entry"] += 1
                    add_finding(artifact_id, "UNSAFE_ENTRY")
                    continue

                if is_partial:
                    age_seconds = max(0, now - int(info.st_mtime))
                    stale = age_seconds >= partial_stale_after_seconds
                    counts["interrupted_partial"] += 1
                    if stale:
                        counts["stale_partial"] += 1
                        age_classification = "STALE"
                    else:
                        counts["recent_partial"] += 1
                        age_classification = "RECENT"
                    add_finding(
                        artifact_id, "INTERRUPTED_PARTIAL",
                        size_bytes=int(info.st_size), age_seconds=age_seconds,
                        age_classification=age_classification,
                    )
                    continue

                if record is None:
                    counts["orphan_final_object"] += 1
                    add_finding(
                        artifact_id, "ORPHAN_FINAL_OBJECT",
                        size_bytes=int(info.st_size),
                    )
                    continue

                if not is_final:
                    counts["unsafe_entry"] += 1
                    add_finding(artifact_id, "INVALID_METADATA_FILENAME")
                    continue

                expected_size = int(record["size_bytes"])
                if info.st_size != expected_size:
                    counts["metadata_size_mismatch"] += 1
                    add_finding(
                        artifact_id, "METADATA_SIZE_MISMATCH",
                        size_bytes=int(info.st_size),
                    )
                    continue

                expected_hash = record["sha256"]
                if (expected_size < 1 or expected_size > self.max_bytes
                        or not isinstance(expected_hash, str)
                        or not re.fullmatch(r"[a-f0-9]{64}", expected_hash)):
                    counts["unsafe_entry"] += 1
                    add_finding(artifact_id, "INVALID_METADATA_INTEGRITY_FIELDS")
                    continue

                remaining_budget = hash_budget_bytes - hash_bytes_used
                if expected_size > remaining_budget:
                    counts["hash_skipped_budget"] += 1
                    add_finding(
                        artifact_id, "HASH_BUDGET_EXHAUSTED",
                        size_bytes=expected_size,
                    )
                    continue

                object_fd = None
                bytes_read = 0
                state = None
                digest = hashlib.sha256()
                try:
                    object_fd = os.open(
                        name,
                        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                        dir_fd=directory_fd,
                    )
                    before_hash = os.fstat(object_fd)
                    if not stat.S_ISREG(before_hash.st_mode) or before_hash.st_nlink != 1:
                        counts["unsafe_entry"] += 1
                        state = "UNSAFE_ENTRY"
                    elif not same_file(info, before_hash):
                        counts["hash_unverified"] += 1
                        state = "HASH_UNVERIFIED"
                    else:
                        while bytes_read < expected_size:
                            chunk = os.read(
                                object_fd,
                                min(_RECOVERY_HASH_CHUNK_BYTES, expected_size - bytes_read),
                            )
                            if not chunk:
                                break
                            digest.update(chunk)
                            bytes_read += len(chunk)
                        after_hash = os.fstat(object_fd)
                        try:
                            after_path = os.stat(
                                name, dir_fd=directory_fd, follow_symlinks=False
                            )
                        except OSError:
                            after_path = None
                        hash_bytes_used += bytes_read
                        stable = (
                            same_file(before_hash, after_hash)
                            and after_path is not None
                            and same_file(after_hash, after_path)
                            and stat.S_ISREG(after_path.st_mode)
                            and after_path.st_nlink == 1
                        )
                        if not stable or bytes_read != expected_size:
                            counts["hash_unverified"] += 1
                            state = "HASH_UNVERIFIED"
                        elif digest.hexdigest() != expected_hash:
                            counts["sha256_mismatch"] += 1
                            state = "SHA256_MISMATCH"
                except OSError:
                    hash_bytes_used += bytes_read
                    counts["hash_unverified"] += 1
                    state = "HASH_UNVERIFIED"
                finally:
                    if object_fd is not None:
                        os.close(object_fd)

                if state is not None:
                    add_finding(artifact_id, state, size_bytes=expected_size)
                else:
                    counts["hash_verified"] += 1

            for name, record in records.items():
                if name in seen:
                    continue
                if not re.fullmatch(r"gca_[a-f0-9]{32}\.bin", name):
                    counts["unsafe_entry"] += 1
                    state = "INVALID_METADATA_FILENAME"
                else:
                    try:
                        os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                    except FileNotFoundError:
                        counts["missing_metadata_object"] += 1
                        state = "MISSING_QUARANTINE_OBJECT"
                    except OSError:
                        counts["hash_unverified"] += 1
                        state = "HASH_UNVERIFIED"
                    else:
                        # The object appeared after the directory snapshot; do not read it.
                        counts["hash_unverified"] += 1
                        state = "OBJECT_APPEARED_DURING_SCAN"
                add_finding(record["artifact_id"], state)

            return {
                "mode": "READ_ONLY_RECONCILIATION",
                "read_only": True,
                "automatic_repair": False,
                "automatic_deletion": False,
                "scan_limit": _RECOVERY_SCAN_LIMIT,
                "finding_limit": limit,
                "partial_stale_after_seconds": partial_stale_after_seconds,
                "hash_budget_bytes": hash_budget_bytes,
                "hash_bytes_used": hash_bytes_used,
                "counts": counts,
                "items": findings,
                "note": (
                    "Age and SHA-256 checks are bounded observations only; "
                    "no files or metadata were changed and no malware-safety verdict is implied."
                ),
            }
        finally:
            os.close(directory_fd)
