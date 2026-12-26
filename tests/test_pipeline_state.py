"""Durable pipeline state: SupabasePipelineState over a fake PostgREST, parity
with the local SQLite PipelineState, fail-closed behaviour, backend selection
and the 20261226200000 migration text.

No real network, database, mail or payment provider is touched: every
Supabase call goes to an in-memory fake, and a real httpx.Client is refused.
Nothing here sends anything.
"""
import itertools
import json as jsonlib
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, main
from app.approval_queue import DraftConflict, content_hash
from app.pipeline_state import (PipelineStateConflict, PipelineStateUnavailable,
                                SupabasePipelineState, TOUCH_STATE_COLUMNS)
from app.revenue_pipeline import (PipelineState, StoreApprovalQueue, build_pipeline_state,
                                  pause_state)
from app.revenue_store import SqliteRevenueStore, SupabaseNotConfigured, SupabaseRevenueStore
from app.store import Store

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "supabase/migrations/20261226200000_revenue_pipeline_state.sql"
ROLLBACK = ROOT / "supabase/rollback/20261226200000_revenue_pipeline_state_down.sql"
URL = "https://project.supabase.co"
KEY = "service-role-test-key"
H1 = "a" * 64
H2 = "b" * 64
UPDATED = "2026-12-27T12:00:00.123456+00:00"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a real httpx.Client must never be created in these tests")
    monkeypatch.setattr(httpx, "Client", refuse)


# --------------------------------------------------------------------------
# A small in-memory PostgREST with the migration's semantics
# --------------------------------------------------------------------------

def _in_values(arg):
    """Parse a PostgREST in.(...) list: bare values, or double-quoted values
    with backslash escapes."""
    inner = arg[1:-1] if arg.startswith("(") and arg.endswith(")") else arg
    out, i = [], 0
    while i < len(inner):
        if inner[i] == '"':
            i += 1
            buf = []
            while inner[i] != '"':
                if inner[i] == "\\":
                    i += 1
                buf.append(inner[i])
                i += 1
            out.append("".join(buf))
            i += 2  # closing quote and comma
        else:
            j = inner.find(",", i)
            j = len(inner) if j < 0 else j
            out.append(inner[i:j])
            i = j + 1
    return out


class FakePostgrest:
    """eq./in./gt./is./not. filters, order, limit/offset, column embedding of
    gc_agency_sequences(lead_id), on_conflict upserts (ignore/merge), unique
    checks (409), the write-once trigger (400) and missing tables (404) or
    columns (400)."""

    PK = {"gc_agency_processed_messages": "message_id", "gc_agency_metrics_daily": "day"}
    STATE_COLS = set(TOUCH_STATE_COLUMNS)

    def __init__(self, missing_tables=(), missing_columns=()):
        self.tables = {}
        self.ids = itertools.count(1)
        self.calls = []
        self.missing_tables = set(missing_tables)
        self.missing_columns = set(missing_columns)

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _resp(status, payload, method, url):
        return httpx.Response(status, json=payload, request=httpx.Request(method, url))

    def _match(self, row, col, cond):
        value = row.get(col)
        negate = cond.startswith("not.")
        if negate:
            cond = cond[4:]
        op, _, arg = cond.partition(".")
        if op == "eq":
            ok = str(value).lower() == arg.lower() if isinstance(value, bool) else str(value) == arg
        elif op == "in":
            ok = str(value) in _in_values(arg)
        elif op in ("gt", "gte", "lte"):
            cmp = {"gt": lambda a, b: a > b, "gte": lambda a, b: a >= b,
                   "lte": lambda a, b: a <= b}[op]
            if isinstance(value, int):
                ok = cmp(value, int(arg))
            else:
                ok = value is not None and cmp(str(value), arg)
        elif op == "is":
            ok = {"true": value is True, "false": value is False, "null": value is None}[arg]
        else:
            raise AssertionError(f"unsupported filter {cond}")
        return ok != negate

    def _embed(self, row, select):
        out = dict(row)
        if "gc_agency_sequences(lead_id)" in (select or ""):
            seq = next((s for s in self.tables.get("gc_agency_sequences", [])
                        if s["id"] == row.get("sequence_id")), None)
            out["gc_agency_sequences"] = {"lead_id": seq["lead_id"]} if seq else None
        return out

    def _locked_violation(self, old, new):
        if old.get("status") not in ("approved", "sent") and old.get("approved_at") is None:
            return False
        return any(old.get(c) is not None and new.get(c, old.get(c)) != old.get(c)
                   for c in self.STATE_COLS)

    def request(self, method, url, params=None, headers=None, json=None, timeout=None):
        full = httpx.URL(url, params=params) if params is not None else httpx.URL(url)
        table = full.path.rsplit("/", 1)[-1]
        query = dict(full.params)
        headers = headers or {}
        self.calls.append((method, table, query, json))
        if table in self.missing_tables:
            return self._resp(404, {"code": "PGRST205", "message": "table not found"}, method, url)
        select = query.get("select", "")
        if any(c in self.missing_columns for c in re.split(r"[,()]", select)):
            return self._resp(400, {"code": "42703", "message": "column does not exist"}, method, url)
        rows = self.tables.setdefault(table, [])
        special = {"select", "order", "limit", "offset", "on_conflict"}
        filters = {k: v for k, v in query.items() if k not in special}
        if method == "POST":
            now = self._now()
            row = dict(json)
            if table == "gc_agency_processed_messages":
                row.setdefault("processed_at", now)
            elif table == "gc_agency_pipeline_events":
                row = {"id": next(self.ids), "at": now, "detail": {}, **row}
            elif table == "gc_agency_metrics_daily":
                pass
            else:
                row = {"id": next(self.ids), "created_at": now, "updated_at": now, **row}
                if table == "gc_agency_sequences":
                    row.setdefault("stop_reason", "")
                    row.setdefault("started_at", now)
                if table == "gc_agency_touches":
                    for col in ("approved_by", "approved_at", "sent_at", "provider_message_id",
                                *self.STATE_COLS):
                        row.setdefault(col, None)
            pk = self.PK.get(table)
            if pk:
                clash = next((r for r in rows if r[pk] == row[pk]), None)
                if clash is not None:
                    prefer = headers.get("Prefer", "")
                    if "ignore-duplicates" in prefer:
                        return self._resp(201, [], method, url)
                    if "merge-duplicates" in prefer:
                        clash.update(row)
                        return self._resp(201, [dict(clash)], method, url)
                    return self._resp(409, {"message": "duplicate"}, method, url)
            if table == "gc_agency_touches" and any(
                    r["sequence_id"] == row["sequence_id"] and r["touch_number"] == row["touch_number"]
                    for r in rows):
                return self._resp(409, {"message": "duplicate"}, method, url)
            if table == "gc_agency_sequences" and any(
                    r["lead_id"] == row["lead_id"] and r["status"] == "active" for r in rows):
                return self._resp(409, {"message": "duplicate"}, method, url)
            rows.append(row)
            return self._resp(201, [dict(row)], method, url)
        matched = [r for r in rows if all(self._match(r, c, v) for c, v in filters.items())]
        if method == "PATCH":
            if table in ("gc_agency_processed_messages", "gc_agency_pipeline_events"):
                return self._resp(403, {"code": "42501", "message": "permission denied"}, method, url)
            if table == "gc_agency_touches":
                for r in matched:
                    if self._locked_violation(r, json):
                        return self._resp(400, {"code": "23514", "message": "write-once"}, method, url)
            for r in matched:
                r.update(json)
            return self._resp(200, [dict(r) for r in matched], method, url)
        if method == "GET":
            for key in reversed((query.get("order") or "").split(",")):
                if key:
                    col, _, direction = key.partition(".")
                    matched.sort(key=lambda r: (r.get(col) is None, r.get(col)),
                                 reverse=direction == "desc")
            offset = int(query.get("offset", 0))
            limit = int(query.get("limit", 10**9))
            return self._resp(200, [self._embed(r, select) for r in matched[offset:offset + limit]],
                              method, url)
        raise AssertionError(f"unexpected {method}")

    # helpers for the parity scenario
    def add_touch(self, lead_id, touch_number=1, status="awaiting_approval"):
        seq = {"id": next(self.ids), "lead_id": lead_id, "status": "active"}
        self.tables.setdefault("gc_agency_sequences", []).append(seq)
        touch = {"id": next(self.ids), "sequence_id": seq["id"], "touch_number": touch_number,
                 "status": status, "approved_at": None, "created_at": self._now(),
                 **{c: None for c in self.STATE_COLS}}
        self.tables.setdefault("gc_agency_touches", []).append(touch)
        return touch["id"]

    def writes(self):
        return [c for c in self.calls if c[0] in ("POST", "PATCH", "DELETE")]


def supa(fake=None, **kw):
    fake = fake or FakePostgrest()
    return SupabasePipelineState(URL, KEY, client=fake, **kw), fake


# --------------------------------------------------------------------------
# Construction and fail-closed checks
# --------------------------------------------------------------------------

def test_refuses_unconfigured_http_and_browser_credentials(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    with pytest.raises(SupabaseNotConfigured):
        SupabasePipelineState()
    with pytest.raises(SupabaseNotConfigured, match="HTTPS"):
        SupabasePipelineState("http://project.supabase.co", KEY, client=FakePostgrest())
    with pytest.raises(SupabaseNotConfigured, match="publishable"):
        SupabasePipelineState(URL, "sb_publishable_abc", client=FakePostgrest())


def test_construction_makes_no_request_and_first_use_verifies_once():
    state, fake = supa()
    assert fake.calls == []
    assert state.processed_ids() == set()
    probes = [c for c in fake.calls if c[2].get("limit") == "1"]
    assert [c[1] for c in probes] == ["gc_agency_touches", "gc_agency_processed_messages",
                                      "gc_agency_pipeline_events"]
    assert all(c[0] == "GET" for c in probes)
    for col in TOUCH_STATE_COLUMNS:
        assert col in probes[0][2]["select"]
    before = len(fake.calls)
    state.processed_ids()
    assert len(fake.calls) == before + 1  # schema check is cached after success


@pytest.mark.parametrize("fake", [
    FakePostgrest(missing_tables={"gc_agency_processed_messages"}),
    FakePostgrest(missing_tables={"gc_agency_pipeline_events"}),
    FakePostgrest(missing_columns={"approval_hash"}),
], ids=["no-processed-table", "no-events-table", "no-touch-columns"])
def test_missing_schema_fails_closed_on_every_call_and_writes_nothing(fake):
    state, _ = supa(fake)
    calls = [
        lambda: state.processed_ids(),
        lambda: state.mark_processed("m-1", 1, "stop", 2),
        lambda: state.record_control("pause", "rollup", {"day": "2026-12-27"}),
        lambda: state.last_control(),
        lambda: state.resume_acknowledges({"day": "2026-12-27", "updated_at": UPDATED}),
        lambda: state.save_touch_meta(1, {"lead_id": 1, "email": "a@b.example"}),
        lambda: state.touch_meta(1),
        lambda: state.pin_approval(1, H1),
        lambda: state.record_thread(1, "t1"),
        lambda: state.sent_threads(),
        lambda: state.queued_on("2026-12-28"),
    ]
    for call in calls:
        with pytest.raises(PipelineStateUnavailable, match="20261226200000"):
            call()
    assert fake.writes() == []
    assert state._verified is False


def test_server_and_network_errors_also_fail_closed():
    class Broken:
        def __init__(self, exc=None, status=None):
            self.exc, self.status = exc, status

        def request(self, method, url, **kwargs):
            if self.exc:
                raise self.exc
            return httpx.Response(self.status, json={}, request=httpx.Request(method, url))

    for client, text in ((Broken(status=503), "HTTP 503"), (Broken(status=401), "HTTP 401"),
                         (Broken(exc=httpx.ConnectError("down")), "unreachable")):
        state = SupabasePipelineState(URL, KEY, client=client)
        with pytest.raises(PipelineStateUnavailable, match=text):
            state.processed_ids()


# --------------------------------------------------------------------------
# Request shapes
# --------------------------------------------------------------------------

def _draft(lead_id=7, **extra):
    body = "Hello there\n\n--\nfooter"
    return {"lead_id": lead_id, "email": "owner@acme.example", "prospect_key": "osm:1",
            "planned_for": "2026-12-28", "quality_flags": ["short"], "subject": "Hi",
            "body": body, "footer": "--\nfooter", **extra}


def test_request_shapes_for_every_write():
    state, fake = supa()
    tid = fake.add_touch(7)
    state.save_touch_meta(tid, _draft())
    state.pin_approval(tid, H1)
    state.record_thread(tid, "thread-1")
    state.mark_processed("m-1", 7, "interested", 3)
    state.record_control("resume", "admin-token:Owner",
                         {"day": "2026-12-27", "updated_at": UPDATED}, "list cleaned")
    writes = fake.writes()
    save, pin, thread, processed, event = writes
    assert save[0] == "PATCH" and save[1] == "gc_agency_touches" and save[2]["id"] == f"eq.{tid}"
    assert save[3] == {"queued_email": "owner@acme.example", "queued_prospect_key": "osm:1",
                       "planned_for": "2026-12-28", "quality_flags": ["short"],
                       "content_hash": content_hash(_draft())}
    assert pin[2]["approval_hash"] == "is.null" and pin[3] == {"approval_hash": H1}
    assert thread[2]["gmail_thread_id"] == "is.null" and thread[3] == {"gmail_thread_id": "thread-1"}
    assert processed[0] == "POST" and processed[2]["on_conflict"] == "message_id"
    assert processed[3] == {"message_id": "m-1", "lead_id": 7, "outcome": "interested", "reply_id": 3}
    assert event[3] == {"kind": "resume", "actor": "admin-token:Owner", "metrics_day": "2026-12-27",
                        "metrics_updated_at": UPDATED, "detail": {"note": "list cleaned"}}
    # The database clock stamps rows unless a clock is injected.
    assert "processed_at" not in processed[3] and "at" not in event[3]


def test_ignore_duplicates_header_and_timestamp_encoding():
    class Recorder(FakePostgrest):
        def request(self, method, url, params=None, headers=None, json=None, timeout=None):
            self.raw = getattr(self, "raw", [])
            self.raw.append((method, str(httpx.URL(url, params=params)), headers or {}))
            return super().request(method, url, params=params, headers=headers, json=json)

    fake = Recorder()
    state, _ = supa(fake)
    state.mark_processed("m-1", None, "stop", None)
    post = next(r for r in fake.raw if r[0] == "POST")
    assert "resolution=ignore-duplicates" in post[2]["Prefer"]
    state.resume_acknowledges({"day": "2026-12-27", "updated_at": UPDATED})
    get = fake.raw[-1][1]
    assert "%2B00%3A00" in get or "%2B00:00" in get  # '+' must not become a space
    assert unquote(get).count("metrics_updated_at=eq." + UPDATED) == 1


def test_clock_injection_stamps_rows():
    state, fake = supa(clock=lambda: "2026-12-26T00:00:00+00:00")
    state.mark_processed("m-9", 1, "stop", None)
    state.record_control("pause", "rollup", None)
    rows = fake.tables
    assert rows["gc_agency_processed_messages"][0]["processed_at"] == "2026-12-26T00:00:00+00:00"
    assert rows["gc_agency_pipeline_events"][0]["at"] == "2026-12-26T00:00:00+00:00"


def test_input_validation():
    state, fake = supa()
    tid = fake.add_touch(7)
    with pytest.raises(ValueError, match="planned_for"):
        state.save_touch_meta(tid, _draft(planned_for="next tuesday"))
    with pytest.raises(ValueError):
        state.record_control("note", "x", None)
    with pytest.raises(ValueError):
        state.mark_processed("  ", 1, "stop", None)
    with pytest.raises(ValueError):
        state.pin_approval(tid, "")
    with pytest.raises(RuntimeError, match="not found"):
        state.save_touch_meta(99999, _draft())
    with pytest.raises(RuntimeError, match="not found"):
        state.pin_approval(99999, H1)
    assert state.queued_on("") == 0


def test_database_write_once_trigger_surfaces_as_an_error():
    state, fake = supa()
    tid = fake.add_touch(7)
    state.save_touch_meta(tid, _draft())
    touch = fake.tables["gc_agency_touches"][-1]
    touch.update({"status": "approved", "approved_at": "2026-12-28T10:00:00+00:00"})
    # Re-saving different content after approval is refused by the database,
    # surfaced as a 409-mapped conflict rather than a raw HTTP error.
    with pytest.raises(PipelineStateConflict, match="23514"):
        state.save_touch_meta(tid, _draft(subject="Changed"))
    assert touch["content_hash"] == content_hash(_draft())


# --------------------------------------------------------------------------
# Parity: SQLite PipelineState vs SupabasePipelineState
# --------------------------------------------------------------------------

class MetricsStore:
    def __init__(self, row):
        self.row = row

    def latest_metrics_day(self):
        return self.row


PAUSE_ROW = {"day": "2026-12-27", "updated_at": UPDATED, "emails_sent": 100, "opt_outs": 3,
             "bounces": 0, "replies": 0, "positive_replies": 0}


def _scenario(state, add_touch):
    out = {}
    t1, t2 = add_touch(7), add_touch(8)
    out["meta_before"] = state.touch_meta(t1)
    state.save_touch_meta(t1, _draft(7))
    state.save_touch_meta(t2, _draft(8, email="b@other.example", planned_for="2026-12-29",
                                     quality_flags=[]))
    keys = ("lead_id", "email", "prospect_key", "planned_for", "quality_flags", "content_hash",
            "approval_hash", "thread_id")
    out["meta"] = {k: state.touch_meta(t1)[k] for k in keys}
    out["queued"] = [state.queued_on("2026-12-28"), state.queued_on("2026-12-29"),
                     state.queued_on("2026-12-30")]
    state.pin_approval(t1, H1)
    state.pin_approval(t1, H1)  # same value: no-op
    with pytest.raises(PipelineStateConflict):
        state.pin_approval(t1, H2)
    out["approval_hash"] = state.touch_meta(t1)["approval_hash"]
    state.record_thread(t1, "thread-1")
    with pytest.raises(PipelineStateConflict):
        state.record_thread(t1, "thread-2")
    out["threads"] = state.sent_threads()
    out["processed_before"] = state.processed_ids()
    state.mark_processed("m-1", 7, "interested", 3)
    state.mark_processed("m-1", 7, "stop", 4)  # first record wins
    state.mark_processed("m-2", None, "bounce", None)
    out["processed"] = state.processed_ids()
    revenue = MetricsStore(dict(PAUSE_ROW))
    out["paused_initially"] = pause_state(revenue, state)["paused"]
    out["last_none"] = state.last_control()
    state.record_control("pause", "revenue_rollup", PAUSE_ROW, "opt-out rate high")
    last = state.last_control()
    out["last_pause"] = (last["action"], last["actor"], last["metrics_day"], last["detail"])
    out["ack_before"] = state.resume_acknowledges(PAUSE_ROW)
    state.record_control("resume", "admin-token:Owner", PAUSE_ROW, "list cleaned")
    last = state.last_control()
    out["last_resume"] = (last["action"], last["actor"], last["metrics_day"], last["detail"])
    out["ack_after"] = state.resume_acknowledges(PAUSE_ROW)
    out["ack_other_row"] = state.resume_acknowledges({**PAUSE_ROW,
                                                      "updated_at": "2026-12-28T00:00:00+00:00"})
    out["paused_after_resume"] = pause_state(revenue, state)["paused"]
    revenue.row = {**PAUSE_ROW, "updated_at": "2026-12-28T00:00:00+00:00"}
    out["paused_by_newer_row"] = pause_state(revenue, state)["paused"]
    return out


def test_sqlite_and_supabase_states_behave_the_same():
    sqlite_state = PipelineState(":memory:")
    counter = itertools.count(1)
    sqlite_out = _scenario(sqlite_state, lambda lead: next(counter))
    supa_state, fake = supa()
    supa_out = _scenario(supa_state, fake.add_touch)
    assert sqlite_out == supa_out
    assert sqlite_out["meta_before"] is None
    assert sqlite_out["meta"]["lead_id"] == 7 and sqlite_out["meta"]["quality_flags"] == ["short"]
    assert sqlite_out["queued"] == [1, 1, 0]
    assert sqlite_out["threads"] == [{"lead_id": 7, "thread_id": "thread-1"}]
    assert sqlite_out["processed"] == {"m-1", "m-2"}
    assert sqlite_out["paused_initially"] is True
    assert sqlite_out["ack_before"] is False and sqlite_out["ack_after"] is True
    assert sqlite_out["paused_after_resume"] is False and sqlite_out["paused_by_newer_row"] is True
    outcome = fake.tables["gc_agency_processed_messages"][0]["outcome"]
    assert outcome == "interested"


def test_sqlite_write_once_keeps_old_no_row_behaviour():
    state = PipelineState(":memory:")
    state.pin_approval(5, H1)  # no metadata row: nothing to pin (unchanged behaviour)
    state.record_thread(5, "t")
    assert state.touch_meta(5) is None
    state.save_touch_meta(5, _draft())
    state.pin_approval(5, H1)
    assert state.touch_meta(5)["approval_hash"] == H1
    with pytest.raises(DraftConflict):  # PipelineStateConflict is a DraftConflict (409)
        state.pin_approval(5, H2)


# --------------------------------------------------------------------------
# Backend selection
# --------------------------------------------------------------------------

def test_backend_defaults_to_sqlite_and_supabase_needs_both_flags(tmp_path):
    cfg = config.Settings(db_path=str(tmp_path / "agency.db"))
    state, kind = build_pipeline_state(cfg, SqliteRevenueStore(":memory:"), "sqlite")
    assert kind == "sqlite" and isinstance(state, PipelineState)

    revenue = SupabaseRevenueStore(URL, KEY, client=FakePostgrest())
    state, kind = build_pipeline_state(cfg, revenue, "supabase")
    assert kind == "sqlite" and isinstance(state, PipelineState)  # flag unset: still SQLite

    cfg.pipeline_state_backend = "supabase"
    state, kind = build_pipeline_state(cfg, revenue, "supabase")
    assert kind == "supabase" and isinstance(state, SupabasePipelineState)
    assert state.url == URL and state.key == KEY

    with pytest.raises(RuntimeError, match="Supabase revenue store"):
        build_pipeline_state(cfg, SqliteRevenueStore(":memory:"), "sqlite")
    cfg.pipeline_state_backend = "redis"
    with pytest.raises(RuntimeError, match="sqlite or supabase"):
        build_pipeline_state(cfg, revenue, "supabase")


def test_config_reads_the_pipeline_state_flag(monkeypatch):
    monkeypatch.delenv("GHOSTCORP_PIPELINE_STATE_BACKEND", raising=False)
    assert config.load_settings().pipeline_state_backend == "sqlite"
    monkeypatch.setenv("GHOSTCORP_PIPELINE_STATE_BACKEND", " Supabase ")
    assert config.load_settings().pipeline_state_backend == "supabase"
    assert config.Settings().pipeline_state_backend == "sqlite"


# --------------------------------------------------------------------------
# End to end through the API in Supabase mode (fake PostgREST)
# --------------------------------------------------------------------------

TOKEN = "pipeline-state-secret"
H = {"X-Federation-Admin": TOKEN}
NOW = "2026-12-28T15:00:00+00:00"
ADDRESS = "742 Evergreen Terrace, Springfield, IN 47001"
OWNER_GMAIL = "owner@ghostcorp.example"


def _wire(monkeypatch, fake):
    revenue = SupabaseRevenueStore(URL, KEY, client=fake,
                                   clock=lambda: datetime.fromisoformat(NOW))
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", TOKEN)
    monkeypatch.setattr(main, "store", Store(":memory:"))
    monkeypatch.setattr(main, "revenue_store", revenue)
    monkeypatch.setattr(main.settings, "sender_business_name", "Ghost Corp")
    monkeypatch.setattr(main.settings, "sender_postal_address", ADDRESS)
    monkeypatch.setattr(main.settings, "booking_url", "https://calendar.app.google/ghostcorp-demo")
    monkeypatch.setattr(main.settings, "outreach_daily_cap", 25)
    monkeypatch.setattr(main.settings, "paused", False)
    _new_host(monkeypatch, fake)
    return TestClient(main.app)


def _new_host(monkeypatch, fake):
    """A fresh process: new state object, no local disk, same database."""
    state = SupabasePipelineState(URL, KEY, client=fake)
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(
        main.revenue_store, state, lambda: main.store,
        postal_address=lambda: main.settings.sender_postal_address))
    return state


def _lead(email_addr):
    assert main.store.add_lead({"name": "Acme HVAC", "email": email_addr, "city": "Connersville",
                                "source_url": "https://example.org", "prospect_key": "osm:1"}) == "added"
    return next(ld["id"] for ld in main.store.leads() if ld["email"] == email_addr)


def _ingest(client, messages):
    r = client.post("/api/replies/ingest", headers=H,
                    json={"messages": messages, "owner_address": OWNER_GMAIL})
    assert r.status_code == 200, r.text
    return r.json()


def test_state_survives_a_fresh_host_in_supabase_mode(monkeypatch):
    fake = FakePostgrest()
    client = _wire(monkeypatch, fake)
    lead_id = _lead("owner@acmehvac.com")
    r = client.post("/api/outreach/queue", headers=H, json={"now": NOW})
    assert r.status_code == 200, r.text
    touch_id = r.json()["enqueued"][0]
    touch = fake.tables["gc_agency_touches"][0]
    assert touch["planned_for"] == "2026-12-28" and touch["content_hash"]

    _new_host(monkeypatch, fake)
    pending = client.get("/api/outreach/queue", headers=H).json()["pending"]
    assert pending[0]["integrity"] == "ok"  # queue-time hash came from Postgres
    r = client.post(f"/api/outreach/queue/{touch_id}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": pending[0]["content_hash"]})
    assert r.status_code == 200, r.text
    assert touch["approval_hash"] and touch["status"] == "approved"

    _new_host(monkeypatch, fake)  # a redeploy between approval and sending
    export = client.get("/api/outreach/approved", headers=H).json()
    assert export["approved"][0]["sendable_now"] is True, export
    assert client.post("/api/outreach/queue", headers=H,
                       json={"now": NOW}).json()["daily_cap"]["already_queued_today"] == 1

    r = client.post(f"/api/outreach/approved/{touch_id}/mark-sent", headers=H,
                    json={"provider_message_id": "gmail-out-1", "thread_id": "thread1"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/outreach/approved/{touch_id}/mark-sent", headers=H,
                    json={"provider_message_id": "gmail-out-1", "thread_id": "thread9"})
    assert r.status_code == 409  # thread id is write-once

    _new_host(monkeypatch, fake)
    reply = {"id": "in-1", "threadId": "thread1", "sender": "owner@acmehvac.com",
             "subject": "Re: Free web-presence scan", "plaintextBody": "Yes please, send the scan",
             "date": "2026-12-29T10:00:00+00:00", "labelIds": ["INBOX"]}
    first = _ingest(client, [reply])
    assert len(first["processed"]) == 1 and first["processed"][0]["lead_id"] == lead_id
    _new_host(monkeypatch, fake)  # a fresh host must not process it again
    second = _ingest(client, [reply])
    assert second["processed"] == [] and second["skipped_processed"] == 1
    assert len(fake.tables["gc_agency_replies"]) == 1
    assert [r["message_id"] for r in fake.tables["gc_agency_processed_messages"]] == ["in-1"]


def test_pause_and_resume_survive_a_fresh_host_in_supabase_mode(monkeypatch):
    fake = FakePostgrest()
    client = _wire(monkeypatch, fake)
    _lead("owner@acmehvac.com")
    at = "2026-12-27T12:00:00+00:00"
    events = [{"kind": "email_sent", "at": at}] * 100 + [{"kind": "opt_out", "at": at}] * 2
    r = client.post("/api/revenue/rollup", headers=H, json={"events": events, "day": "2026-12-27"})
    assert r.status_code == 200 and r.json()["sending_paused"] is True
    assert fake.tables["gc_agency_pipeline_events"][0]["kind"] == "pause"

    _new_host(monkeypatch, fake)
    assert client.post("/api/outreach/queue", headers=H, json={"now": NOW}).status_code == 423
    r = client.post("/api/outreach/resume", headers=H, json={"resumed_by": "Owner", "note": "ok"})
    assert r.status_code == 200, r.text

    _new_host(monkeypatch, fake)
    assert client.post("/api/outreach/queue", headers=H, json={"now": NOW}).status_code == 200
    kinds = [e["kind"] for e in fake.tables["gc_agency_pipeline_events"]]
    assert kinds == ["pause", "resume"]


def test_routes_return_503_when_state_tables_are_missing(monkeypatch):
    fake = FakePostgrest(missing_tables={"gc_agency_processed_messages"})
    client = _wire(monkeypatch, fake)
    _lead("owner@acmehvac.com")
    r = client.post("/api/outreach/queue", headers=H, json={"now": NOW})
    assert r.status_code == 503
    assert "20261226200000" in r.json()["detail"]
    assert r.headers["Cache-Control"] == "no-store"
    r = client.post("/api/replies/ingest", headers=H, json={"messages": [], "owner_address": OWNER_GMAIL})
    assert r.status_code == 503
    assert fake.writes() == []  # nothing recorded anywhere, no SQLite fallback
    assert not hasattr(main.pipeline_state, "conn")


# --------------------------------------------------------------------------
# Migration text
# --------------------------------------------------------------------------

def _statements(path):
    text = re.sub(r"--[^\n]*", "", path.read_text())
    text = re.sub(r"\$\$.*?\$\$", "$$", text, flags=re.S)
    return [s.strip() for s in text.split(";") if s.strip()]


def test_migration_is_additive_and_private():
    stmts = _statements(MIGRATION)
    lowered = [re.sub(r"\s+", " ", s.lower()) for s in stmts]
    for s in lowered:
        assert not s.startswith(("drop table", "drop column", "truncate", "delete", "update"))
        if s.startswith("alter table public.gc_agency_touches"):
            assert s.startswith("alter table public.gc_agency_touches add column if not exists")
    added = {s.split("add column if not exists ")[1].split(" ")[0]
             for s in lowered if "add column if not exists" in s}
    assert added == set(TOUCH_STATE_COLUMNS)
    text = " ".join(lowered)
    for table in ("gc_agency_processed_messages", "gc_agency_pipeline_events"):
        assert f"create table if not exists public.{table}" in text
        assert f"alter table public.{table} enable row level security" in text
        assert f"revoke all on public.{table} from public, anon, authenticated, service_role" in text
        assert f"grant select, insert on public.{table} to service_role" in text
    assert "create policy" not in text
    assert "drop trigger if exists gc_agency_touches_lock_pipeline_state" in text
    assert "gc_agency_touches_lock_content" not in text  # never touches the content-lock trigger
    assert "not applied to any live database" in MIGRATION.read_text().lower()


def test_rollback_removes_only_what_the_migration_added():
    lowered = [re.sub(r"\s+", " ", s.lower()) for s in _statements(ROLLBACK)]
    dropped_cols = {s.split("drop column if exists ")[1] for s in lowered if "drop column" in s}
    assert dropped_cols == set(TOUCH_STATE_COLUMNS)
    assert {s for s in lowered if s.startswith("drop table")} == {
        "drop table if exists public.gc_agency_pipeline_events",
        "drop table if exists public.gc_agency_processed_messages"}
    assert all("cascade" not in s for s in lowered)
    assert all("gc_agency_touches_lock_content" not in s for s in lowered)
    assert jsonlib.dumps(lowered)  # parsable list of statements


# --------------------------------------------------------------------------
# Batch lookups instead of capped full scans
# --------------------------------------------------------------------------

def test_in_filter_quotes_values_so_odd_ids_round_trip():
    from app.pipeline_state import in_filter
    ids = ["plain", "with,comma", "par(en)s", 'q"uote', "back\\slash"]
    flt = in_filter(ids)
    assert flt.startswith("in.(") and _in_values(flt[3:]) == ids


def test_processed_among_looks_up_only_the_given_ids_in_chunks():
    state, fake = supa()
    for i in range(250):
        state.mark_processed(f"m{i}", None, "interested", None)
    state.mark_processed("odd,(id)", None, "interested", None)
    fake.calls.clear()
    wanted = [f"m{i}" for i in range(0, 250, 2)] + ["odd,(id)", "never-seen"]
    found = state.processed_among(wanted)
    assert found == set(wanted) - {"never-seen"}
    gets = [c for c in fake.calls if c[1] == "gc_agency_processed_messages"]
    assert len(gets) == 2  # 127 distinct ids in chunks of 100
    assert all(c[2]["message_id"].startswith("in.(") for c in gets)
    assert state.processed_among([]) == set()


def test_capped_full_scans_raise_instead_of_truncating(monkeypatch):
    from app import pipeline_state as ps
    monkeypatch.setattr(ps, "_PAGE", 10)
    monkeypatch.setattr(ps, "_MAX_ROWS", 25)
    state, fake = supa()
    for i in range(25):
        state.mark_processed(f"m{i:03d}", None, "x", None)
    assert len(state.processed_ids()) == 25  # exactly at the cap is fine
    pages = [c for c in fake.calls if c[0] == "GET" and c[1] == "gc_agency_processed_messages"
             and c[2].get("limit") == "10"]
    assert "offset" not in pages[-1][2] and pages[-1][2]["message_id"] == "gt.m019"
    state.mark_processed("m999", None, "x", None)
    with pytest.raises(ps.PipelineStateScanCapped):
        state.processed_ids()
    assert issubclass(ps.PipelineStateScanCapped, PipelineStateUnavailable)
    # The batch lookup used by ingestion is not capped.
    assert state.processed_among(["m999", "m000"]) == {"m999", "m000"}


def test_keyset_paging_returns_every_row_with_gaps_in_ids(monkeypatch):
    from app import pipeline_state as ps
    monkeypatch.setattr(ps, "_PAGE", 3)
    state, fake = supa()
    touches = [fake.add_touch(7) for _ in range(8)]
    for tid in touches[::2]:  # leave gaps in the matching ids
        fake.tables["gc_agency_touches"][[t["id"] for t in fake.tables["gc_agency_touches"]]
                                         .index(tid)]["gmail_thread_id"] = f"thread-{tid}"
    rows = state.sent_threads()
    assert sorted(r["thread_id"] for r in rows) == sorted(f"thread-{t}" for t in touches[::2])
    some = state.sent_threads(thread_ids=[f"thread-{touches[0]}", "thread-unknown"])
    assert some == [{"lead_id": 7, "thread_id": f"thread-{touches[0]}"}]


def test_sqlite_state_batch_lookups():
    state = PipelineState(":memory:")
    state.mark_processed("a,1", 1, "x", None)
    state.mark_processed("b", 1, "x", None)
    assert state.processed_among(["a,1", "c", ""]) == {"a,1"}
    state.save_touch_meta(5, _draft())
    state.save_touch_meta(6, _draft())
    state.record_thread(5, "t5")
    state.record_thread(6, "t6")
    assert state.sent_threads(thread_ids=["t6", "nope"]) == [{"lead_id": 7, "thread_id": "t6"}]
    assert len(state.sent_threads()) == 2


def test_last_resume_in_both_stores():
    sup, _ = supa()
    for state in (PipelineState(":memory:"), sup):
        assert state.last_resume() is None
        state.record_control("pause", "rollup", {"day": "2027-01-11", "updated_at": UPDATED}, "x")
        state.record_control("resume", "Owner", {"day": "2027-01-11", "updated_at": UPDATED}, "ok")
        state.record_control("pause", "rollup", {"day": "2027-01-12", "updated_at": UPDATED}, "y")
        got = state.last_resume()
        assert got["action"] == "resume" and got["actor"] == "Owner"
        assert str(got["metrics_day"])[:10] == "2027-01-11"
        assert state.last_control()["action"] == "pause"


class _Scripted(FakePostgrest):
    """Returns one scripted error response for the next matching request."""

    def __init__(self):
        super().__init__()
        self.script = []

    def request(self, method, url, params=None, headers=None, json=None, timeout=None):
        if self.script and self.script[0][0] == method and url.endswith(self.script[0][1]):
            _, _, status, body = self.script.pop(0)
            self.calls.append((method, url.rsplit("/", 1)[-1], {}, json))
            return httpx.Response(status, json=body, request=httpx.Request(method, url))
        return super().request(method, url, params=params, headers=headers, json=json,
                               timeout=timeout)


@pytest.mark.parametrize("status,code,expected,match", [
    (400, "23514", PipelineStateConflict, "23514"),
    (400, "P0001", PipelineStateConflict, "P0001"),
    (409, "23505", PipelineStateConflict, "23505"),
    (400, "42703", PipelineStateUnavailable, "schema is missing"),
    (404, "PGRST205", PipelineStateUnavailable, "schema is missing"),
    (500, "XX000", PipelineStateUnavailable, "HTTP 500"),
    (401, "", PipelineStateUnavailable, "HTTP 401"),
])
def test_http_errors_after_verification_are_translated(status, code, expected, match):
    state, fake = _scripted_state()
    tid = fake.add_touch(7)
    state.save_touch_meta(tid, _draft())
    fake.script.append(("PATCH", "/gc_agency_touches", status, {"code": code, "message": "x"}))
    with pytest.raises(expected, match=match) as caught:
        state.pin_approval(tid, H1)
    assert not isinstance(caught.value, httpx.HTTPError)
    if expected is PipelineStateConflict:
        assert not isinstance(caught.value, PipelineStateUnavailable)
    # A missing schema makes the next call verify again; other errors do not.
    assert state._verified is (match != "schema is missing")


def _scripted_state():
    fake = _Scripted()
    return SupabasePipelineState(URL, KEY, client=fake), fake


def test_network_error_after_verification_is_unavailable_and_post_errors_translate():
    state, fake = _scripted_state()
    state.verify_schema()

    class Down(_Scripted):
        def request(self, *a, **k):
            raise httpx.ReadTimeout("slow")
    state._client = Down()
    with pytest.raises(PipelineStateUnavailable, match="unreachable"):
        state.processed_among(["m1"])
    state._client = fake
    fake.script.append(("POST", "/gc_agency_pipeline_events", 400, {"code": "23514"}))
    with pytest.raises(PipelineStateConflict):
        state.record_control("pause", "x", {"day": "2027-01-11", "updated_at": UPDATED})
    fake.script.append(("POST", "/gc_agency_processed_messages", 503, {}))
    with pytest.raises(PipelineStateUnavailable, match="HTTP 503"):
        state.mark_processed("m1", None, "x", None)


def test_route_maps_a_trigger_refusal_to_409_not_500(monkeypatch):
    fake = _Scripted()
    client = _wire(monkeypatch, fake)
    _lead("owner@acmehvac.com")
    r = client.post("/api/outreach/queue", headers=H, json={"now": NOW})
    assert r.status_code == 200, r.text
    draft = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    # The approval-hash pin is refused by a database trigger (PostgREST 400, 23514).
    fake.script.append(("PATCH", "/gc_agency_touches", 400, {"code": "23514", "message": "locked"}))
    r = client.post(f"/api/outreach/queue/{draft['id']}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": draft["content_hash"]})
    assert r.status_code == 409, r.text
    touch = next(t for t in fake.tables["gc_agency_touches"] if t["id"] == draft["id"])
    assert touch["status"] == "awaiting_approval"  # pinned first, so nothing was approved
    # The schema vanishing after verification answers 503, not 500.
    fake.script.append(("PATCH", "/gc_agency_touches", 404, {"code": "PGRST205"}))
    r = client.post(f"/api/outreach/queue/{draft['id']}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": draft["content_hash"]})
    assert r.status_code == 503, r.text
