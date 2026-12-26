"""Durable revenue-pipeline state in Supabase (PostgREST).

``SupabasePipelineState`` has the same interface as the local SQLite
``revenue_pipeline.PipelineState`` and keeps the same facts in Postgres, so a
diskless or redeployed host no longer forgets them:

- the queue-time snapshot and content hash of each touch, the approval hash
  pinned when the owner approved it, and the Gmail thread recorded when the
  owner marked it sent -> nullable columns on ``gc_agency_touches``;
- processed Gmail message ids -> ``gc_agency_processed_messages``;
- pause / resume events -> ``gc_agency_pipeline_events``.

Those objects come from
``supabase/migrations/20261226200000_revenue_pipeline_state.sql``. That
migration is IMPLEMENTED and TESTED on a throwaway local PostgreSQL 16 only,
NOT applied to any live database, so this backend is opt-in
(``GHOSTCORP_PIPELINE_STATE_BACKEND=supabase``) and the default stays SQLite.

Fail closed: the first call checks that the tables and columns exist. If they
do not (or Supabase cannot be reached), every call raises
``PipelineStateUnavailable``; nothing falls back to local SQLite, because a
silent fallback would forget processed message ids (double-processing replies)
and approval hashes.

Approval hashes and Gmail thread ids are write-once here and in the SQLite
store: the same value again is a no-op, a different value raises
``PipelineStateConflict``. The migration's trigger enforces the same rule in
the database once a touch has been approved.

This module never sends email, contacts anyone or moves money.
"""
from __future__ import annotations

import threading
from datetime import date
from typing import Any, Callable

import httpx

from .approval_queue import DraftConflict, content_hash
from .revenue_store import _refuse_browser_key
from .supabase_store import SupabaseCoreStore, SupabaseNotConfigured

__all__ = ["SupabasePipelineState", "PipelineStateUnavailable", "PipelineStateConflict",
           "PipelineStateScanCapped", "STATE_MIGRATION", "TOUCH_STATE_COLUMNS", "in_filter"]

STATE_MIGRATION = "supabase/migrations/20261226200000_revenue_pipeline_state.sql"
TOUCH_STATE_COLUMNS = ("queued_email", "queued_prospect_key", "planned_for", "quality_flags",
                       "content_hash", "approval_hash", "gmail_thread_id")
_PROBES = (
    ("gc_agency_touches", "id," + ",".join(TOUCH_STATE_COLUMNS)),
    ("gc_agency_processed_messages", "message_id,processed_at,lead_id,outcome,reply_id"),
    ("gc_agency_pipeline_events", "id,at,kind,actor,metrics_day,metrics_updated_at,detail"),
)
_CONTROL_ACTIONS = ("pause", "resume")
_JSON = {"Content-Type": "application/json"}
_REPR = {"Content-Type": "application/json", "Prefer": "return=representation"}
_PAGE = 1000
_MAX_ROWS = 50000
_IN_CHUNK = 100  # values per in.(...) lookup, keeps URLs short
_SEQ_EMBED = "gc_agency_sequences(lead_id)"


# PostgREST error codes (the JSON body's "code"). Integrity / trigger refusals:
# check_violation, unique_violation, not_null, foreign_key, exclusion,
# raise_exception (plpgsql RAISE without errcode), restrict_violation.
_CONFLICT_CODES = frozenset({"23514", "23505", "23502", "23503", "23P01", "P0001", "23001"})
# Schema gone: undefined_table, undefined_column, undefined_function.
_SCHEMA_CODES = frozenset({"42P01", "42703", "42883"})


def _error_code(response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    return str(body.get("code") or "") if isinstance(body, dict) else ""


class PipelineStateUnavailable(RuntimeError):
    """The durable pipeline-state store cannot be used; nothing was recorded."""


class PipelineStateScanCapped(PipelineStateUnavailable):
    """A full-table scan reached its row cap. Raised instead of returning a
    silently truncated result (which could re-process replies or miss sent
    threads)."""


def in_filter(values) -> str:
    """A PostgREST ``in.(...)`` filter with every value double-quoted, so ids
    containing commas, parentheses or quotes cannot break the list."""
    quoted = []
    for value in values:
        text = str(value).replace("\\", "\\\\").replace('"', '\\"')
        quoted.append('"' + text + '"')
    return "in.(" + ",".join(quoted) + ")"


def _chunks(values, size: int = _IN_CHUNK):
    unique = sorted({str(v) for v in values if str(v or "").strip()})
    for i in range(0, len(unique), size):
        yield unique[i:i + size]


class PipelineStateConflict(DraftConflict):
    """A write-once value (approval hash, Gmail thread id) is already recorded
    with a different value."""


def _planned_day(value: Any) -> str | None:
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError as exc:
        raise ValueError(f"planned_for is not an ISO date: {value!r}") from exc


def _lead_of(row: dict) -> int:
    seq = row.get("gc_agency_sequences") or {}
    if isinstance(seq, list):  # defensive: an embed returned as a list
        seq = seq[0] if seq else {}
    try:
        return int(seq.get("lead_id") or 0)
    except (TypeError, ValueError):
        return 0


class SupabasePipelineState(SupabaseCoreStore):
    """PostgREST implementation of the pipeline side-store; see module docstring."""

    def __init__(self, url: str | None = None, service_role_key: str | None = None,
                 client: Any | None = None, timeout_seconds: float = 5.0,
                 clock: Callable[[], str] | None = None):
        super().__init__(url=url, service_role_key=service_role_key,
                         timeout_seconds=timeout_seconds, client=client)
        _refuse_browser_key(self.key)
        if not self.configured:
            raise SupabaseNotConfigured(
                "the Supabase pipeline-state store needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        # None: the database's now() stamps rows (one clock for every host).
        self._clock = clock
        self._verified = False
        self._verify_lock = threading.Lock()

    # -- plumbing ---------------------------------------------------------

    def verify_schema(self) -> dict:
        """Check that the migration's tables and columns are reachable.
        Raises ``PipelineStateUnavailable``; never returns row data."""
        with self._verify_lock:
            for table, columns in _PROBES:
                try:
                    self._request("GET", table, params={"select": columns, "limit": "1"})
                except httpx.HTTPStatusError as exc:
                    code = exc.response.status_code
                    if code in (400, 404):
                        raise PipelineStateUnavailable(
                            f"Supabase pipeline-state schema is missing ({table}: HTTP {code}). "
                            f"Apply {STATE_MIGRATION} (owner approval needed), or unset "
                            "GHOSTCORP_PIPELINE_STATE_BACKEND to keep local SQLite state."
                        ) from exc
                    raise PipelineStateUnavailable(
                        f"Supabase refused the pipeline-state check ({table}: HTTP {code})") from exc
                except httpx.HTTPError as exc:
                    raise PipelineStateUnavailable(
                        f"Supabase pipeline-state store is unreachable ({type(exc).__name__})") from exc
            self._verified = True
        return {"configured": True, "reachable": True, "schema": "ghostcorp_pipeline_state_v1"}

    def health(self) -> dict:
        return self.verify_schema()

    def _ready(self) -> None:
        if not self._verified:
            self.verify_schema()

    @staticmethod
    def _rows(response) -> list[dict]:
        rows = response.json()
        if not isinstance(rows, list):
            raise RuntimeError("Supabase returned an unexpected pipeline-state response")
        return rows

    def _call(self, method: str, table: str, **kwargs):
        """``_request`` with HTTP failures translated, so routes never see a
        raw ``httpx`` error (a 500):

        - a database trigger or CHECK/unique rule refusing the write
          (SQLSTATE 23514, 23505, P0001, ...) -> ``PipelineStateConflict`` (409);
        - the schema gone after it was verified (42P01, 42703, PGRST20x, 404)
          -> ``PipelineStateUnavailable`` (503) and the next call re-verifies;
        - any other HTTP or network error -> ``PipelineStateUnavailable`` (503).
        """
        try:
            return self._request(method, table, **kwargs)
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            code = _error_code(exc.response)
            if code in _CONFLICT_CODES or (status == 409 and not code.startswith("PGRST")):
                raise PipelineStateConflict(
                    f"the database refused this pipeline-state change on {table} "
                    f"(SQLSTATE {code or status}); nothing was changed") from exc
            if code in _SCHEMA_CODES or code.startswith("PGRST20") or status == 404:
                self._verified = False
                raise PipelineStateUnavailable(
                    f"Supabase pipeline-state schema is missing ({table}: HTTP {status}"
                    f"{', ' + code if code else ''}). Apply {STATE_MIGRATION} (owner approval "
                    "needed), or unset GHOSTCORP_PIPELINE_STATE_BACKEND.") from exc
            raise PipelineStateUnavailable(
                f"Supabase refused the pipeline-state request ({table}: HTTP {status}"
                f"{', ' + code if code else ''})") from exc
        except httpx.HTTPError as exc:
            raise PipelineStateUnavailable(
                f"Supabase pipeline-state store is unreachable ({type(exc).__name__})") from exc

    def _get(self, table: str, params: dict) -> list[dict]:
        return self._rows(self._call("GET", table, params=params))

    def _patch(self, table: str, filters: dict, payload: dict) -> list[dict]:
        return self._rows(self._call("PATCH", table, params={**filters, "select": "id"},
                                     headers=dict(_REPR), json=payload))

    def _select_all(self, table: str, params: dict, key: str = "id") -> list[dict]:
        """Every matching row, read by keyset paging on ``key`` (ascending),
        so rows inserted or removed meanwhile cannot shift a page and skip
        rows. Raises ``PipelineStateScanCapped`` past ``_MAX_ROWS`` instead of
        returning a truncated list. ``key`` must be in ``params['select']``."""
        out: list[dict] = []
        last = None
        while True:
            query = {**params, "order": f"{key}.asc", "limit": str(_PAGE)}
            if last is not None:
                query[key] = "gt." + str(last)
            page = self._get(table, query)
            out.extend(page)
            if len(out) > _MAX_ROWS:
                raise PipelineStateScanCapped(
                    f"{table}: more than {_MAX_ROWS} rows match a full scan; refusing to "
                    "work from a truncated list")
            if len(page) < _PAGE:
                return out
            last = page[-1][key]

    def _stamp(self, payload: dict, column: str) -> dict:
        if self._clock is not None:
            payload[column] = self._clock()
        return payload

    def _touch_row(self, touch_id: int, columns: str) -> dict | None:
        rows = self._get("gc_agency_touches", {"select": columns, "id": "eq." + str(int(touch_id)),
                                               "limit": "1"})
        return rows[0] if rows else None

    def _write_once(self, touch_id: int, column: str, value: str, what: str) -> None:
        tid = int(touch_id)
        if not value:
            raise ValueError(f"{what} is required")
        if self._patch("gc_agency_touches", {"id": "eq." + str(tid), column: "is.null"},
                       {column: value}):
            return
        row = self._touch_row(tid, "id," + column)
        if row is None:
            raise RuntimeError(f"touch #{tid} not found; {what} not recorded")
        if row.get(column) != value:
            raise PipelineStateConflict(f"touch #{tid} already has a different {what} recorded")

    # -- touch metadata ---------------------------------------------------

    def save_touch_meta(self, touch_id: int, draft: dict) -> None:
        self._ready()
        tid = int(touch_id)
        payload = {
            "queued_email": str(draft.get("email") or "") or None,
            "queued_prospect_key": str(draft.get("prospect_key") or "") or None,
            "planned_for": _planned_day(draft.get("planned_for")),
            "quality_flags": [str(f) for f in (draft.get("quality_flags") or [])],
            "content_hash": content_hash(draft),
        }
        if not self._patch("gc_agency_touches", {"id": "eq." + str(tid)}, payload):
            raise RuntimeError(f"touch #{tid} not found; pipeline state not recorded")

    def touch_meta(self, touch_id: int) -> dict | None:
        self._ready()
        row = self._touch_row(int(touch_id), "id,created_at," + ",".join(TOUCH_STATE_COLUMNS)
                              + "," + _SEQ_EMBED)
        # A touch whose queue-time hash was never recorded has no metadata,
        # exactly like a touch missing from the SQLite side-store.
        if row is None or not row.get("content_hash"):
            return None
        return {
            "touch_id": int(row["id"]),
            "lead_id": _lead_of(row),
            "email": row.get("queued_email") or "",
            "prospect_key": row.get("queued_prospect_key") or "",
            "planned_for": row.get("planned_for") or "",
            "quality_flags": list(row.get("quality_flags") or []),
            "content_hash": row.get("content_hash") or "",
            "approval_hash": row.get("approval_hash") or "",
            "thread_id": row.get("gmail_thread_id") or "",
            "created_at": row.get("created_at") or "",
        }

    def pin_approval(self, touch_id: int, approval_hash: str) -> None:
        self._ready()
        self._write_once(touch_id, "approval_hash", approval_hash, "approval hash")

    def record_thread(self, touch_id: int, thread_id: str) -> None:
        self._ready()
        self._write_once(touch_id, "gmail_thread_id", thread_id, "Gmail thread id")

    def sent_threads(self, thread_ids=None) -> list[dict]:
        """Threads recorded on touches marked sent. With ``thread_ids`` only
        those threads are looked up (in chunks); without, a capped full scan."""
        self._ready()
        select = "id,gmail_thread_id," + _SEQ_EMBED
        if thread_ids is None:
            rows = self._select_all("gc_agency_touches", {
                "select": select, "gmail_thread_id": "not.is.null"})
        else:
            rows = []
            for chunk in _chunks(thread_ids):
                rows.extend(self._get("gc_agency_touches", {
                    "select": select, "gmail_thread_id": in_filter(chunk),
                    "order": "id.asc", "limit": str(_MAX_ROWS)}))
        return [{"lead_id": _lead_of(r), "thread_id": r["gmail_thread_id"]}
                for r in rows if r.get("gmail_thread_id")]

    def queued_on(self, day: str) -> int:
        self._ready()
        planned = _planned_day(day)
        if planned is None:
            return 0
        return len(self._select_all("gc_agency_touches", {
            "select": "id", "planned_for": "eq." + planned}))

    # -- processed Gmail messages ------------------------------------------

    def processed_ids(self) -> set[str]:
        """Every processed message id (capped full scan; raises past the cap).
        Ingestion uses ``processed_among`` instead."""
        self._ready()
        rows = self._select_all("gc_agency_processed_messages", {"select": "message_id"},
                                key="message_id")
        return {r["message_id"] for r in rows}

    def processed_among(self, message_ids) -> set[str]:
        """Which of these message ids were already processed (chunked lookups,
        no full scan, no cap)."""
        self._ready()
        found: set[str] = set()
        for chunk in _chunks(message_ids):
            rows = self._get("gc_agency_processed_messages", {
                "select": "message_id", "message_id": in_filter(chunk),
                "limit": str(len(chunk))})
            found |= {r["message_id"] for r in rows}
        return found

    def mark_processed(self, message_id: str, lead_id, label: str, reply_id) -> None:
        self._ready()
        mid = str(message_id or "").strip()
        if not mid:
            raise ValueError("message_id is required")
        payload = self._stamp({
            "message_id": mid,
            "lead_id": None if lead_id is None else int(lead_id),
            "outcome": str(label or "")[:80],
            "reply_id": None if reply_id is None else int(reply_id),
        }, "processed_at")
        # INSERT ... ON CONFLICT DO NOTHING: the first record of a message wins.
        self._call("POST", "gc_agency_processed_messages", params={"on_conflict": "message_id"},
                      headers={**_JSON, "Prefer": "resolution=ignore-duplicates,return=minimal"},
                      json=payload)

    # -- pause / resume ------------------------------------------------------

    def record_control(self, action: str, actor: str, metrics: dict | None,
                       detail: str = "") -> None:
        self._ready()
        if action not in _CONTROL_ACTIONS:
            raise ValueError("action must be pause or resume")
        metrics = metrics or {}
        payload = self._stamp({
            "kind": action,
            "actor": str(actor or "")[:200],
            "metrics_day": _planned_day(metrics.get("day")),
            "metrics_updated_at": str(metrics.get("updated_at") or "") or None,
            "detail": {"note": str(detail or "")[:2000]},
        }, "at")
        rows = self._rows(self._call("POST", "gc_agency_pipeline_events",
                                        params={"select": "id"}, headers=dict(_REPR),
                                        json=payload))
        if len(rows) != 1:
            raise RuntimeError("Supabase did not return the recorded pipeline event")

    def last_control(self) -> dict | None:
        self._ready()
        return self._last_event("in.(pause,resume)")

    def last_resume(self) -> dict | None:
        self._ready()
        return self._last_event("eq.resume")

    def _last_event(self, kind_filter: str) -> dict | None:
        rows = self._get("gc_agency_pipeline_events", {
            "select": "*", "kind": kind_filter, "order": "id.desc", "limit": "1"})
        if not rows:
            return None
        row = rows[0]
        detail = row.get("detail") if isinstance(row.get("detail"), dict) else {}
        return {
            "id": int(row["id"]),
            "action": row["kind"],
            "actor": row.get("actor") or "",
            "metrics_day": row.get("metrics_day") or "",
            "metrics_updated_at": row.get("metrics_updated_at") or "",
            "detail": str(detail.get("note") or ""),
            "created_at": row.get("at") or "",
        }

    def resume_acknowledges(self, metrics: dict) -> bool:
        self._ready()
        day = _planned_day((metrics or {}).get("day"))
        updated = str((metrics or {}).get("updated_at") or "")
        rows = self._get("gc_agency_pipeline_events", {
            "select": "id", "kind": "eq.resume",
            "metrics_day": ("eq." + day) if day else "is.null",
            "metrics_updated_at": ("eq." + updated) if updated else "is.null",
            "limit": "1"})
        return bool(rows)
