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
            with httpx.Client(timeout=self.timeout_seconds, follow_redirects=False, trust_env=False) as client:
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


class SupabaseAgencyStore(SupabaseCoreStore):
    """PostgREST-backed implementation of the agency CRM Store interface.

    Only the backend service-role credential may construct this adapter.
    Tables are private by RLS and have no anon/authenticated policies.
    """

    def health(self) -> dict:
        """Check the private agency CRM tables without returning row data."""
        self._request("GET", "gc_agency_leads?select=id&limit=1")
        return {"configured": True, "reachable": True, "schema": "ghostcorp_agency_v1"}

    @staticmethod
    def _rows(response):
        rows = response.json()
        if not isinstance(rows, list):
            raise RuntimeError("Supabase returned an unexpected table response")
        return rows

    @staticmethod
    def _lead(row):
        result = dict(row)
        result["score_reasons"] = __import__("json").dumps(result.get("score_reasons") or [])
        result["audit"] = __import__("json").dumps(result.get("audit") or {}) if result.get("audit") is not None else ""
        result["evidence_json"] = __import__("json").dumps(result.get("evidence_json") or [])
        return result

    def _count(self, table: str, filters: dict | None = None) -> int:
        params = {"select": "id", "limit": "0"}
        params.update(filters or {})
        response = self._request(
            "GET", table,
            params=params,
            headers={"Prefer": "count=exact", "Range": "0-0"},
        )
        content_range = response.headers.get("content-range", "")
        total = content_range.rsplit("/", 1)[-1] if "/" in content_range else ""
        return int(total) if total.isdigit() else 0

    def suppress(self, email: str, reason: str = "") -> None:
        normalized = (email or "").strip().lower()
        if not normalized:
            return
        self._request(
            "POST", "gc_agency_suppressions",
            params={"on_conflict": "email"},
            headers={"Content-Type": "application/json",
                     "Prefer": "resolution=merge-duplicates,return=minimal"},
            json={"email": normalized, "reason": reason},
        )

    def is_suppressed(self, email: str) -> bool:
        normalized = (email or "").strip().lower()
        if not normalized:
            return False
        rows = self._rows(self._request(
            "GET", "gc_agency_suppressions",
            params={"select": "email", "email": "eq." + normalized, "limit": "1"},
        ))
        return bool(rows)

    _IN_CHUNK = 80  # values per in.(...) filter; keeps request URLs short

    @staticmethod
    def _in_list(values) -> str:
        """A PostgREST ``in.(...)`` filter with every value double-quoted, so
        commas, parentheses and dots inside a value cannot break the list."""
        quoted = ('"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' for v in values)
        return "in.(" + ",".join(quoted) + ")"

    def _present(self, table: str, column: str, values) -> set[str]:
        wanted = sorted(set(values))
        found: set[str] = set()
        for i in range(0, len(wanted), self._IN_CHUNK):
            chunk = wanted[i:i + self._IN_CHUNK]
            rows = self._rows(self._request(
                "GET", table,
                params={"select": column, column: self._in_list(chunk), "limit": str(len(chunk))},
            ))
            found.update(str(r.get(column) or "") for r in rows)
        return found & set(wanted)

    def suppressed_emails(self, emails) -> set[str]:
        """Which of these addresses are suppressed, in one request per chunk."""
        normalized = {(e or "").strip().lower() for e in emails or ()} - {""}
        return self._present("gc_agency_suppressions", "email", normalized)

    def suppressed_prospect_keys(self, keys) -> set[str]:
        """Which of these prospect keys are suppressed, in one request per chunk."""
        cleaned = {(k or "").strip() for k in keys or ()} - {""}
        return self._present("gc_agency_prospect_suppressions", "prospect_key", cleaned)

    def suppress_prospect(self, prospect_key: str, reason: str = "") -> None:
        key = (prospect_key or "").strip()
        if not key:
            return
        self._request(
            "POST", "gc_agency_prospect_suppressions",
            params={"on_conflict": "prospect_key"},
            headers={"Content-Type": "application/json",
                     "Prefer": "resolution=merge-duplicates,return=minimal"},
            json={"prospect_key": key, "reason": reason},
        )

    def is_prospect_suppressed(self, prospect_key: str) -> bool:
        key = (prospect_key or "").strip()
        if not key:
            return False
        rows = self._rows(self._request(
            "GET", "gc_agency_prospect_suppressions",
            params={"select": "prospect_key", "prospect_key": "eq." + key, "limit": "1"},
        ))
        return bool(rows)

    def add_lead(self, lead: dict) -> str:
        import hashlib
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
        payload = {
            "name": name[:200], "email": email, "city": city[:120],
            "vertical": (lead.get("vertical") or "")[:120],
            "service": (lead.get("service") or "")[:120],
            "source_url": (lead.get("source_url") or "")[:2048],
            "source": (lead.get("source") or "")[:120],
            "score": int(lead.get("score", 0)),
            "score_reasons": lead.get("score_reasons", []),
            "status": lead.get("status", "ready"),
            "public_phone": (lead.get("public_phone") or "")[:60],
            "contact_url": (lead.get("contact_url") or "")[:2048],
            "contact_channel": lead.get("contact_channel") or (
                "email" if email else "phone" if lead.get("public_phone") else
                "web" if lead.get("contact_url") else "none"
            ),
            "contact_permission": permission,
            "prospect_key": prospect_key,
            "evidence_json": lead.get("evidence", []),
            "source_collected_at": (lead.get("source_collected_at") or "")[:40],
        }
        try:
            response = self._request(
                "POST", "gc_agency_leads",
                headers={"Content-Type": "application/json", "Prefer": "return=representation"},
                json=payload,
            )
            return "added" if self._rows(response) else "duplicate"
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 409:
                return "duplicate"
            raise

    def leads(self, limit: int = 5000):
        rows = self._rows(self._request(
            "GET", "gc_agency_leads",
            params={"select": "*", "order": "score.desc,id.asc",
                    "limit": str(max(1, min(int(limit), 5000)))},
        ))
        return [self._lead(row) for row in rows]

    def lead(self, lead_id: int):
        rows = self._rows(self._request(
            "GET", "gc_agency_leads",
            params={"select": "*", "id": "eq." + str(int(lead_id)), "limit": "1"},
        ))
        return self._lead(rows[0]) if rows else None

    def lead_by_email(self, email: str):
        normalized = (email or "").strip().lower()
        if not normalized:
            return None
        rows = self._rows(self._request(
            "GET", "gc_agency_leads",
            params={"select": "*", "email": "eq." + normalized, "limit": "1"},
        ))
        return self._lead(rows[0]) if rows else None

    def set_audit(self, lead_id: int, audit: dict) -> None:
        self._request(
            "PATCH", "gc_agency_leads",
            params={"id": "eq." + str(int(lead_id))},
            headers={"Content-Type": "application/json", "Prefer": "return=minimal"},
            json={"audit": audit},
        )

    def qualify_lead(self, lead_id: int, service: str, score: int, reasons: list[str]) -> bool:
        rows = self._rows(self._request(
            "PATCH", "gc_agency_leads",
            params={"id": "eq." + str(int(lead_id))},
            headers={"Content-Type": "application/json", "Prefer": "return=representation"},
            json={"service": service, "score": int(score),
                  "score_reasons": reasons, "status": "qualified"},
        ))
        return bool(rows)

    def update_lead_score(self, lead_id: int, score: int, reasons: list[str]) -> bool:
        rows = self._rows(self._request(
            "PATCH", "gc_agency_leads",
            params={"id": "eq." + str(int(lead_id))},
            headers={"Content-Type": "application/json", "Prefer": "return=representation"},
            json={"score": int(score), "score_reasons": reasons},
        ))
        return bool(rows)

    def add_proposal(self, lead_id: int, package: str, upfront: int, monthly: int, body: str) -> int:
        rows = self._rows(self._request(
            "POST", "gc_agency_proposals",
            headers={"Content-Type": "application/json", "Prefer": "return=representation"},
            json={"lead_id": int(lead_id), "package": package,
                  "total_upfront_usd": int(upfront), "monthly_usd": int(monthly),
                  "body": body, "status": "draft"},
        ))
        if len(rows) != 1:
            raise RuntimeError("Supabase did not return the created proposal")
        return int(rows[0]["id"])

    def proposals(self):
        return self._rows(self._request(
            "GET", "gc_agency_proposals",
            params={"select": "*", "order": "id.desc"},
        ))

    def enqueue(self, kind: str, key: str, payload: dict) -> str:
        import json
        if not key or len(key) > 120 or not isinstance(payload, dict) or len(json.dumps(payload).encode("utf-8")) > 65536:
            raise ValueError("invalid or oversized job")
        try:
            rows = self._rows(self._request(
                "POST", "gc_agency_jobs",
                params={"on_conflict": "idempotency_key"},
                headers={"Content-Type": "application/json",
                         "Prefer": "resolution=ignore-duplicates,return=representation"},
                json={"kind": kind, "idempotency_key": key, "payload": payload,
                      "status": "pending"},
            ))
            return "queued" if rows else "duplicate"
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 409:
                return "duplicate"
            raise

    def pending_jobs(self, limit: int = 50):
        rows = self._rows(self._request(
            "GET", "gc_agency_jobs",
            params={"select": "*", "status": "eq.pending",
                    "order": "id.asc", "limit": str(max(1, min(int(limit), 100)))},
        ))
        import json
        for row in rows:
            row["payload"] = json.dumps(row.get("payload") or {})
        return rows

    def finish_job(self, job_id: int, status: str, result: str = "") -> None:
        self._request(
            "PATCH", "gc_agency_jobs",
            params={"id": "eq." + str(int(job_id))},
            headers={"Content-Type": "application/json", "Prefer": "return=minimal"},
            json={"status": status, "result": result, "updated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()},
        )

    def log(self, actor: str, action: str, detail: str = "") -> None:
        self._request(
            "POST", "gc_agency_audit_log",
            headers={"Content-Type": "application/json", "Prefer": "return=minimal"},
            json={"actor": actor, "action": action, "detail": detail},
        )

    def summary(self) -> dict:
        return {
            "leads_total": self._count("gc_agency_leads"),
            "leads_ready": self._count("gc_agency_leads", {"status": "eq.ready"}),
            "leads_audited": self._count("gc_agency_leads", {"audit": "not.is.null"}),
            "proposals_drafted": self._count("gc_agency_proposals"),
            "suppressions": self._count("gc_agency_suppressions"),
            "jobs_pending": self._count("gc_agency_jobs", {"status": "eq.pending"}),
            "jobs_done": self._count("gc_agency_jobs", {"status": "eq.done"}),
        }
