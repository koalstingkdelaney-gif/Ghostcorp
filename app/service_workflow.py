"""Customer-approved website audit and service handoff workflow.

Public intake is consent-based. Audits use the existing crawler, which
requires network egress controls because DNS-rebinding protection is incomplete. Proposals are based only on the existing rate card.
Customers must explicitly approve a proposal before an owner can mark delivery
in progress. The workflow never sends email, charges, refunds or deploys code.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
import threading
from pathlib import Path
from urllib.parse import urlparse

from app.sqlite_locking import locked


# Postal region supplied by a customer, never inferred from IP or email.
US_REGIONS = frozenset("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC AS GU MP PR VI".split())

# An internal draft, not an email send and not a promise of payment or work.
INQUIRY_SUBJECT = "Your GhostCorp service inquiry"
INQUIRY_DRAFT = ("Thank you for your interest in GhostCorp. We received your request and will "
                 "review the details before confirming scope, availability, pricing, or next steps. "
                 "Please do not send payment information by email.")


class ServiceWorkflowError(ValueError):
    pass


class WebsiteServiceWorkflow:
    def __init__(self, db_path: str):
        self._lock = threading.RLock()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._delivery_lock = threading.Lock()
        self._intake_lock = threading.Lock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS website_service_requests (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          business_name TEXT NOT NULL,
          website_url TEXT NOT NULL,
          contact_email TEXT NOT NULL,
          package TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'RECEIVED',
          audit_json TEXT NOT NULL DEFAULT '{}',
          proposal_json TEXT NOT NULL DEFAULT '{}',
          approval_token_hash TEXT NOT NULL DEFAULT '',
          token_expires_at INTEGER NOT NULL DEFAULT 0,
          accepted_at INTEGER NOT NULL DEFAULT 0,
          delivery_notes TEXT NOT NULL DEFAULT '',
          deliverable_url TEXT NOT NULL DEFAULT '',
          payment_sale_id TEXT NOT NULL DEFAULT '',
          created_at INTEGER NOT NULL,
          updated_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS website_service_limits (
          fingerprint TEXT PRIMARY KEY,
          window_start INTEGER NOT NULL,
          request_count INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_website_service_status
          ON website_service_requests(status,id DESC);
        CREATE TABLE IF NOT EXISTS website_service_intake (
          request_id INTEGER PRIMARY KEY REFERENCES website_service_requests(id),
          region_code TEXT,
          consent_recorded INTEGER NOT NULL CHECK(consent_recorded IN (0,1)),
          draft_subject TEXT NOT NULL DEFAULT '',
          draft_body TEXT NOT NULL DEFAULT '',
          created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_website_service_region ON website_service_intake(region_code);
        """)
        columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(website_service_requests)")}
        if "payment_sale_id" not in columns:
            self.conn.execute("ALTER TABLE website_service_requests ADD COLUMN payment_sale_id TEXT NOT NULL DEFAULT ''")
        self.conn.execute("""CREATE INDEX IF NOT EXISTS idx_website_service_payment
                             ON website_service_requests(payment_sale_id) WHERE payment_sale_id <> ''""")
        self.conn.commit()

    def _shared_conn_lock(self):
        """File databases get a private connection for these transactions; an
        in-memory database has only the shared one, which needs the lock."""
        return self._lock if self.db_path == ":memory:" else contextlib.nullcontext()

    @staticmethod
    def fingerprint(client_ip: str, secret: str) -> str:
        if not secret or len(secret) < 32:
            raise ServiceWorkflowError("service intake rate-limit secret is not configured")
        return hmac.new(secret.encode(), client_ip.encode(), hashlib.sha256).hexdigest()

    def _consume_limit(self, conn, fingerprint: str, now: int):
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT window_start,request_count FROM website_service_limits WHERE fingerprint=?",
            (fingerprint,),
        ).fetchone()
        if row and now - row["window_start"] < 3600 and row["request_count"] >= 3:
            conn.rollback()
            raise ServiceWorkflowError("request limit reached; try again later")
        if not row or now - row["window_start"] >= 3600:
            conn.execute(
                """INSERT INTO website_service_limits(fingerprint,window_start,request_count)
                   VALUES(?,?,1) ON CONFLICT(fingerprint) DO UPDATE SET
                   window_start=excluded.window_start,request_count=1""",
                (fingerprint, now),
            )
        else:
            conn.execute(
                "UPDATE website_service_limits SET request_count=request_count+1 WHERE fingerprint=?",
                (fingerprint,),
            )

    def create_request(self, business_name: str, website_url: str, email: str,
                       package: str, fingerprint: str, allowed_packages: set[str],
                       *, region_code: str | None = None, contact_permission: bool = False) -> dict:
        business_name = business_name.strip()
        website_url = website_url.strip()
        email = email.strip().lower()
        package = package.strip()
        region_code = region_code.strip().upper() if region_code else None
        if region_code is not None and region_code not in US_REGIONS:
            raise ServiceWorkflowError("select a valid US state or territory code")
        try:
            parsed = urlparse(website_url)
        except ValueError as exc:
            raise ServiceWorkflowError("enter a public HTTPS website URL") from exc
        if not 2 <= len(business_name) <= 100:
            raise ServiceWorkflowError("business name must be 2-100 characters")
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ServiceWorkflowError("enter a public HTTPS website URL")
        if len(website_url) > 2048 or len(email) > 254:
            raise ServiceWorkflowError("website or email is too long")
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ServiceWorkflowError("enter a valid contact email")
        if package not in allowed_packages:
            raise ServiceWorkflowError("select an available service package")
        now = int(time.time())
        with self._intake_lock, self._shared_conn_lock():
            conn = self.conn if self.db_path == ":memory:" else sqlite3.connect(self.db_path, timeout=30)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            try:
                self._consume_limit(conn, fingerprint, now)
                cur = conn.execute(
                    """INSERT INTO website_service_requests
                       (business_name,website_url,contact_email,package,status,created_at,updated_at)
                       VALUES(?,?,?,?,?,?,?)""",
                    (business_name, website_url, email, package, "RECEIVED", now, now),
                )
                conn.execute(
                    """INSERT INTO website_service_intake
                       (request_id,region_code,consent_recorded,draft_subject,draft_body,created_at)
                       VALUES(?,?,?,?,?,?)""",
                    (cur.lastrowid, region_code, int(contact_permission is True),
                     INQUIRY_SUBJECT if contact_permission is True else "",
                     INQUIRY_DRAFT if contact_permission is True else "", now),
                )
                ident = cur.lastrowid
                conn.commit()
            except Exception:
                if conn.in_transaction:
                    conn.rollback()
                raise
            finally:
                if conn is not self.conn:
                    conn.close()
        return self.get(ident)

    @locked
    def get(self, request_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM website_service_requests WHERE id=?",
                                (int(request_id),)).fetchone()
        if not row:
            return None
        result = dict(row)
        result["audit"] = json.loads(result.pop("audit_json"))
        result["proposal"] = json.loads(result.pop("proposal_json"))
        return result

    @locked
    def list(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 300))
        rows = self.conn.execute(
            "SELECT id FROM website_service_requests ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [self.get(row["id"]) for row in rows]

    @locked
    def intake_overview(self, limit: int = 50, offset: int = 0, region_code: str | None = None) -> dict:
        """Private operational queue; legacy records do not imply consent."""
        region_code = region_code.strip().upper() if region_code else None
        if region_code is not None and region_code not in US_REGIONS:
            raise ServiceWorkflowError("select a valid US state or territory code")
        where = "WHERE i.region_code=?" if region_code else ""
        args = (region_code,) if region_code else ()
        base = " FROM website_service_requests r LEFT JOIN website_service_intake i ON i.request_id=r.id "
        total = self.conn.execute("SELECT count(*)" + base + where, args).fetchone()[0]
        rows = self.conn.execute(
            """SELECT r.id,r.business_name,r.contact_email,r.package,r.status,r.created_at,
                      i.region_code,i.consent_recorded,i.draft_subject,i.draft_body""" + base + where +
            " ORDER BY r.created_at DESC,r.id DESC LIMIT ? OFFSET ?", (*args, limit, offset)).fetchall()
        return {"items": [dict(row) for row in rows], "total": total, "limit": limit,
                "offset": offset, "region_code": region_code,
                "automatic_send_enabled": False, "automatic_payment_enabled": False,
                "note": "Drafts require owner review; legacy records have unrecorded consent."}

    @locked
    def next_step(self, request_id: int, *, now: int | None = None) -> dict:
        """Offer an owner-only, read-only next step; never contact or transact."""
        row = self.conn.execute(
            """SELECT r.id,r.status,r.token_expires_at,i.consent_recorded
               FROM website_service_requests r
               LEFT JOIN website_service_intake i ON i.request_id=r.id
               WHERE r.id=?""", (int(request_id),),
        ).fetchone()
        if not row:
            raise LookupError("service request not found")
        status = row["status"]
        steps = {
            "RECEIVED": ("review_request", "Review the request and decide whether an authorized audit is appropriate."),
            "AUDITED": ("review_audit", "Review the audit evidence before preparing a proposal."),
            "PROPOSAL_READY": ("review_proposal", "Review the proposal and obtain customer approval through the existing workflow."),
            "AWAITING_CUSTOMER_APPROVAL": ("await_decision", "Wait for the customer's decision; do not assume approval."),
            "CUSTOMER_APPROVED": ("verify_payment", "Verify the payment and purchaser before beginning work through the existing delivery gate."),
            "CUSTOMER_DECLINED": ("respect_decline", "Respect the customer's decision; do not treat this request as a sale."),
            "IN_PROGRESS": ("review_delivery", "Review the work and existing payment status before recording delivery."),
            "DELIVERED": ("review_completion", "Review the completed delivery record; do not assume a review or referral was requested."),
        }
        action, summary = steps.get(status, ("manual_review", "Unrecognized request status; review manually before taking action."))
        current_time = int(time.time()) if now is None else now
        if status == "AWAITING_CUSTOMER_APPROVAL" and row["token_expires_at"] < current_time:
            action = "approval_link_expired"
            summary = "The approval link has expired; review the request manually. No customer approval is implied."
        consent = {1: "recorded", 0: "not_recorded"}.get(row["consent_recorded"], "unknown")
        return {
            "request_id": row["id"], "status": status,
            "contact_permission": consent,
            "next_action": action, "guidance": summary,
            "cautions": ["Check the current permission and applicable rules before any contact; recorded consent can change.",
                         "Customer approval and payment must be verified separately before delivery."],
            "automatic_contact": False, "automatic_payment": False, "automatic_execution": False,
        }

    @locked
    def record_audit(self, request_id: int, audit: dict) -> dict:
        item = self.get(request_id)
        if not item:
            raise LookupError("service request not found")
        if item["status"] != "RECEIVED":
            raise ServiceWorkflowError("audit can only be recorded for a new request")
        self.conn.execute(
            "UPDATE website_service_requests SET audit_json=?,status='AUDITED',updated_at=? WHERE id=?",
            (json.dumps(audit, separators=(",", ":")), int(time.time()), int(request_id)),
        )
        self.conn.commit()
        return self.get(request_id)

    @locked
    def record_proposal(self, request_id: int, proposal: dict) -> dict:
        item = self.get(request_id)
        if not item:
            raise LookupError("service request not found")
        if item["status"] != "AUDITED":
            raise ServiceWorkflowError("complete the website audit before drafting a proposal")
        self.conn.execute(
            "UPDATE website_service_requests SET proposal_json=?,status='PROPOSAL_READY',updated_at=? WHERE id=?",
            (json.dumps(proposal, separators=(",", ":")), int(time.time()), int(request_id)),
        )
        self.conn.commit()
        return self.get(request_id)

    @locked
    def issue_customer_approval(self, request_id: int) -> tuple[dict, str]:
        item = self.get(request_id)
        if not item:
            raise LookupError("service request not found")
        if item["status"] != "PROPOSAL_READY":
            raise ServiceWorkflowError("proposal must be ready before requesting customer approval")
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        expiry = int(time.time()) + 7 * 24 * 60 * 60
        self.conn.execute(
            """UPDATE website_service_requests SET status='AWAITING_CUSTOMER_APPROVAL',
               approval_token_hash=?,token_expires_at=?,updated_at=? WHERE id=?""",
            (token_hash, expiry, int(time.time()), int(request_id)),
        )
        self.conn.commit()
        return self.get(request_id), token

    @locked
    def get_public_approval(self, token: str) -> dict:
        if not token or len(token) > 200:
            raise LookupError("approval link is invalid or expired")
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        row = self.conn.execute(
            "SELECT * FROM website_service_requests WHERE approval_token_hash=?",
            (token_hash,),
        ).fetchone()
        if not row or row["status"] != "AWAITING_CUSTOMER_APPROVAL" or row["token_expires_at"] < int(time.time()):
            raise LookupError("approval link is invalid or expired")
        return {"business_name": row["business_name"], "website_url": row["website_url"],
                "package": row["package"], "proposal": json.loads(row["proposal_json"]),
                "expires_at": row["token_expires_at"]}

    @locked
    def customer_decide(self, token: str, decision: str) -> dict:
        if decision not in {"ACCEPTED", "DECLINED"}:
            raise ServiceWorkflowError("decision must be ACCEPTED or DECLINED")
        public = self.get_public_approval(token)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        status = "CUSTOMER_APPROVED" if decision == "ACCEPTED" else "CUSTOMER_DECLINED"
        cur = self.conn.execute(
            """UPDATE website_service_requests SET status=?,accepted_at=?,updated_at=?,
               approval_token_hash='' WHERE approval_token_hash=? AND status='AWAITING_CUSTOMER_APPROVAL'
               AND token_expires_at>=?""",
            (status, int(time.time()) if decision == "ACCEPTED" else 0,
             int(time.time()), token_hash, int(time.time())),
        )
        self.conn.commit()
        if cur.rowcount != 1:
            raise LookupError("approval link was already used")
        return {"status": status, "business_name": public["business_name"]}

    def update_delivery(self, request_id: int, status: str,
                        notes: str = "", deliverable_url: str = "",
                        payment_sale_id: str = "") -> dict:
        if status not in {"IN_PROGRESS", "DELIVERED"}:
            raise ServiceWorkflowError("delivery status must be IN_PROGRESS or DELIVERED")
        if not payment_sale_id or len(payment_sale_id) > 180:
            raise ServiceWorkflowError("a verified Gumroad payment reference is required")
        if status == "DELIVERED":
            parsed = urlparse(deliverable_url)
            if parsed.scheme != "https" or not parsed.hostname:
                raise ServiceWorkflowError("a public HTTPS deliverable URL is required")
            if len(notes.strip()) < 20:
                raise ServiceWorkflowError("delivery notes must describe the completed work")

        # Lock the check and write together. SQLite's write lock also serializes
        # separate processes using the same DB. Separate file connections avoid
        # sharing this transaction with concurrent FastAPI worker threads.
        with self._delivery_lock, self._shared_conn_lock():
            conn = self.conn if self.db_path == ":memory:" else sqlite3.connect(self.db_path, timeout=30)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("BEGIN IMMEDIATE")
                item = conn.execute("SELECT * FROM website_service_requests WHERE id=?", (int(request_id),)).fetchone()
                if not item:
                    raise LookupError("service request not found")
                if item["status"] not in {"CUSTOMER_APPROVED", "IN_PROGRESS"}:
                    raise ServiceWorkflowError("customer approval is required before delivery")
                if item["payment_sale_id"] and item["payment_sale_id"] != payment_sale_id:
                    raise ServiceWorkflowError("payment reference cannot be changed after work begins")
                used = conn.execute("""SELECT id FROM website_service_requests
                                    WHERE payment_sale_id=? AND id<>? LIMIT 1""",
                                    (payment_sale_id, int(request_id))).fetchone()
                if used:
                    raise ServiceWorkflowError("payment reference is already assigned to another request")
                conn.execute(
                    """UPDATE website_service_requests SET status=?,delivery_notes=?,
                       deliverable_url=?,payment_sale_id=?,updated_at=? WHERE id=?""",
                    (status, notes.strip()[:2000], deliverable_url.strip()[:2048],
                     payment_sale_id, int(time.time()), int(request_id)),
                )
                conn.commit()
            except Exception:
                if conn.in_transaction:
                    conn.rollback()
                raise
            finally:
                if conn is not self.conn:
                    conn.close()
        return self.get(request_id)
