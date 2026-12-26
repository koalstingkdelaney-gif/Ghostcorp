"""SQLite store for leads, suppressions, proposals, jobs, and audit events.

A prospect may be recorded without an email address. Email is optional and
uniqueness is enforced only when present; a stable prospect key deduplicates
public business listings across repeated provider imports.
"""
import hashlib
import json
import functools
import sqlite3
import threading
import time
from pathlib import Path

LEADS_TABLE = """
CREATE TABLE leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT,
    city TEXT DEFAULT '',
    vertical TEXT DEFAULT '',
    service TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    source TEXT DEFAULT '',
    score INTEGER DEFAULT 0,
    score_reasons TEXT DEFAULT '[]',
    status TEXT DEFAULT 'ready',
    audit TEXT DEFAULT '',
    created_at TEXT DEFAULT '',
    public_phone TEXT DEFAULT '',
    contact_url TEXT DEFAULT '',
    contact_channel TEXT DEFAULT 'none',
    contact_permission TEXT DEFAULT 'not_recorded',
    prospect_key TEXT DEFAULT '',
    evidence_json TEXT DEFAULT '[]',
    source_collected_at TEXT DEFAULT ''
)
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT,
    city TEXT DEFAULT '',
    vertical TEXT DEFAULT '',
    service TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    source TEXT DEFAULT '',
    score INTEGER DEFAULT 0,
    score_reasons TEXT DEFAULT '[]',
    status TEXT DEFAULT 'ready',
    audit TEXT DEFAULT '',
    created_at TEXT DEFAULT '',
    public_phone TEXT DEFAULT '',
    contact_url TEXT DEFAULT '',
    contact_channel TEXT DEFAULT 'none',
    contact_permission TEXT DEFAULT 'not_recorded',
    prospect_key TEXT DEFAULT '',
    evidence_json TEXT DEFAULT '[]',
    source_collected_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS suppressions (
    email TEXT PRIMARY KEY,
    reason TEXT DEFAULT '',
    at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS prospect_suppressions (
    prospect_key TEXT PRIMARY KEY,
    reason TEXT DEFAULT '',
    at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER NOT NULL,
    package TEXT NOT NULL,
    total_upfront_usd INTEGER NOT NULL,
    monthly_usd INTEGER NOT NULL,
    body TEXT NOT NULL,
    status TEXT DEFAULT 'draft',
    created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    payload TEXT DEFAULT '{}',
    status TEXT DEFAULT 'pending',
    result TEXT DEFAULT '',
    created_at TEXT DEFAULT '',
    updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT DEFAULT ''
);
"""


def _locked(method):
    """Serialize every use of the shared connection. FastAPI runs sync routes
    in a thread pool and the connection is shared (check_same_thread=False),
    so without this two requests interleave statements and commits."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Store:
    def __init__(self, path: str):
        self._lock = threading.RLock()
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self._migrate_leads()
        self.conn.executescript("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_leads_email_present
              ON leads(email) WHERE email IS NOT NULL AND email != '';
            CREATE UNIQUE INDEX IF NOT EXISTS idx_leads_prospect_key_present
              ON leads(prospect_key) WHERE prospect_key != '';
        """)
        self.conn.commit()

    def _migrate_leads(self) -> None:
        """Rebuild the legacy NOT NULL email table once, preserving every row."""
        info = {row["name"]: row for row in self.conn.execute("PRAGMA table_info(leads)")}
        if "email" not in info:
            raise RuntimeError("leads table is missing its email column")
        if info["email"]["notnull"]:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                self.conn.execute("ALTER TABLE leads RENAME TO leads_legacy_email_required")
                self.conn.execute(LEADS_TABLE)
                self.conn.execute("""
                    INSERT INTO leads
                    (id,name,email,city,vertical,service,source_url,source,score,
                     score_reasons,status,audit,created_at)
                    SELECT id,name,email,city,vertical,service,source_url,source,score,
                           score_reasons,status,audit,created_at
                    FROM leads_legacy_email_required
                """)
                self.conn.execute("DROP TABLE leads_legacy_email_required")
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
            info = {row["name"]: row for row in self.conn.execute("PRAGMA table_info(leads)")}
        additions = {
            "public_phone": "TEXT DEFAULT ''",
            "contact_url": "TEXT DEFAULT ''",
            "contact_channel": "TEXT DEFAULT 'none'",
            "contact_permission": "TEXT DEFAULT 'not_recorded'",
            "prospect_key": "TEXT DEFAULT ''",
            "evidence_json": "TEXT DEFAULT '[]'",
            "source_collected_at": "TEXT DEFAULT ''",
        }
        for name, declaration in additions.items():
            if name not in info:
                self.conn.execute(f"ALTER TABLE leads ADD COLUMN {name} {declaration}")
        self.conn.commit()

    @_locked
    def log(self, actor: str, action: str, detail: str = "") -> None:
        self.conn.execute(
            "INSERT INTO audit_log (at, actor, action, detail) VALUES (?,?,?,?)",
            (_now(), actor, action, detail),
        )
        self.conn.commit()

    @_locked
    def suppress(self, email: str, reason: str = "") -> None:
        normalized = (email or "").strip().lower()
        if not normalized:
            return
        self.conn.execute(
            "INSERT OR IGNORE INTO suppressions (email, reason, at) VALUES (?,?,?)",
            (normalized, reason, _now()),
        )
        self.conn.commit()

    @_locked
    def is_suppressed(self, email: str) -> bool:
        normalized = (email or "").strip().lower()
        if not normalized:
            return False
        row = self.conn.execute(
            "SELECT 1 FROM suppressions WHERE email=?", (normalized,)
        ).fetchone()
        return row is not None

    @_locked
    def suppress_prospect(self, prospect_key: str, reason: str = "") -> None:
        key = (prospect_key or "").strip()
        if not key:
            return
        self.conn.execute(
            "INSERT OR IGNORE INTO prospect_suppressions (prospect_key, reason, at) VALUES (?,?,?)",
            (key, reason, _now()),
        )
        self.conn.commit()

    @_locked
    def is_prospect_suppressed(self, prospect_key: str) -> bool:
        key = (prospect_key or "").strip()
        if not key:
            return False
        return self.conn.execute(
            "SELECT 1 FROM prospect_suppressions WHERE prospect_key=?", (key,)
        ).fetchone() is not None

    def _present(self, table: str, column: str, values) -> set[str]:
        wanted = sorted(set(values))
        found: set[str] = set()
        for i in range(0, len(wanted), 500):
            chunk = wanted[i:i + 500]
            marks = ",".join("?" * len(chunk))
            rows = self.conn.execute(
                f"SELECT {column} FROM {table} WHERE {column} IN ({marks})", chunk).fetchall()
            found.update(r[0] for r in rows)
        return found

    @_locked
    def suppressed_emails(self, emails) -> set[str]:
        normalized = {(e or "").strip().lower() for e in emails or ()} - {""}
        return self._present("suppressions", "email", normalized)

    @_locked
    def suppressed_prospect_keys(self, keys) -> set[str]:
        cleaned = {(k or "").strip() for k in keys or ()} - {""}
        return self._present("prospect_suppressions", "prospect_key", cleaned)

    @_locked
    def add_lead(self, lead: dict) -> str:
        """Returns added, duplicate, suppressed, or rejected."""
        email = (lead.get("email") or "").strip().lower() or None
        permission = lead.get("contact_permission") or "not_recorded"
        name = (lead.get("name") or "").strip()
        city = (lead.get("city") or "").strip()
        prospect_key = (lead.get("prospect_key") or "").strip()
        if not prospect_key:
            raw = "|".join((name.casefold(), city.casefold(),
                            (lead.get("source_url") or "").casefold()))
            prospect_key = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        if not name:
            return "rejected"
        if permission == "opted_out":
            if email:
                self.suppress(email, "explicit opt-out")
            self.suppress_prospect(prospect_key, "explicit opt-out")
            return "suppressed"
        if self.is_suppressed(email or "") or self.is_prospect_suppressed(prospect_key):
            return "suppressed"
        contact_url = (lead.get("contact_url") or "").strip()
        public_phone = (lead.get("public_phone") or "").strip()
        channel = lead.get("contact_channel") or (
            "email" if email else "phone" if public_phone else "web" if contact_url else "none"
        )
        try:
            self.conn.execute(
                """INSERT INTO leads
                   (name,email,city,vertical,service,source_url,source,score,
                    score_reasons,status,created_at,public_phone,contact_url,
                    contact_channel,contact_permission,prospect_key,evidence_json,
                    source_collected_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    name[:200], email, city[:120],
                    (lead.get("vertical") or "")[:120], (lead.get("service") or "")[:120],
                    (lead.get("source_url") or "")[:2048], (lead.get("source") or "")[:120],
                    int(lead.get("score", 0)), json.dumps(lead.get("score_reasons", [])),
                    lead.get("status", "ready"), lead.get("created_at", "") or _now(),
                    public_phone[:60], contact_url[:2048], channel[:20], permission[:24],
                    prospect_key[:64], json.dumps(lead.get("evidence", []))[:12000],
                    (lead.get("source_collected_at") or "")[:40],
                ),
            )
            self.conn.commit()
            return "added"
        except sqlite3.IntegrityError:
            return "duplicate"

    @_locked
    def leads(self, limit: int = 5000):
        rows = self.conn.execute(
            "SELECT * FROM leads ORDER BY score DESC, id ASC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    @_locked
    def lead_by_email(self, email: str):
        normalized = (email or "").strip().lower()
        if not normalized:
            return None
        row = self.conn.execute("SELECT * FROM leads WHERE email=? LIMIT 1", (normalized,)).fetchone()
        return dict(row) if row else None

    @_locked
    def lead(self, lead_id: int):
        row = self.conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        return dict(row) if row else None

    @_locked
    def set_audit(self, lead_id: int, audit: dict) -> None:
        self.conn.execute(
            "UPDATE leads SET audit=? WHERE id=?", (json.dumps(audit), lead_id)
        )
        self.conn.commit()

    @_locked
    def qualify_lead(self, lead_id: int, service: str, score: int, reasons: list[str]) -> bool:
        cur = self.conn.execute(
            "UPDATE leads SET service=?, score=?, score_reasons=?, status='qualified' WHERE id=?",
            (service, int(score), json.dumps(reasons), lead_id),
        )
        self.conn.commit()
        return cur.rowcount == 1

    @_locked
    def update_lead_score(self, lead_id: int, score: int, reasons: list[str]) -> bool:
        cur = self.conn.execute(
            "UPDATE leads SET score=?, score_reasons=? WHERE id=?",
            (int(score), json.dumps(reasons), lead_id),
        )
        self.conn.commit()
        return cur.rowcount == 1

    @_locked
    def add_proposal(self, lead_id: int, package: str, upfront: int, monthly: int, body: str) -> int:
        cur = self.conn.execute(
            """INSERT INTO proposals (lead_id, package, total_upfront_usd, monthly_usd, body, created_at)
               VALUES (?,?,?,?,?,?)""",
            (lead_id, package, upfront, monthly, body, _now()),
        )
        self.conn.commit()
        return cur.lastrowid

    @_locked
    def proposals(self):
        rows = self.conn.execute("SELECT * FROM proposals ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]

    @_locked
    def enqueue(self, kind: str, key: str, payload: dict) -> str:
        try:
            self.conn.execute(
                "INSERT INTO jobs (kind, idempotency_key, payload, created_at, updated_at) VALUES (?,?,?,?,?)",
                (kind, key, json.dumps(payload), _now(), _now()),
            )
            self.conn.commit()
            return "queued"
        except sqlite3.IntegrityError:
            return "duplicate"

    @_locked
    def pending_jobs(self, limit: int = 50):
        rows = self.conn.execute(
            "SELECT * FROM jobs WHERE status='pending' ORDER BY id ASC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    @_locked
    def finish_job(self, job_id: int, status: str, result: str = "") -> None:
        self.conn.execute(
            "UPDATE jobs SET status=?, result=?, updated_at=? WHERE id=?",
            (status, result, _now(), job_id),
        )
        self.conn.commit()

    @_locked
    def summary(self) -> dict:
        def count(sql, args=()):
            return self.conn.execute(sql, args).fetchone()[0]
        return {
            "leads_total": count("SELECT COUNT(*) FROM leads"),
            "leads_ready": count("SELECT COUNT(*) FROM leads WHERE status='ready'"),
            "leads_audited": count("SELECT COUNT(*) FROM leads WHERE audit != ''"),
            "proposals_drafted": count("SELECT COUNT(*) FROM proposals"),
            "suppressions": count("SELECT COUNT(*) FROM suppressions"),
            "jobs_pending": count("SELECT COUNT(*) FROM jobs WHERE status='pending'"),
            "jobs_done": count("SELECT COUNT(*) FROM jobs WHERE status='done'"),
        }
