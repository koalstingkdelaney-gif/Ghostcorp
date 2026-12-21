"""Least-privilege API surface for a private Muse custom connector.

The connector is opt-in: a dedicated server-side token is required, and task
creation is disabled unless MUSE_CONNECTOR_WRITE_ENABLED is explicitly true.
Muse can enqueue bounded internal research only; it cannot provision agents,
send messages, spend money, publish content, or invoke arbitrary tools.
"""
from __future__ import annotations

import os
import secrets
from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field


class MuseTaskIn(BaseModel):
    division_slug: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")
    role: Literal["researcher", "analyst"] = "researcher"
    prompt: str = Field(min_length=20, max_length=3000)


def create_muse_connector_router(agent_runtime, federation, guard_mutation, store):
    router = APIRouter(prefix="/api/muse", tags=["Muse Connector"])

    def authenticate(x_muse_connector_key: str = Header(default="", alias="X-Muse-Connector-Key")):
        expected = os.environ.get("MUSE_CONNECTOR_TOKEN", "")
        if len(expected) < 32:
            raise HTTPException(503, "Muse connector is not configured")
        if not x_muse_connector_key or not secrets.compare_digest(x_muse_connector_key, expected):
            raise HTTPException(401, "Muse connector key required")
        return True

    def write_enabled() -> bool:
        return os.environ.get("MUSE_CONNECTOR_WRITE_ENABLED", "0").strip().lower() in {
            "1", "true", "yes", "on"
        }

    @router.get("/openapi.json")
    def connector_openapi():
        return {
            "openapi": "3.1.0",
            "info": {
                "title": "GhostCorp Muse Bridge",
                "version": "1.0.0",
                "description": (
                    "Private, least-privilege connector for GhostCorp. "
                    "Task creation is bounded internal research only and is disabled by default."
                ),
            },
            "servers": [{"url": "/"}],
            "components": {
                "securitySchemes": {
                    "MuseConnectorKey": {
                        "type": "apiKey",
                        "in": "header",
                        "name": "X-Muse-Connector-Key",
                    }
                },
                "schemas": {
                    "ResearchTask": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["division_slug", "prompt"],
                        "properties": {
                            "division_slug": {"type": "string", "minLength": 3, "maxLength": 40},
                            "role": {"type": "string", "enum": ["researcher", "analyst"], "default": "researcher"},
                            "prompt": {"type": "string", "minLength": 20, "maxLength": 3000},
                        },
                    }
                },
            },
            "paths": {
                "/api/muse/v1/status": {
                    "get": {
                        "operationId": "getGhostCorpStatus",
                        "summary": "Read GhostCorp queue and connector status",
                        "security": [{"MuseConnectorKey": []}],
                        "responses": {"200": {"description": "Runtime and connector status"}},
                    }
                },
                "/api/muse/v1/divisions": {
                    "get": {
                        "operationId": "listGhostCorpDivisions",
                        "summary": "List provisioned GhostCorp divisions",
                        "security": [{"MuseConnectorKey": []}],
                        "responses": {"200": {"description": "Available divisions"}},
                    }
                },
                "/api/muse/v1/tasks": {
                    "post": {
                        "operationId": "queueGhostCorpResearch",
                        "summary": "Queue bounded internal research",
                        "description": "Disabled unless MUSE_CONNECTOR_WRITE_ENABLED is true. No external tools, messaging, publishing, or spending.",
                        "security": [{"MuseConnectorKey": []}],
                        "requestBody": {
                            "required": True,
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ResearchTask"}}},
                        },
                        "responses": {
                            "202": {"description": "Research task queued"},
                            "403": {"description": "Task creation disabled or agency paused"},
                            "503": {"description": "Connector not configured"},
                        },
                    }
                },
            },
        }

    @router.get("/v1/status", dependencies=[__import__("fastapi").Depends(authenticate)])
    def muse_status():
        return {
            "connector": "ghostcorp-muse-bridge",
            "status": "configured",
            "write_enabled": write_enabled(),
            "agency_paused": bool(getattr(__import__("app.main", fromlist=["settings"]), "settings").paused),
            "runtime": agent_runtime.status(),
            "capabilities": ["read_status", "list_divisions"] + (["queue_internal_research"] if write_enabled() else []),
        }

    @router.get("/v1/divisions", dependencies=[__import__("fastapi").Depends(authenticate)])
    def muse_divisions():
        rows = federation.conn.execute(
            "SELECT slug,display_name,purpose,status FROM divisions "
            "WHERE status='PROVISIONED' ORDER BY id"
        ).fetchall()
        return {"items": [dict(row) for row in rows]}

    @router.post("/v1/tasks", status_code=202, dependencies=[__import__("fastapi").Depends(authenticate)])
    def muse_queue_research(payload: MuseTaskIn):
        if not write_enabled():
            raise HTTPException(403, "Muse task creation is disabled by default")
        guard_mutation()
        if not federation.conn.execute(
            "SELECT 1 FROM divisions WHERE slug=? AND status='PROVISIONED'",
            (payload.division_slug,),
        ).fetchone():
            raise HTTPException(404, "provisioned division not found")
        task_key = "muse-connector:" + secrets.token_hex(12)
        safe_payload = {
            "privacy_class": "internal",
            "prompt": payload.prompt,
            "max_output_tokens": 900,
            "tools_enabled": False,
            "external_contact": False,
            "spend_allowed": False,
        }
        try:
            outcome = agent_runtime.enqueue(
                task_key, payload.division_slug, payload.role, "research_summary", safe_payload
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        store.log("muse_connector", "internal_research_queued", task_key)
        return {
            "outcome": outcome,
            "task_key": task_key,
            "division": payload.division_slug,
            "role": payload.role,
            "execution": "queued_for_existing_worker",
            "external_tools": False,
            "spend_allowed": False,
        }

    return router
