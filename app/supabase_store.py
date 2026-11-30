"""Private, opt-in Supabase adapter for GhostCorp's core schema.

This adapter is deliberately separate from the existing SQLite stores. It
never exposes the service-role key, never falls back to browser credentials,
and performs no network calls until an explicit server-side method is called.
"""
from __future__ import annotations

import os
from typing import Any

import httpx


class SupabaseNotConfigured(RuntimeError):
    pass


class SupabaseCoreStore:
    def __init__(
        self,
        url: str | None = None,
        service_role_key: str | None = None,
        timeout_seconds: float = 5.0,
        client: Any | None = None,
    ):
        self.url = (url if url is not None else os.getenv("SUPABASE_URL", "")).rstrip("/")
        self.key = service_role_key if service_role_key is not None else os.getenv(
            "SUPABASE_SERVICE_ROLE_KEY", ""
        )
        self.timeout_seconds = max(1.0, min(float(timeout_seconds), 15.0))
        self._client = client
        if bool(self.url) != bool(self.key):
            raise SupabaseNotConfigured(
                "both SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be configured"
            )
        if self.url and not self.url.startswith("https://"):
            raise SupabaseNotConfigured("Supabase URL must use HTTPS")

    @property
    def configured(self) -> bool:
        return bool(self.url and self.key)

    def _request(self, method: str, path: str, **kwargs):
        if not self.configured:
            raise SupabaseNotConfigured("Supabase server credentials are not configured")
        headers = {
            "apikey": self.key,
            "Authorization": "Bearer " + self.key,
            "Accept": "application/json",
        }
        headers.update(kwargs.pop("headers", {}))
        if self._client is not None:
            response = self._client.request(
                method, self.url + "/rest/v1/" + path,
                headers=headers, timeout=self.timeout_seconds, **kwargs
            )
        else:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.request(
                    method, self.url + "/rest/v1/" + path,
                    headers=headers, **kwargs
                )
        response.raise_for_status()
        return response

    def health(self) -> dict:
        """Check access to the private core schema without returning row data."""
        self._request("GET", "gc_divisions?select=id&limit=1")
        return {"configured": True, "reachable": True, "schema": "ghostcorp_core_v1"}

    def create_division(self, slug: str, display_name: str) -> dict:
        if not slug or len(slug) > 40 or not display_name or len(display_name) > 100:
            raise ValueError("invalid division fields")
        response = self._request(
            "POST", "gc_divisions",
            headers={"Content-Type": "application/json", "Prefer": "return=representation"},
            json={"slug": slug, "display_name": display_name, "status": "active"},
        )
        rows = response.json()
        if not isinstance(rows, list) or len(rows) != 1:
            raise RuntimeError("Supabase returned an unexpected division response")
        return {"id": rows[0]["id"], "slug": rows[0]["slug"]}

    def enqueue_task(
        self, division_id: str, task_key: str, kind: str, payload: dict,
        priority: int = 0, max_attempts: int = 3,
    ) -> dict:
        if not task_key or len(task_key) > 120 or not kind or len(kind) > 80:
            raise ValueError("invalid task fields")
        if not isinstance(payload, dict) or len(str(payload).encode("utf-8")) > 65536:
            raise ValueError("task payload must be an object no larger than 64 KiB")
        if not -1000 <= int(priority) <= 1000:
            raise ValueError("priority out of range")
        if not 1 <= int(max_attempts) <= 10:
            raise ValueError("max_attempts out of range")
        response = self._request(
            "POST", "gc_tasks",
            headers={"Content-Type": "application/json", "Prefer": "return=representation"},
            json={
                "division_id": division_id, "task_key": task_key, "kind": kind,
                "payload": payload, "priority": int(priority),
                "max_attempts": int(max_attempts), "status": "pending",
            },
        )
        rows = response.json()
        if not isinstance(rows, list) or len(rows) != 1:
            raise RuntimeError("Supabase returned an unexpected task response")
        return {"id": rows[0]["id"], "task_key": rows[0]["task_key"], "status": rows[0]["status"]}
 
    def migration_preflight(self) -> dict:
        """Read exact row counts only; never exports data or writes to Postgres."""
        tables = ("gc_divisions", "gc_agents", "gc_tasks", "gc_audit_events")
        counts = {}
        for table in tables:
            response = self._request(
                "GET", table + "?select=id&limit=0",
                headers={"Prefer": "count=exact", "Range": "0-0"},
            )
            content_range = response.headers.get("content-range", "")
            total = content_range.rsplit("/", 1)[-1] if "/" in content_range else ""
            counts[table] = int(total) if total.isdigit() else None
        return {
            "read_only": True,
            "writes_performed": False,
            "destination_counts": counts,
            "all_counts_available": all(value is not None for value in counts.values()),
        }
