"""Governed connector registry and routine ledger.

This module records connector capability/connection state and durable routine
runs. It deliberately does not store provider credentials or pretend that
ChatGPT-side OAuth connections are available to the GhostCorp server.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

CONNECTOR_CATALOG = [
    # connector id, display name, department, account state, notes
    ("github", "GitHub", "engineering", "verified", "Repository and CI operations"),
    ("cloudflare", "Cloudflare", "infrastructure", "verified", "DNS and edge infrastructure"),
    ("supabase", "Supabase", "data", "verified", "GhostCorp project observed healthy"),
    ("render", "Render", "infrastructure", "verified", "Nine GhostCorp web services observed"),
    ("vercel", "Vercel", "infrastructure", "verified", "Hobby account; guard against billable usage"),
    ("notion", "Notion", "knowledge", "verified", "Ghost Corp workspace"),
    ("dropbox", "Dropbox", "files", "verified", "Root folder accessible"),
    ("sharepoint", "Microsoft SharePoint", "files", "verified", "Ghost Corp account"),
    ("outlook", "Microsoft Outlook", "communications", "verified", "Ghost Corp mailbox profile"),
    ("wix", "Wix", "website", "verified", "GhostCorp account"),
    ("figma", "Figma", "design", "verified", "Ghost Corp team; View seat"),
    ("metricool", "Metricool", "growth", "verified", "TikTok, Instagram and YouTube profiles observed"),
    ("gmail", "Gmail", "communications", "unverified", "Tool available; profile response did not confirm identity"),
    ("todoist", "Todoist", "productivity", "unverified", "Tool available; account identity not checked"),
    ("adobe", "Adobe", "creative", "unverified", "Tool available; account not verified"),
    ("canva", "Canva", "creative", "unverified", "Tool available; account not verified"),
    ("elevenlabs", "ElevenLabs", "ai_voice", "unverified", "Tool available; account not verified"),
    ("descript", "Descript", "creative", "unverified", "Tool available; account not verified"),
    ("magnific", "Magnific", "creative", "unverified", "Tool available; account not verified"),
    ("higgsfield", "Higgsfield", "creative", "unverified", "Tool available; account not verified"),
    ("runcomfy_image", "RunComfy Image", "creative", "unverified", "Tool available; account not verified"),
    ("runcomfy_video", "RunComfy Image-to-Video", "creative", "unverified", "Tool available; account not verified"),
    ("empiriolabs", "EmpirioLabs AI", "ai_models", "unverified", "Tool available; account not verified"),
    ("tubealfred", "TubeAlfred", "growth", "unverified", "Tool available; account not verified"),
    ("vidiq", "vidIQ", "growth", "unverified", "Tool available; account not verified"),
    ("apollo", "Apollo.io", "sales", "unverified", "Tool available; account not verified"),
    ("honeybook", "HoneyBook", "sales", "unverified", "Tool available; account not verified"),
    ("paypal", "PayPal", "finance", "unverified", "Tool available; account not verified"),
    ("ads_manager", "ChatGPT Ads Manager", "growth", "unverified", "Tool available; account not verified"),
    ("windsor", "Windsor.ai", "analytics", "unverified", "Tool available; account not verified"),
    ("shop", "Shop", "commerce", "unverified", "Tool available; account not verified"),
    ("etsy", "Etsy", "commerce", "unverified", "Tool available; account not verified"),
    ("finances", "ChatGPT Finances", "finance", "unverified", "Tool available; account/data access not assumed"),
    ("alpaca", "Alpaca", "finance", "unverified", "Tool available; account not verified"),
    ("binance", "Binance", "finance", "unverified", "Tool available; account not verified"),
    ("blockscout", "Blockscout", "blockchain", "unverified", "Tool available; account not verified"),
    ("remote_desktop", "Remote Desktop Commander", "infrastructure", "unverified", "Tool available; host connection not verified"),
    ("floot", "Floot", "development", "unverified", "Tool available; account not verified"),
    ("lovable", "Lovable", "development", "unverified", "Tool available; account not verified"),
    ("firecrawl", "Firecrawl", "research", "unverified", "Tool available; account not verified"),
    ("exa", "Exa", "research", "unverified", "Tool available; account not verified"),
    ("parallel", "Parallel", "research", "unverified", "Tool available; account not verified"),
    ("undermind", "Undermind", "research", "unverified", "Tool available; account not verified"),
    ("data", "Data", "analytics", "unverified", "Tool available; account not verified"),
    ("bitdefender", "Bitdefender", "security", "unverified", "Tool available; account not verified"),
    ("malwarebytes", "Malwarebytes", "security", "unverified", "Tool available; account not verified"),
    ("privacyhawk", "PrivacyHawk", "privacy", "unverified", "Tool available; account not verified"),
    ("ajaxx_scrubber", "AJAXX Data Scrubber", "privacy", "unverified", "Tool available; account not verified"),
    ("toolcheck", "ToolCheck", "security", "unverified", "Tool available; account not verified"),
    ("isthisspam", "IsThisSpam", "security", "unverified", "Tool available; account not verified"),
    ("rebound_scam", "Rebound Scam Assistant", "security", "unverified", "Tool available; account not verified"),
    ("relay_shield", "RelayShield Scam Checks", "security", "unverified", "Tool available; account not verified"),
    ("certscore", "CertScore Privacy Scanner", "security", "unverified", "Tool available; account not verified"),
    ("radar_lite", "Radar Lite", "security", "unverified", "Tool available; account not verified"),
    ("ansvar", "Ansvar Gateway", "compliance", "unverified", "Tool available; account not verified"),
    ("daybreak", "Daybreak Defense Factory", "security", "unverified", "Tool available; account not verified"),
    ("cookieyes", "CookieYes", "compliance", "unverified", "Tool available; account not verified"),
    ("neura_relay", "Neura Relay", "governance", "unverified", "Tool available; account not verified"),
    ("is_it_legit", "Is It Legit", "security", "unverified", "Tool available; account not verified"),
    ("linkedin", "LinkedIn", "sales", "unverified", "Tool available; account not verified"),
    ("zillow", "Zillow", "research", "unverified", "Tool available; account not verified"),
    ("kleinanzeigen", "Kleinanzeigen", "commerce", "unverified", "Tool available; account not verified"),
    ("soluvery", "Soluvery", "privacy", "unverified", "Tool available; account not verified"),
    ("proofx", "ProofX", "governance", "unverified", "Tool available; account not verified"),
    ("smartphonekey", "SmartphoneKey", "iot", "unverified", "Tool available; device/lock authorization not verified"),
    ("make_app", "Make App", "development", "unverified", "Tool available; account not verified"),
    ("plugin_management", "Plugin Management", "platform", "available", "Discovery and permission administration"),
    ("files", "ChatGPT Files", "files", "available", "Conversation and Library file access"),
    ("automations", "ChatGPT Automations", "platform", "available", "Scheduled task management"),
]

ROUTINE_CATALOG = [
    ("infra_health_15m", "Infrastructure health sweep", 15, ["github", "cloudflare", "supabase", "render", "vercel"], "read_only", "Check deployment status, service health, recent errors and database availability. Never restart or deploy automatically."),
    ("connector_health_60m", "Connector health sweep", 60, ["github", "notion", "dropbox", "sharepoint", "outlook", "wix", "figma", "metricool"], "read_only", "Refresh connection state and record evidence timestamps. Do not change permissions or reconnect accounts."),
    ("work_queue_15m", "Work queue inspection", 15, ["github", "supabase", "render"], "read_only", "Inspect pending, failed and stale jobs; detect duplicates and retry exhaustion. Do not replay external side effects."),
    ("growth_daily", "Daily growth review", 1440, ["metricool", "vidiq", "tubealfred", "canva", "adobe", "descript"], "draft_only", "Review approved-channel performance, prepare content drafts and report retention, engagement and conversion. Publishing requires approval."),
    ("sales_daily", "Daily sales operations review", 1440, ["apollo", "honeybook", "outlook", "notion"], "draft_only", "Review authorized pipeline records, prepare follow-ups and draft proposals. No unsolicited contact or sending."),
    ("finance_daily", "Daily finance reconciliation", 1440, ["paypal", "finances", "alpaca", "binance"], "read_only", "Read permitted balances and transaction states, flag discrepancies. Never trade, transfer, invoice or pay automatically."),
    ("security_daily", "Daily security and privacy review", 1440, ["cloudflare", "github", "bitdefender", "malwarebytes", "privacyhawk", "toolcheck", "isthisspam"], "read_only", "Review findings and dependency alerts; prioritize remediation. No scanning outside authorized scope or destructive changes."),
    ("creative_weekly", "Weekly creative asset review", 10080, ["figma", "canva", "adobe", "elevenlabs", "descript", "magnific", "higgsfield"], "draft_only", "Review brand assets and production backlog; create drafts only, with cost checks before generation."),
    ("access_weekly", "Weekly access and permission review", 10080, ["plugin_management", "github", "cloudflare", "supabase", "notion", "dropbox"], "read_only", "Compare granted scopes with required capabilities and flag excessive access. Never change grants automatically."),
    ("backup_weekly", "Weekly backup and recovery review", 10080, ["supabase", "dropbox", "github", "render"], "read_only", "Verify backup evidence, retention and restore-test freshness. Never overwrite or restore production automatically."),
    ("github_repository_inventory_15m", "GitHub repository metadata check", 15, ["github"], "read_only", "Read allowlisted repository metadata only. Never write, publish, change permissions or infer account identity from repository metadata."),
]

SECRET_PATTERNS = [
    re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+"),
    re.compile(r"(?i)(access[_-]?token|refresh[_-]?token|api[_-]?key|client[_-]?secret|password|cookie)(\s*[:=]\s*)[^\s,;]+"),
]


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _safe_text(value: str, limit: int = 1200) -> str:
    text = str(value or "")[:limit]
    for pattern in SECRET_PATTERNS:
        text = pattern.sub(r"\1[REDACTED]", text)
    return text


class ConnectorOps:
    def __init__(self, db_path: str):
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        if db_path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS connector_registry (
                connector_id TEXT PRIMARY KEY, name TEXT NOT NULL, department TEXT NOT NULL,
                connection_state TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
                health_state TEXT NOT NULL DEFAULT 'unknown', last_checked_at TEXT NOT NULL DEFAULT '',
                evidence_ref TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS connector_ops_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
                actor TEXT NOT NULL, event_type TEXT NOT NULL, subject TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT ''
            );
            CREATE TRIGGER IF NOT EXISTS connector_ops_events_no_update
              BEFORE UPDATE ON connector_ops_events BEGIN SELECT RAISE(ABORT, 'append-only'); END;
            CREATE TRIGGER IF NOT EXISTS connector_ops_events_no_delete
              BEFORE DELETE ON connector_ops_events BEGIN SELECT RAISE(ABORT, 'append-only'); END;
            CREATE TABLE IF NOT EXISTS connector_routines (
                routine_id TEXT PRIMARY KEY, name TEXT NOT NULL, interval_minutes INTEGER NOT NULL,
                connector_ids TEXT NOT NULL, mode TEXT NOT NULL, instructions TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1, last_run_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS connector_routine_runs (
                run_id INTEGER PRIMARY KEY AUTOINCREMENT, routine_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL UNIQUE, status TEXT NOT NULL,
                actor TEXT NOT NULL, created_at TEXT NOT NULL, completed_at TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL DEFAULT '', evidence_json TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE IF NOT EXISTS connector_approvals (
                approval_id INTEGER PRIMARY KEY AUTOINCREMENT, action_type TEXT NOT NULL,
                target TEXT NOT NULL, payload_summary TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                requested_by TEXT NOT NULL, requested_at TEXT NOT NULL, decided_by TEXT NOT NULL DEFAULT '',
                decided_at TEXT NOT NULL DEFAULT '', decision_note TEXT NOT NULL DEFAULT ''
            );
        """)
        self.conn.commit()
        self._seed()

    def _seed(self):
        now = _now()
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                for cid, name, dept, state, notes in CONNECTOR_CATALOG:
                    self.conn.execute("""INSERT OR IGNORE INTO connector_registry
                        (connector_id,name,department,connection_state,notes,updated_at)
                        VALUES (?,?,?,?,?,?)""", (cid, name, dept, state, notes, now))
                for rid, name, interval, cids, mode, instructions in ROUTINE_CATALOG:
                    self.conn.execute("""INSERT OR IGNORE INTO connector_routines
                        (routine_id,name,interval_minutes,connector_ids,mode,instructions,updated_at)
                        VALUES (?,?,?,?,?,?,?)""",
                        (rid, name, interval, json.dumps(cids), mode, instructions, now))
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise

    def connectors(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM connector_registry ORDER BY department,name").fetchall()
        return [dict(r) for r in rows]

    def routines(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM connector_routines ORDER BY interval_minutes,routine_id").fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["connector_ids"] = json.loads(item["connector_ids"])
            item["enabled"] = bool(item["enabled"])
            result.append(item)
        return result

    def record_health(self, connector_id: str, state: str, evidence_ref: str, actor: str) -> dict:
        if state not in {"healthy", "degraded", "failed", "needs_auth", "unknown"}:
            raise ValueError("unsupported health state")
        with self.lock:
            cur = self.conn.execute("""UPDATE connector_registry SET health_state=?,
                last_checked_at=?, evidence_ref=?, updated_at=? WHERE connector_id=?""",
                (state, _now(), _safe_text(evidence_ref, 300), _now(), connector_id))
            if cur.rowcount != 1:
                self.conn.rollback()
                raise LookupError("connector not found")
            self.conn.execute("""INSERT INTO connector_ops_events
                (at,actor,event_type,subject,detail) VALUES (?,?,?,?,?)""",
                (_now(), _safe_text(actor,120), "connector_health_recorded", connector_id,
                 _safe_text(state + " " + evidence_ref, 500)))
            self.conn.commit()
            return dict(self.conn.execute("SELECT * FROM connector_registry WHERE connector_id=?",
                                          (connector_id,)).fetchone())

    def create_run(self, routine_id: str, idempotency_key: str, actor: str) -> dict:
        if len(idempotency_key) < 8 or len(idempotency_key) > 160:
            raise ValueError("a bounded idempotency key is required")
        with self.lock:
            routine = self.conn.execute("SELECT * FROM connector_routines WHERE routine_id=? AND enabled=1",
                                        (routine_id,)).fetchone()
            if not routine:
                raise LookupError("enabled routine not found")
            cur = self.conn.execute("""INSERT OR IGNORE INTO connector_routine_runs
                (routine_id,idempotency_key,status,actor,created_at)
                VALUES (?,?,?,?,?)""", (routine_id, idempotency_key, "planned", _safe_text(actor,120), _now()))
            if cur.rowcount == 1:
                self.conn.execute("""INSERT INTO connector_ops_events
                    (at,actor,event_type,subject,detail) VALUES (?,?,?,?,?)""",
                    (_now(), _safe_text(actor,120), "routine_run_planned", routine_id,
                     _safe_text(idempotency_key,160)))
            self.conn.commit()
            row = self.conn.execute("SELECT * FROM connector_routine_runs WHERE idempotency_key=?",
                                    (idempotency_key,)).fetchone()
            if row["routine_id"] != routine_id:
                raise ValueError("idempotency key is already assigned to another routine")
            return dict(row)

    def complete_run(self, run_id: int, status: str, summary: str, evidence: list[str], actor: str = "routine_worker") -> dict:
        if status not in {"succeeded", "partial", "failed", "blocked"}:
            raise ValueError("unsupported run status")
        if len(evidence) > 20:
            raise ValueError("too many evidence references")
        safe_evidence = [_safe_text(x, 300) for x in evidence]
        with self.lock:
            now = _now()
            cur = self.conn.execute("""UPDATE connector_routine_runs SET status=?,completed_at=?,
                summary=?,evidence_json=? WHERE run_id=? AND status='planned'""",
                (status, now, _safe_text(summary), json.dumps(safe_evidence), run_id))
            if cur.rowcount != 1:
                self.conn.rollback()
                raise LookupError("planned run not found or already completed")
            row = self.conn.execute("SELECT routine_id FROM connector_routine_runs WHERE run_id=?",
                                    (run_id,)).fetchone()
            self.conn.execute("UPDATE connector_routines SET last_run_at=?,updated_at=? WHERE routine_id=?",
                              (now, now, row["routine_id"]))
            self.conn.execute("""INSERT INTO connector_ops_events
                (at,actor,event_type,subject,detail) VALUES (?,?,?,?,?)""",
                (now, _safe_text(actor, 120), "routine_run_completed", str(run_id),
                 _safe_text(status + ": " + summary, 800)))
            self.conn.commit()
            return dict(self.conn.execute("SELECT * FROM connector_routine_runs WHERE run_id=?",
                                          (run_id,)).fetchone())

    def request_approval(self, action_type: str, target: str, summary: str, actor: str) -> dict:
        if action_type not in {"publish", "send_message", "spend", "payment", "delete",
                               "permission_change", "production_change", "external_contact"}:
            raise ValueError("unsupported approval action type")
        if not target.strip() or not summary.strip():
            raise ValueError("target and summary are required")
        with self.lock:
            cur = self.conn.execute("""INSERT INTO connector_approvals
                (action_type,target,payload_summary,requested_by,requested_at)
                VALUES (?,?,?,?,?)""",
                (action_type, _safe_text(target,240), _safe_text(summary,1000),
                 _safe_text(actor,120), _now()))
            approval_id = cur.lastrowid
            self.conn.execute("""INSERT INTO connector_ops_events
                (at,actor,event_type,subject,detail) VALUES (?,?,?,?,?)""",
                (_now(), _safe_text(actor,120), "approval_requested", str(approval_id),
                 _safe_text(action_type + ": " + target, 500)))
            self.conn.commit()
            return dict(self.conn.execute("SELECT * FROM connector_approvals WHERE approval_id=?",
                                          (approval_id,)).fetchone())

    def decide_approval(self, approval_id: int, decision: str, actor: str, note: str = "") -> dict:
        if decision not in {"approved", "rejected"}:
            raise ValueError("decision must be approved or rejected")
        with self.lock:
            cur = self.conn.execute("""UPDATE connector_approvals SET status=?,decided_by=?,
                decided_at=?,decision_note=? WHERE approval_id=? AND status='pending'""",
                (decision, _safe_text(actor,120), _now(), _safe_text(note,800), approval_id))
            if cur.rowcount != 1:
                self.conn.rollback()
                raise LookupError("pending approval not found or already decided")
            self.conn.execute("""INSERT INTO connector_ops_events
                (at,actor,event_type,subject,detail) VALUES (?,?,?,?,?)""",
                (_now(), _safe_text(actor,120), "approval_" + decision, str(approval_id),
                 _safe_text(note,500)))
            self.conn.commit()
            return dict(self.conn.execute("SELECT * FROM connector_approvals WHERE approval_id=?",
                                          (approval_id,)).fetchone())

    def approvals(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        with self.lock:
            rows = self.conn.execute("SELECT * FROM connector_approvals ORDER BY approval_id DESC LIMIT ?",
                                     (limit,)).fetchall()
        return [dict(row) for row in rows]

    def events(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        with self.lock:
            rows = self.conn.execute("SELECT * FROM connector_ops_events ORDER BY event_id DESC LIMIT ?",
                                     (limit,)).fetchall()
        return [dict(row) for row in rows]

    def runs(self, limit: int = 50) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        with self.lock:
            rows = self.conn.execute("SELECT * FROM connector_routine_runs ORDER BY run_id DESC LIMIT ?",
                                     (limit,)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["evidence"] = json.loads(item.pop("evidence_json"))
            result.append(item)
        return result

    def due_routines(self, now_epoch: float | None = None) -> list[dict]:
        """Return due routine definitions; this is advisory until a worker claims them."""
        now_epoch = now_epoch if now_epoch is not None else time.time()
        routines = self.routines()
        due = []
        for routine in routines:
            last = routine["last_run_at"]
            if not last:
                due.append(routine)
                continue
            try:
                last_epoch = datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
            except ValueError:
                due.append(routine)
                continue
            if now_epoch - last_epoch >= routine["interval_minutes"] * 60:
                due.append(routine)
        return due


class HealthIn(BaseModel):
    state: str = Field(pattern=r"^(healthy|degraded|failed|needs_auth|unknown)$")
    evidence_ref: str = Field(default="", max_length=300)


class RoutineRunIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)


class RoutineCompleteIn(BaseModel):
    status: str = Field(pattern=r"^(succeeded|partial|failed|blocked)$")
    summary: str = Field(default="", max_length=1200)
    evidence: list[str] = Field(default_factory=list, max_length=20)


class ApprovalRequestIn(BaseModel):
    action_type: str = Field(min_length=3, max_length=40)
    target: str = Field(min_length=1, max_length=240)
    summary: str = Field(min_length=1, max_length=1000)


class ApprovalDecisionIn(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected)$")
    note: str = Field(default="", max_length=800)


def build_connector_router(ops: ConnectorOps, require_owner, guard_mutation, actor_for_request):
    router = APIRouter(prefix="/api/connectors", tags=["connectors"])

    @router.get("")
    def list_connectors(_=Depends(require_owner)):
        items = ops.connectors()
        counts: dict[str, int] = {}
        for item in items:
            counts[item["connection_state"]] = counts.get(item["connection_state"], 0) + 1
        return {"items": items, "total": len(items), "connection_state_counts": counts,
                "credential_policy": "provider secrets are never stored in this registry"}

    @router.get("/routines")
    def list_routines(_=Depends(require_owner)):
        return {"items": ops.routines()}

    @router.get("/runs")
    def list_runs(limit: int = 50, _=Depends(require_owner)):
        return {"items": ops.runs(limit)}

    @router.get("/due")
    def list_due(_=Depends(require_owner)):
        return {"items": ops.due_routines(), "dispatch_mode": "advisory_only",
                "note": "A separate authorized worker must claim and execute due routines."}

    @router.get("/events")
    def list_events(limit: int = 100, _=Depends(require_owner)):
        return {"items": ops.events(limit)}

    @router.get("/approvals")
    def list_approvals(limit: int = 100, _=Depends(require_owner)):
        return {"items": ops.approvals(limit)}

    @router.post("/approvals")
    def request_approval(payload: ApprovalRequestIn, request: Request,
                         _=Depends(require_owner)):
        guard_mutation()
        try:
            return ops.request_approval(payload.action_type, payload.target,
                                        payload.summary, actor_for_request(request))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/approvals/{approval_id}/decision")
    def decide_approval(approval_id: int, payload: ApprovalDecisionIn, request: Request,
                        _=Depends(require_owner)):
        guard_mutation()
        try:
            return ops.decide_approval(approval_id, payload.decision,
                                       actor_for_request(request), payload.note)
        except LookupError as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/{connector_id}/health")
    def record_health(connector_id: str, payload: HealthIn,
                      request: Request, _=Depends(require_owner)):
        guard_mutation()
        try:
            return ops.record_health(connector_id, payload.state, payload.evidence_ref,
                                     actor_for_request(request))
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc

    @router.post("/routines/{routine_id}/runs")
    def create_run(routine_id: str, payload: RoutineRunIn,
                   request: Request, _=Depends(require_owner)):
        guard_mutation()
        try:
            return ops.create_run(routine_id, payload.idempotency_key, actor_for_request(request))
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/runs/{run_id}/complete")
    def complete_run(run_id: int, payload: RoutineCompleteIn, request: Request,
                     _=Depends(require_owner)):
        guard_mutation()
        try:
            return ops.complete_run(run_id, payload.status, payload.summary, payload.evidence,
                                    actor_for_request(request))
        except LookupError as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    return router
