"""GhostCorp platform registry: capability status and opt-in compute contributors.

This module records consent and node health. It deliberately does not execute
remote code or scan public networks. Contributors are pending until an owner
approves enrollment and receives a one-time node token.
"""
import hashlib
import json
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from app.sqlite_locking import locked


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


ALLOWED_CAPABILITY_STATUSES = frozenset({
    "PLANNED", "IN_PROGRESS", "IMPLEMENTED", "CI_TESTED",
    "DEVICE_VERIFIED", "DEPLOYED", "OPERATIONAL", "BLOCKED", "REGRESSED",
})


def _decode_string_list(value):
    """Decode registry list metadata without taking the whole catalogue down."""
    try:
        decoded = json.loads(value or "[]")
    except (TypeError, json.JSONDecodeError):
        return []
    return decoded if isinstance(decoded, list) and all(isinstance(x, str) for x in decoded) else []


CAPABILITIES = [
    ("infrastructure-discovery", "Discover permitted free infrastructure", "PLANNED"),
    ("distributed-compute", "Opt-in contributor compute registry", "IN_PROGRESS"),
    ("corporate-partnerships", "Corporate compute partnership pipeline", "PLANNED"),
    ("mesh-communications", "Meshtastic low-bandwidth communications adapter", "PLANNED"),
    ("persistent-memory", "Durable vector and knowledge-graph memory", "PLANNED"),
    ("software-factory", "Sandboxed build, test and release workflow", "PLANNED"),
    ("model-operations", "Local model catalogue and resource-aware routing", "PLANNED"),
    ("business-communications", "Authorized email and customer communication", "PLANNED"),
    ("security-recovery", "Security monitoring and recovery workflows", "PLANNED"),
    ("finance-controls", "Ledger, budget and payout approval controls", "IN_PROGRESS"),
    ("vr-business-console", "VR headquarters business console", "PLANNED"),
    ("disaster-recovery", "Backup, failover and recovery verification", "PLANNED"),
]


class PlatformRegistry:
    def __init__(self, db_path):
        self._lock = threading.RLock()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS platform_capabilities(
          slug TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
          detail TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
          dependencies TEXT NOT NULL DEFAULT '[]',
          permissions TEXT NOT NULL DEFAULT '[]',
          last_test TEXT NOT NULL DEFAULT '',
          owner_action TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS compute_contributors(
          node_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
          consent_version TEXT NOT NULL, resources TEXT NOT NULL,
          status TEXT NOT NULL, token_hash TEXT NOT NULL DEFAULT '',
          last_seen TEXT NOT NULL DEFAULT '', metrics TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL
        );
        """)
        capability_columns = {row[1] for row in self.conn.execute('PRAGMA table_info(platform_capabilities)')}
        for name, declaration in (
            ("dependencies", "TEXT NOT NULL DEFAULT '[]'"),
            ("permissions", "TEXT NOT NULL DEFAULT '[]'"),
            ("last_test", "TEXT NOT NULL DEFAULT ''"),
            ("owner_action", "TEXT NOT NULL DEFAULT ''"),
        ):
            if name not in capability_columns:
                self.conn.execute(f"ALTER TABLE platform_capabilities ADD COLUMN {name} {declaration}")
        columns = {row[1] for row in self.conn.execute('PRAGMA table_info(compute_contributors)')}
        if 'metrics' not in columns:
            self.conn.execute("ALTER TABLE compute_contributors ADD COLUMN metrics TEXT NOT NULL DEFAULT '{}'")
        for slug, title, status in CAPABILITIES:
            self.conn.execute(
                """INSERT OR IGNORE INTO platform_capabilities
                (slug,title,status,detail,updated_at,dependencies,permissions,last_test,owner_action)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (slug, title, status, "Initial capability record; status reflects repository implementation, not deployment.",
                 _now(), json.dumps([]), json.dumps([]), "", "Review dependencies and deployment prerequisites."))
        # Backfill actionable guidance for rows created before this metadata
        # existed. Empty strings are otherwise indistinguishable from missing
        # owner instructions in the mobile and web command centers.
        self.conn.execute(
            """UPDATE platform_capabilities SET owner_action='Review dependencies and deployment prerequisites.'
            WHERE owner_action IS NULL OR TRIM(owner_action)=''""")
        # Normalize legacy and unknown states so every API response uses the
        # documented vocabulary. Unknown values are BLOCKED for owner review,
        # never silently promoted to an implemented or deployed state.
        self.conn.execute(
            """UPDATE platform_capabilities SET status='IN_PROGRESS', updated_at=?
            WHERE UPPER(TRIM(status))='PARTIAL'""", (_now(),))
        placeholders = ",".join("?" for _ in ALLOWED_CAPABILITY_STATUSES)
        self.conn.execute(
            f"""UPDATE platform_capabilities SET status='BLOCKED', updated_at=?
            WHERE UPPER(TRIM(status)) NOT IN ({placeholders})""",
            (_now(), *sorted(ALLOWED_CAPABILITY_STATUSES)))
        self.conn.commit()

    @locked
    def capabilities(self):
        rows = self.conn.execute(
            """SELECT slug,title,status,detail,updated_at,dependencies,permissions,last_test,owner_action
            FROM platform_capabilities ORDER BY slug"""
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["dependencies"] = _decode_string_list(item["dependencies"])
            item["permissions"] = _decode_string_list(item["permissions"])
            result.append(item)
        return result

    @locked
    def enroll(self, display_name, consent_version, resources):
        display_name = str(display_name).strip()
        if len(display_name) < 2 or len(display_name) > 80:
            raise ValueError("display name must contain 2 to 80 characters")
        if not isinstance(resources, dict):
            raise ValueError("resources must be an object")
        if "gpu" in resources and not isinstance(resources["gpu"], bool):
            raise ValueError("gpu must be a boolean")
        node_id = "gcnode_" + secrets.token_urlsafe(12)
        clean = {
            "cpu_cores": max(0, min(int(resources.get("cpu_cores", 0)), 256)),
            "ram_mb": max(0, min(int(resources.get("ram_mb", 0)), 1048576)),
            "disk_mb": max(0, min(int(resources.get("disk_mb", 0)), 10485760)),
            "gpu": bool(resources.get("gpu", False)),
            "allowed_workloads": ["public-build-test", "synthetic-benchmark"],
        }
        self.conn.execute(
            """INSERT INTO compute_contributors
            (node_id,display_name,consent_version,resources,status,created_at)
            VALUES(?,?,?,?,?,?)""",
            (node_id, display_name, consent_version, json.dumps(clean),
             "PENDING_REVIEW", _now()))
        self.conn.commit()
        return {"node_id": node_id, "status": "PENDING_REVIEW",
                "resources_recorded": clean, "message": "No workload can run before explicit approval."}

    @locked
    def approve(self, node_id):
        token = secrets.token_urlsafe(36)
        digest = hashlib.sha256(token.encode()).hexdigest()
        # Conditional update prevents concurrent approvals or revocation races
        # from reactivating a node or issuing more than one valid credential.
        cur = self.conn.execute(
            "UPDATE compute_contributors SET status='ACTIVE',token_hash=? WHERE node_id=? AND status='PENDING_REVIEW'",
            (digest, node_id))
        if cur.rowcount != 1:
            self.conn.rollback()
            row = self.conn.execute(
                "SELECT status FROM compute_contributors WHERE node_id=?", (node_id,)).fetchone()
            if not row:
                raise LookupError("contributor not found")
            raise ValueError("only pending contributors can be approved")
        self.conn.commit()
        return {"node_id": node_id, "status": "ACTIVE", "node_token": token,
                "warning": "Store this token securely; it is shown only once."}

    @locked
    def authenticate(self, token):
        digest = hashlib.sha256(token.encode()).hexdigest()
        row = self.conn.execute(
            "SELECT node_id,status FROM compute_contributors WHERE token_hash=?",
            (digest,)).fetchone()
        return dict(row) if row and row["status"] == "ACTIVE" else None

    @locked
    def heartbeat(self, node_id, metrics):
        cpu, ram = metrics.get("cpu_percent"), metrics.get("ram_used_mb")
        safe = {
            "cpu_percent": None if cpu is None else max(0.0, min(float(cpu), 100.0)),
            "ram_used_mb": None if ram is None else max(0, min(int(ram), 1048576)),
            "paused": bool(metrics.get("paused", False)),
        }
        cur = self.conn.execute(
            "UPDATE compute_contributors SET last_seen=?,metrics=? WHERE node_id=? AND status='ACTIVE'",
            (_now(), json.dumps(safe), node_id))
        self.conn.commit()
        if cur.rowcount != 1:
            raise LookupError("active contributor not found")
        return {"node_id": node_id, "status": "ACTIVE", "metrics": safe, "received_at": _now()}

    @locked
    def revoke(self, node_id):
        cur = self.conn.execute(
            "UPDATE compute_contributors SET status='REVOKED',token_hash='' WHERE node_id=?",
            (node_id,))
        self.conn.commit()
        if cur.rowcount != 1:
            raise LookupError("contributor not found")
        return {"node_id": node_id, "status": "REVOKED"}

    @locked
    def list_nodes(self):
        rows = self.conn.execute(
            """SELECT node_id,display_name,consent_version,resources,status,last_seen,metrics,created_at
            FROM compute_contributors ORDER BY created_at DESC""").fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["resources"] = json.loads(item["resources"])
            item["metrics"] = json.loads(item["metrics"])
            result.append(item)
        return result

    @locked
    def capacity_snapshot(self):
        rows = self.conn.execute(
            "SELECT resources,metrics,last_seen FROM compute_contributors WHERE status='ACTIVE'"
        ).fetchall()
        totals = {"registered_nodes": len(rows), "declared_cpu_cores": 0,
                  "declared_ram_mb": 0, "declared_disk_mb": 0,
                  "nodes_reporting": 0, "nodes_paused": 0}
        for row in rows:
            resources = json.loads(row["resources"])
            metrics = json.loads(row["metrics"])
            totals["declared_cpu_cores"] += resources.get("cpu_cores", 0)
            totals["declared_ram_mb"] += resources.get("ram_mb", 0)
            totals["declared_disk_mb"] += resources.get("disk_mb", 0)
            if row["last_seen"]:
                totals["nodes_reporting"] += 1
            if metrics.get("paused"):
                totals["nodes_paused"] += 1
        totals["note"] = "Contributor-declared capacity, not independently verified or currently schedulable."
        return totals

    def availability_snapshot(self, now=None, recent_seconds=180):
        """Heartbeat recency only, not host health, hosting or failover readiness."""
        current = time.time() if now is None else now
        result = []
        for node in self.list_nodes():
            state = node["status"]
            if state == "ACTIVE":
                if not node["last_seen"]:
                    state = "NEVER_SEEN"
                else:
                    try:
                        stamp = datetime.strptime(node["last_seen"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
                        age = current - stamp
                    except (ValueError, OverflowError):
                        age = -1
                    if age < 0:
                        state = "UNKNOWN"
                    elif age > recent_seconds:
                        state = "STALE"
                    elif node["metrics"].get("paused"):
                        state = "PAUSED"
                    else:
                        state = "RECENT"
            result.append({"node_id": node["node_id"], "display_name": node["display_name"],
                           "enrollment_status": node["status"], "heartbeat_status": state,
                           "last_seen": node["last_seen"] or None})
        return {"items": result, "recent_seconds": recent_seconds,
                "note": "Heartbeat recency only; not proof of hosting, available capacity, or failover."}

    @locked
    def summary(self):
        rows = self.conn.execute(
            "SELECT status,COUNT(*) AS n FROM compute_contributors GROUP BY status").fetchall()
        return {"contributors_by_status": {r["status"]: r["n"] for r in rows},
                "capabilities_tracked": len(CAPABILITIES),
                "capacity": self.capacity_snapshot(),
                "remote_code_execution": False,
                "compute_mode": "CONSENT_REGISTRY_ONLY"}
