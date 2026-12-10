"""Owner-only AI catalog. Catalog entries never grant inference access.

SQLite is the existing authority; each operation uses its own connection and
commits its audit event in the same transaction as the mutation.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Text = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]
Tag = Annotated[str, Field(min_length=1, max_length=64, pattern=r'^[a-z0-9][a-z0-9_-]*$')]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClassificationExample(StrictInput):
    text: Annotated[str, StringConstraints(min_length=1, max_length=2000, strip_whitespace=True)]
    label: Annotated[str, Field(min_length=1, max_length=40, pattern=r'^[a-z0-9][a-z0-9_-]*$')]


class ClassificationPreview(StrictInput):
    # This attests that the owner has rights to use the supplied examples.
    data_use_authorized: Literal[True]
    examples: list[ClassificationExample] = Field(min_length=4, max_length=100)
    queries: list[Annotated[str, StringConstraints(min_length=1, max_length=2000, strip_whitespace=True)]] = Field(min_length=1, max_length=20)


class ProviderInput(StrictInput):
    name: Text
    provider_type: Annotated[str, Field(pattern=r'^(local|self_hosted|hosted|commercial|other)$')]
    official_url: str | None = Field(default=None, max_length=2048)

    @field_validator("official_url")
    @classmethod
    def safe_url(cls, value):
        return validate_url(value)


class ModelInput(StrictInput):
    canonical_name: Text
    display_name: Text
    provider_id: str | None = Field(default=None, min_length=1, max_length=36)
    model_family: str | None = Field(default=None, max_length=200)
    model_version: str | None = Field(default=None, max_length=200)
    capabilities: list[Tag] = Field(default_factory=list, max_length=30)
    input_modalities: list[Tag] = Field(default_factory=list, max_length=20)
    output_modalities: list[Tag] = Field(default_factory=list, max_length=20)
    license_id: str | None = Field(default=None, max_length=200)
    source_name: Text | None = None
    source_url: str | None = Field(default=None, max_length=2048)

    @field_validator("source_url")
    @classmethod
    def safe_url(cls, value):
        return validate_url(value)


def validate_url(value):
    if value is None:
        return value
    try:
        parsed = urlsplit(value)
        # Accessing port validates malformed and out-of-range ports.
        _ = parsed.port
        valid = (value.startswith("https://") and parsed.hostname and not parsed.username
                 and not parsed.password and not parsed.query and not parsed.fragment
                 and not any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("URL must be HTTPS without credentials, query, fragment, or control characters")
    return value


SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_registry_schema (version INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS ai_providers (
 id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
 provider_type TEXT NOT NULL, official_url TEXT,
 status TEXT NOT NULL DEFAULT 'unapproved',
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS ai_models (
 id TEXT PRIMARY KEY, provider_id TEXT REFERENCES ai_providers(id),
 canonical_name TEXT NOT NULL COLLATE NOCASE UNIQUE, display_name TEXT NOT NULL,
 model_family TEXT, model_version TEXT, capabilities TEXT NOT NULL,
 input_modalities TEXT NOT NULL, output_modalities TEXT NOT NULL, license_id TEXT,
 weights_available INTEGER, inference_available INTEGER,
 approval_status TEXT NOT NULL DEFAULT 'pending',
 deployment_status TEXT NOT NULL DEFAULT 'discovered',
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS ai_models_provider_idx ON ai_models(provider_id);
CREATE TABLE IF NOT EXISTS ai_model_sources (
 id TEXT PRIMARY KEY, model_id TEXT NOT NULL REFERENCES ai_models(id),
 source_name TEXT NOT NULL, source_url TEXT NOT NULL,
 verification_status TEXT NOT NULL DEFAULT 'unverified',
 recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 UNIQUE(model_id, source_url)
);
CREATE TABLE IF NOT EXISTS ai_registry_audit (
 id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
 resource_id TEXT NOT NULL, correlation_id TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
INSERT OR IGNORE INTO ai_registry_schema(version) VALUES (1);
"""


class DuplicateCatalogEntry(Exception):
    """A provider name or canonical model name already exists."""


class PrivateValidationRoute(APIRoute):
    """Avoid echoing submitted secrets or other private input in 422 responses."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def private_handler(request):
            try:
                response = await handler(request)
            except RequestValidationError:
                response = JSONResponse(status_code=422, content={"detail": "Invalid request"})
            except HTTPException as exc:
                exc.headers = {**(exc.headers or {}), "Cache-Control": "no-store"}
                raise
            response.headers["Cache-Control"] = "no-store"
            return response

        return private_handler


class AIRegistry:
    def __init__(self, path: str):
        # Shared in-memory database is useful for tests; production needs a
        # persistent volume. Keep an anchor open for the registry lifetime.
        self.uri = path == ":memory:"
        self.path = f"file:ai-registry-{uuid.uuid4()}?mode=memory&cache=shared" if self.uri else path
        if not self.uri:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._anchor = sqlite3.connect(self.path, uri=True, check_same_thread=False) if self.uri else None
        with self.connection() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=30, uri=self.uri)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def create_provider(self, data: ProviderInput, actor: str):
        ident, correlation = str(uuid.uuid4()), str(uuid.uuid4())
        with self.connection() as conn:
            try:
                conn.execute("INSERT INTO ai_providers(id,name,provider_type,official_url) VALUES (?,?,?,?)",
                             (ident, data.name, data.provider_type, data.official_url))
            except sqlite3.IntegrityError as exc:
                if (exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE
                        and "ai_providers.name" in str(exc)):
                    raise DuplicateCatalogEntry from exc
                raise
            self._audit(conn, actor, "provider.created", ident, correlation)
            return dict(conn.execute("SELECT * FROM ai_providers WHERE id=?", (ident,)).fetchone())

    def create_model(self, data: ModelInput, actor: str):
        if bool(data.source_name) != bool(data.source_url):
            raise ValueError("source_name and source_url must be supplied together")
        ident, correlation = str(uuid.uuid4()), str(uuid.uuid4())
        with self.connection() as conn:
            if data.provider_id and not conn.execute("SELECT 1 FROM ai_providers WHERE id=?", (data.provider_id,)).fetchone():
                raise LookupError("provider not found")
            try:
                conn.execute("""INSERT INTO ai_models(id,provider_id,canonical_name,display_name,model_family,
                             model_version,capabilities,input_modalities,output_modalities,license_id)
                             VALUES (?,?,?,?,?,?,?,?,?,?)""",
                             (ident, data.provider_id, data.canonical_name, data.display_name, data.model_family,
                              data.model_version, json.dumps(data.capabilities), json.dumps(data.input_modalities),
                              json.dumps(data.output_modalities), data.license_id))
            except sqlite3.IntegrityError as exc:
                if (exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE
                        and "ai_models.canonical_name" in str(exc)):
                    raise DuplicateCatalogEntry from exc
                raise
            if data.source_url:
                conn.execute("INSERT INTO ai_model_sources(id,model_id,source_name,source_url) VALUES (?,?,?,?)",
                             (str(uuid.uuid4()), ident, data.source_name, data.source_url))
            self._audit(conn, actor, "model.created", ident, correlation)
            return self._get_model(conn, ident)

    @staticmethod
    def _audit(conn, actor, action, resource_id, correlation):
        conn.execute("INSERT INTO ai_registry_audit(id,actor,action,resource_id,correlation_id) VALUES (?,?,?,?,?)",
                     (str(uuid.uuid4()), actor, action, resource_id, correlation))

    @staticmethod
    def _model(row):
        item = dict(row)
        for key in ("capabilities", "input_modalities", "output_modalities"):
            item[key] = json.loads(item[key])
        for key in ("weights_available", "inference_available"):
            if item[key] is not None:
                item[key] = bool(item[key])
        return item

    def _get_model(self, conn, ident):
        row = conn.execute("SELECT * FROM ai_models WHERE id=?", (ident,)).fetchone()
        if not row:
            return None
        item = self._model(row)
        item["sources"] = [dict(r) for r in conn.execute(
            "SELECT * FROM ai_model_sources WHERE model_id=? ORDER BY recorded_at,id", (ident,))]
        return item

    def get_model(self, ident):
        with self.connection() as conn:
            return self._get_model(conn, ident)

    def get_provider(self, ident):
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM ai_providers WHERE id=?", (ident,)).fetchone()
            return dict(row) if row else None

    def list_providers(self, limit, offset):
        with self.connection() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM ai_providers ORDER BY name,id LIMIT ? OFFSET ?", (limit, offset))]

    def list_models(self, limit, offset, search, provider_id):
        # Escape wildcard characters so search means a literal substring.
        terms, params = [], []
        if search:
            terms.append("(canonical_name LIKE ? ESCAPE '\\' OR display_name LIKE ? ESCAPE '\\')")
            escaped = search.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            params.extend([f"%{escaped}%", f"%{escaped}%"])
        if provider_id:
            terms.append("provider_id=?")
            params.append(provider_id)
        sql = "SELECT * FROM ai_models" + (" WHERE " + " AND ".join(terms) if terms else "")
        with self.connection() as conn:
            return [self._model(r) for r in conn.execute(sql + " ORDER BY canonical_name,id LIMIT ? OFFSET ?", (*params, limit, offset))]


def build_router(registry, owner_gate, pause_gate, actor_for_request):
    router = APIRouter(prefix="/api/v1/ai", tags=["AI intelligence"],
                       dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    @router.post("/classifier/preview")
    def preview_classifier(payload: ClassificationPreview):
        # A request-scoped model: no examples or predictions are added to the
        # registry or audit log, and no external provider is contacted.
        from .text_classifier import classify
        pause_gate()
        try:
            return classify([item.model_dump() for item in payload.examples], payload.queries)
        except ValueError as exc:
            return JSONResponse(status_code=422, content={"detail": str(exc)})

    @router.post("/providers", status_code=201)
    def create_provider(payload: ProviderInput, request: Request):
        pause_gate()
        try:
            return registry.create_provider(payload, actor_for_request(request))
        except DuplicateCatalogEntry:
            raise HTTPException(409, "provider already exists")

    @router.get("/providers")
    def providers(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return {"items": registry.list_providers(limit, offset), "limit": limit, "offset": offset}

    @router.get("/providers/{provider_id}")
    def provider(provider_id: str):
        item = registry.get_provider(provider_id)
        if item is None:
            raise HTTPException(404, "provider not found")
        return item

    @router.post("/models", status_code=201)
    def create_model(payload: ModelInput, request: Request):
        pause_gate()
        try:
            return registry.create_model(payload, actor_for_request(request))
        except LookupError as exc:
            raise HTTPException(404, str(exc))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except DuplicateCatalogEntry:
            raise HTTPException(409, "model already exists")

    @router.get("/models")
    def models(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
               search: str = Query("", max_length=200), provider_id: str | None = Query(None, max_length=36)):
        return {"items": registry.list_models(limit, offset, search, provider_id), "limit": limit, "offset": offset}

    @router.get("/models/{model_id}")
    def model(model_id: str):
        item = registry.get_model(model_id)
        if item is None:
            raise HTTPException(404, "model not found")
        return item

    return router
