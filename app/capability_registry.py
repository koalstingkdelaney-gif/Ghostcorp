"""Persistent, owner-only capability catalogue using the existing AIRegistry SQLite authority.

Capability discovery is metadata-only: a record never grants tool or system access.
"""
from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from .ai_intelligence import PrivateValidationRoute

MAX_TERMS = 20
MAX_QUERY_TERMS = 8
STATUSES = ("PROPOSED", "DESIGNED", "IMPLEMENTED", "TESTED", "DEPLOYED", "LIVE", "DEPRECATED", "BLOCKED")
TAG = Annotated[str, StringConstraints(min_length=1, max_length=64, strip_whitespace=True)]
SHORT = Annotated[str, StringConstraints(min_length=1, max_length=180, strip_whitespace=True)]
TERM_RE = re.compile(r"[^\w+#.:-]+", re.UNICODE)


def normalize_term(value: str) -> str:
    """Stable, conservative search normalization; preserve meaningful tech punctuation."""
    value = unicodedata.normalize("NFKC", value).casefold().strip()
    value = re.sub(r"\s+", " ", value)
    return value


def normalize_terms(values: list[str], *, maximum: int = MAX_TERMS) -> list[str]:
    if len(values) > maximum:
        raise ValueError(f"at most {maximum} terms are allowed")
    result, seen = [], set()
    for raw in values:
        term = normalize_term(raw)
        if not term or len(term) > 64 or any(ord(c) < 32 or ord(c) == 127 for c in term):
            raise ValueError("invalid keyword or alias")
        if term not in seen:
            seen.add(term)
            result.append(term)
    return result


class CapabilityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_id: Annotated[str, StringConstraints(pattern=r"^GC-[A-Z0-9_]+-\d{3,6}$", max_length=80)] | None = None
    name: SHORT
    summary: Annotated[str, StringConstraints(min_length=1, max_length=2000, strip_whitespace=True)]
    department: TAG
    domain: TAG
    task_types: list[TAG] = Field(default_factory=list, max_length=20)
    keywords: list[SHORT] = Field(default_factory=list, max_length=MAX_TERMS)
    aliases: list[SHORT] = Field(default_factory=list, max_length=MAX_TERMS)
    prerequisites: list[SHORT] = Field(default_factory=list, max_length=30)
    permissions: list[TAG] = Field(default_factory=list, max_length=20)
    safety_class: Literal["general", "sensitive", "high_risk"] = "general"
    evidence: list[dict] = Field(default_factory=list, max_length=20)
    version: Annotated[str, StringConstraints(pattern=r"^\d+\.\d+\.\d+$", max_length=24)] = "0.1.0"

    @field_validator("department", "domain", mode="before")
    @classmethod
    def normalize_taxonomy(cls, value):
        return normalize_term(str(value))

    @field_validator("task_types", "permissions", mode="before")
    @classmethod
    def normalize_tags(cls, values):
        return [normalize_term(str(v)).replace(" ", "-") for v in values]

    @field_validator("keywords", "aliases", mode="before")
    @classmethod
    def normalize_keyword_values(cls, values):
        return normalize_terms(values)

    @model_validator(mode="after")
    def validate_distinct_terms(self):
        overlap = set(self.keywords) & set(self.aliases)
        if overlap:
            raise ValueError("a term cannot be both a keyword and an alias")
        return self


class CapabilityUpdate(CapabilityInput):
    expected_version: Annotated[str, StringConstraints(pattern=r"^\d+\.\d+\.\d+$", max_length=24)]


class CapabilityTransition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["PROPOSED", "DESIGNED", "IMPLEMENTED", "TESTED", "DEPLOYED", "LIVE", "DEPRECATED", "BLOCKED"]
    evidence_note: Annotated[str, StringConstraints(max_length=1000)] = ""

class CapabilityRetrieveInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: Annotated[str, StringConstraints(min_length=1, max_length=500, strip_whitespace=True)]
    limit: int = Field(default=10, ge=1, le=20)
    department: str | None = Field(default=None, max_length=64)
    domain: str | None = Field(default=None, max_length=64)
    allowed_permissions: list[TAG] = Field(default_factory=lambda: ["read_only"], max_length=20)
    include_high_risk: bool = False


class CapabilityRegistry:
    def __init__(self, ai_registry):
        self.registry = ai_registry
        with self.registry.connection() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS gc_capabilities (
              id TEXT PRIMARY KEY,
              external_id TEXT,
              name TEXT NOT NULL COLLATE NOCASE,
              summary TEXT NOT NULL,
              department TEXT NOT NULL,
              domain TEXT NOT NULL,
              task_types TEXT NOT NULL,
              keywords TEXT NOT NULL,
              aliases TEXT NOT NULL,
              prerequisites TEXT NOT NULL,
              permissions TEXT NOT NULL,
              safety_class TEXT NOT NULL,
              evidence TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'PROPOSED',
              version TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              UNIQUE(name, department, domain)
            );
            CREATE INDEX IF NOT EXISTS gc_capabilities_taxonomy_idx
              ON gc_capabilities(department, domain, status);
            CREATE INDEX IF NOT EXISTS gc_capabilities_status_idx ON gc_capabilities(status);
            CREATE TABLE IF NOT EXISTS gc_capability_history (
              id TEXT PRIMARY KEY,
              capability_id TEXT NOT NULL REFERENCES gc_capabilities(id),
              actor TEXT NOT NULL,
              action TEXT NOT NULL,
              old_version TEXT,
              new_version TEXT,
              detail TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            );
            """)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(gc_capabilities)")}
            if "external_id" not in columns:
                conn.execute("ALTER TABLE gc_capabilities ADD COLUMN external_id TEXT")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS gc_capabilities_external_id_idx ON gc_capabilities(external_id) WHERE external_id IS NOT NULL")

    @staticmethod
    def _record(row):
        item = dict(row)
        for key in ("task_types", "keywords", "aliases", "prerequisites", "permissions", "evidence"):
            item[key] = json.loads(item[key])
        return item

    @staticmethod
    def _audit(conn, capability_id, actor, action, old_version, new_version, detail):
        conn.execute("""INSERT INTO gc_capability_history
          (id, capability_id, actor, action, old_version, new_version, detail)
          VALUES (?, ?, ?, ?, ?, ?, ?)""",
          (str(uuid.uuid4()), capability_id, actor, action, old_version, new_version,
           json.dumps(detail, ensure_ascii=False)[:12000]))

    def create(self, payload: CapabilityInput, actor: str):
        ident = "GC-CAP-" + uuid.uuid4().hex[:16].upper()
        values = (ident, payload.external_id, payload.name, payload.summary, payload.department, payload.domain,
                  json.dumps(payload.task_types), json.dumps(payload.keywords), json.dumps(payload.aliases),
                  json.dumps(payload.prerequisites), json.dumps(payload.permissions), payload.safety_class,
                  json.dumps(payload.evidence), payload.version)
        with self.registry.connection() as conn:
            try:
                conn.execute("""INSERT INTO gc_capabilities
                  (id,external_id,name,summary,department,domain,task_types,keywords,aliases,prerequisites,
                   permissions,safety_class,evidence,version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", values)
            except sqlite3.IntegrityError as exc:
                if "UNIQUE constraint failed" in str(exc):
                    raise ValueError("capability already exists in this department and domain") from exc
                raise
            self._audit(conn, ident, actor, "created", None, payload.version, {"status": "PROPOSED"})
            row = conn.execute("SELECT * FROM gc_capabilities WHERE id=?", (ident,)).fetchone()
            return self._record(row)

    def get(self, ident):
        with self.registry.connection() as conn:
            row = conn.execute("SELECT * FROM gc_capabilities WHERE id=?", (ident,)).fetchone()
            return self._record(row) if row else None

    def list(self, limit=50, offset=0, department=None, domain=None, status=None):
        clauses, params = [], []
        for field, value in (("department", department), ("domain", domain), ("status", status)):
            if value:
                clauses.append(field + "=?")
                params.append(normalize_term(value) if field != "status" else value.upper())
        sql = "SELECT * FROM gc_capabilities" + (" WHERE " + " AND ".join(clauses) if clauses else "")
        with self.registry.connection() as conn:
            rows = conn.execute(sql + " ORDER BY department,domain,name,id LIMIT ? OFFSET ?",
                                (*params, limit, offset)).fetchall()
            return [self._record(row) for row in rows]

    def search(self, query, limit=20, offset=0, department=None, domain=None, status=None):
        tokens = [normalize_term(t) for t in re.findall(r"[\w+#.:-]+", query, re.UNICODE)]
        tokens = list(dict.fromkeys(t for t in tokens if t))[:MAX_QUERY_TERMS]
        if not tokens:
            return []
        clauses, params = [], []
        for token in tokens:
            like = "%" + token.replace("%", "\\%").replace("_", "\\_") + "%"
            clauses.append("(lower(name) LIKE ? ESCAPE '\\' OR lower(summary) LIKE ? ESCAPE '\\' "
                           "OR lower(keywords) LIKE ? ESCAPE '\\' OR lower(aliases) LIKE ? ESCAPE '\\' "
                           "OR lower(department) LIKE ? ESCAPE '\\' OR lower(domain) LIKE ? ESCAPE '\\' "
                           "OR lower(task_types) LIKE ? ESCAPE '\\')")
            params.extend([like] * 7)
        where = "(" + " OR ".join(clauses) + ")"
        for field, value in (("department", department), ("domain", domain), ("status", status)):
            if value:
                where += " AND " + field + "=?"
                params.append(normalize_term(value) if field != "status" else value.upper())
        with self.registry.connection() as conn:
            rows = conn.execute("SELECT * FROM gc_capabilities WHERE " + where + " LIMIT 1000", params).fetchall()
        ranked = []
        for row in rows:
            item = self._record(row)
            hay = {
                "name": normalize_term(item["name"]),
                "summary": normalize_term(item["summary"]),
                "keywords": " ".join(item["keywords"]),
                "aliases": " ".join(item["aliases"]),
                "department": item["department"],
                "domain": item["domain"],
                "task_types": " ".join(item["task_types"]),
            }
            score, matched = 0, []
            for token in tokens:
                fields = [key for key, text in hay.items() if token in text]
                if fields:
                    matched.append(token)
                    score += (12 if "name" in fields and hay["name"] == token else
                              8 if "name" in fields else 6 if "aliases" in fields else
                              5 if "keywords" in fields else 3 if "task_types" in fields else 2)
            if score:
                item["match"] = {"score": score, "terms": matched}
                ranked.append(item)
        ranked.sort(key=lambda x: (-x["match"]["score"], x["department"], x["domain"], x["name"]))
        return ranked[offset:offset + limit]

    def update(self, ident, payload: CapabilityUpdate, actor):
        current = self.get(ident)
        if not current:
            raise LookupError("capability not found")
        if current["version"] != payload.expected_version:
            raise RuntimeError("version conflict")
        data = payload.model_dump(exclude={"expected_version"})
        with self.registry.connection() as conn:
            cur = conn.execute("""UPDATE gc_capabilities SET name=?,summary=?,department=?,domain=?,
              task_types=?,keywords=?,aliases=?,prerequisites=?,permissions=?,safety_class=?,evidence=?,
              version=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
              WHERE id=? AND version=?""",
              (data["name"],data["summary"],data["department"],data["domain"],
               json.dumps(data["task_types"]),json.dumps(data["keywords"]),json.dumps(data["aliases"]),
               json.dumps(data["prerequisites"]),json.dumps(data["permissions"]),data["safety_class"],
               json.dumps(data["evidence"]),data["version"],ident,payload.expected_version))
            if cur.rowcount != 1:
                raise RuntimeError("version conflict")
            self._audit(conn, ident, actor, "updated", current["version"], data["version"], data)
            row = conn.execute("SELECT * FROM gc_capabilities WHERE id=?", (ident,)).fetchone()
            return self._record(row)

    def transition(self, ident, payload: CapabilityTransition, actor):
        current = self.get(ident)
        if not current:
            raise LookupError("capability not found")
        allowed = {
            "PROPOSED": {"DESIGNED", "BLOCKED"},
            "DESIGNED": {"IMPLEMENTED", "BLOCKED", "PROPOSED"},
            "IMPLEMENTED": {"TESTED", "BLOCKED", "DESIGNED"},
            "TESTED": {"DEPLOYED", "BLOCKED", "IMPLEMENTED"},
            "DEPLOYED": {"LIVE", "BLOCKED", "TESTED"},
            "LIVE": {"DEPRECATED", "BLOCKED"},
            "BLOCKED": {"PROPOSED", "DESIGNED", "IMPLEMENTED", "TESTED"},
            "DEPRECATED": set(),
        }
        if payload.status not in allowed[current["status"]]:
            raise ValueError("invalid lifecycle transition")
        if payload.status in {"TESTED", "DEPLOYED", "LIVE"} and not payload.evidence_note.strip():
            raise ValueError("evidence note required for tested, deployed, and live status")
        with self.registry.connection() as conn:
            conn.execute("UPDATE gc_capabilities SET status=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                         (payload.status, ident))
            self._audit(conn, ident, actor, "status_transition", current["version"], current["version"],
                        {"from": current["status"], "to": payload.status, "evidence_note": payload.evidence_note})
            row = conn.execute("SELECT * FROM gc_capabilities WHERE id=?", (ident,)).fetchone()
            return self._record(row)

    def history(self, ident, limit=100):
        with self.registry.connection() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM gc_capability_history WHERE capability_id=? ORDER BY created_at,id LIMIT ?",
                (ident, limit)).fetchall()]

    def stats(self):
        with self.registry.connection() as conn:
            total = conn.execute("SELECT count(*) FROM gc_capabilities").fetchone()[0]
            rows = conn.execute("SELECT status, count(*) AS count FROM gc_capabilities GROUP BY status").fetchall()
            departments = conn.execute("SELECT count(DISTINCT department) FROM gc_capabilities").fetchone()[0]
            return {"total_records": total, "departments": departments,
                    "by_status": {row["status"]: row["count"] for row in rows},
                    "execution_enabled": False}

    def retrieve(self, payload: CapabilityRetrieveInput):
        candidates = self.search(payload.query, limit=100, offset=0,
                                 department=payload.department, domain=payload.domain)
        allowed = {normalize_term(value).replace(" ", "-") for value in payload.allowed_permissions}
        results = []
        for item in candidates:
            if item["status"] in {"BLOCKED", "DEPRECATED"}:
                continue
            if item["safety_class"] == "high_risk" and not payload.include_high_risk:
                continue
            required = set(item["permissions"])
            if not required or not required.issubset(allowed):
                continue
            item["execution_allowed"] = False
            item["retrieval_note"] = "Metadata discovery only; execution requires a separate authorized workflow."
            results.append(item)
            if len(results) >= payload.limit:
                break
        return results


def build_capability_router(service, owner_gate, pause_gate, actor_for_request):
    router = APIRouter(prefix="/api/v1/capabilities", tags=["Capability registry"],
                       dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    @router.post("", status_code=201)
    def create(payload: CapabilityInput, request: Request):
        pause_gate()
        try:
            return service.create(payload, actor_for_request(request))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get("")
    def listing(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                department: str | None = Query(None, max_length=64),
                domain: str | None = Query(None, max_length=64),
                status: str | None = Query(None, pattern="^(PROPOSED|DESIGNED|IMPLEMENTED|TESTED|DEPLOYED|LIVE|DEPRECATED|BLOCKED)$")):
        return {"items": service.list(limit, offset, department, domain, status), "limit": limit, "offset": offset}

    @router.get("/search")
    def search(q: str = Query(min_length=1, max_length=500),
               limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
               department: str | None = Query(None, max_length=64),
               domain: str | None = Query(None, max_length=64),
               status: str | None = Query(None, pattern="^(PROPOSED|DESIGNED|IMPLEMENTED|TESTED|DEPLOYED|LIVE|DEPRECATED|BLOCKED)$")):
        return {"items": service.search(q, limit, offset, department, domain, status),
                "limit": limit, "offset": offset, "query": q}

    @router.post("/retrieve")
    def retrieve(payload: CapabilityRetrieveInput):
        return {"items": service.retrieve(payload), "execution_enabled": False}

    @router.get("/{capability_id}")
    def get(capability_id: str):
        item = service.get(capability_id)
        if not item:
            raise HTTPException(404, "capability not found")
        return item

    @router.put("/{capability_id}")
    def update(capability_id: str, payload: CapabilityUpdate, request: Request):
        pause_gate()
        try:
            return service.update(capability_id, payload, actor_for_request(request))
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/{capability_id}/transition")
    def transition(capability_id: str, payload: CapabilityTransition, request: Request):
        pause_gate()
        try:
            return service.transition(capability_id, payload, actor_for_request(request))
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/{capability_id}/history")
    def history(capability_id: str, limit: int = Query(100, ge=1, le=200)):
        if not service.get(capability_id):
            raise HTTPException(404, "capability not found")
        return {"items": service.history(capability_id, limit)}

    return router
