"""Privacy-minimized operational metrics for the existing GhostCorp runtime.

This module reports local process and queue measurements only. It does not
claim that remote workers are online; worker presence requires a separate,
authenticated heartbeat contract.
"""
from __future__ import annotations

import os
import platform
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends


def _memory_total_bytes() -> int | None:
    """Return physical memory size where the host exposes POSIX sysconf."""
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        value = int(pages) * int(page_size)
        return value if value > 0 else None
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def _process_peak_rss_bytes() -> int | None:
    """Return process peak RSS with platform-aware resource units."""
    try:
        import resource
        raw = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if raw <= 0:
            return None
        # Linux reports KiB; macOS and the BSDs report bytes.
        return raw * 1024 if sys.platform.startswith("linux") else raw
    except (ImportError, OSError, ValueError):
        return None


def collect_ops_metrics(runtime, db_path: str) -> dict:
    """Collect bounded, non-content operational measurements."""
    queue = runtime.status()
    try:
        load_1m = float(os.getloadavg()[0])
    except (AttributeError, OSError):
        load_1m = None

    database_parent = Path(db_path).expanduser().resolve().parent
    try:
        disk = shutil.disk_usage(database_parent)
        disk_data = {
            "total_bytes": int(disk.total),
            "used_bytes": int(disk.used),
            "free_bytes": int(disk.free),
        }
    except OSError:
        disk_data = None

    return {
        "schema_version": 1,
        "sampled_at": datetime.now(timezone.utc).isoformat(),
        "runtime": {
            "mode": queue.get("mode", "UNKNOWN"),
            "tasks_total": int(queue.get("tasks_total", 0)),
            "counts": {str(k): int(v) for k, v in queue.get("counts", {}).items()},
            "max_attempts": int(queue.get("max_attempts", 0)),
            "payload_limit_bytes": int(queue.get("payload_limit_bytes", 0)),
        },
        "host": {
            "platform": platform.system().lower(),
            "architecture": platform.machine().lower(),
            "cpu_count": os.cpu_count(),
            "load_1m": load_1m,
            "memory_total_bytes": _memory_total_bytes(),
            "process_peak_rss_bytes": _process_peak_rss_bytes(),
            "database_volume": disk_data,
        },
        "worker_presence": "NOT_REPORTED",
        "privacy": {
            "task_payloads_included": False,
            "task_results_included": False,
            "credentials_included": False,
            "filesystem_paths_included": False,
        },
    }


def build_ops_metrics_router(runtime, db_path: str, admin_dependency) -> APIRouter:
    router = APIRouter()

    @router.get("/api/ops/metrics", dependencies=[Depends(admin_dependency)])
    def ops_metrics():
        return collect_ops_metrics(runtime, db_path)

    return router
