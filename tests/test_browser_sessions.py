import sqlite3
import pytest

from app.browser_sessions import BrowserSessionError, BrowserSessionRegistry


def make_registry():
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    return BrowserSessionRegistry(db)


def test_create_session_starts_in_owner_handoff_and_binds_domain():
    registry = make_registry()
    session = registry.create("owner:ghost", "Review my cloud dashboard",
                              "https://dash.example.com/", ["example.com"])
    assert session["mode"] == "OWNER_HANDOFF"
    assert session["status"] == "ACTIVE"
    assert session["approved_domains"] == ["example.com"]
    assert session["current_url"] == "https://dash.example.com/"


def test_session_rejects_out_of_scope_start_and_bad_ttl():
    registry = make_registry()
    with pytest.raises(BrowserSessionError):
        registry.create("owner", "Task", "https://evil.example/", ["example.com"])
    with pytest.raises(BrowserSessionError):
        registry.create("owner", "Task", "https://example.com/", ttl_seconds=999999)


def test_owner_handoff_and_agent_control_have_separate_action_permissions():
    registry = make_registry()
    session = registry.create("owner", "Inspect docs", "https://docs.example.com/",
                              ["example.com"])
    sid = session["session_id"]
    registry.record_action(sid, "owner", "owner", "owner_click",
                           "https://docs.example.com/login", outcome="succeeded")
    with pytest.raises(BrowserSessionError):
        registry.record_action(sid, "owner", "jarvis", "click",
                               "https://docs.example.com/login")
    registry.set_mode(sid, "owner", "AGENT_CONTROL")
    event = registry.record_action(sid, "owner", "jarvis", "navigate",
                                   "https://docs.example.com/api")
    assert event["actor"] == "jarvis"
    assert event["url"].endswith("/api")
    with pytest.raises(BrowserSessionError):
        registry.record_action(sid, "owner", "owner", "owner_type",
                               "https://docs.example.com/api")


def test_domain_escape_and_consequential_action_are_rejected():
    registry = make_registry()
    session = registry.create("owner", "Review", "https://example.com/",
                              ["example.com"])
    sid = session["session_id"]
    registry.set_mode(sid, "owner", "AGENT_CONTROL")
    with pytest.raises(BrowserSessionError):
        registry.record_action(sid, "owner", "jarvis", "navigate",
                               "https://example.com.attacker.test/")
    with pytest.raises(BrowserSessionError):
        registry.record_action(sid, "owner", "jarvis", "payment",
                               "https://example.com/checkout")
    event = registry.record_action(sid, "owner", "jarvis", "payment",
                                   "https://example.com/checkout", owner_approved=True)
    assert event["owner_approved"] is True


def test_pause_close_and_expiry_fail_closed(monkeypatch):
    registry = make_registry()
    session = registry.create("owner", "Inspect", "https://example.com/")
    sid = session["session_id"]
    registry.set_mode(sid, "owner", "PAUSED")
    with pytest.raises(BrowserSessionError):
        registry.record_action(sid, "owner", "jarvis", "click", "https://example.com/")
    registry.set_mode(sid, "owner", "OWNER_HANDOFF")
    closed = registry.close(sid, "owner")
    assert closed["mode"] == "CLOSED"
    with pytest.raises(BrowserSessionError):
        registry.set_mode(sid, "owner", "AGENT_CONTROL")

    expired = registry.create("owner", "Short task", "https://example.com/", ttl_seconds=60)
    monkeypatch.setattr("app.browser_sessions._now", lambda: expired["expires_at"] + 1)
    assert registry.get(expired["session_id"], "owner")["status"] == "CLOSED"


def test_event_timeline_is_redacted_and_owner_scoped():
    registry = make_registry()
    session = registry.create("owner", "Check status", "https://status.example.com/",
                              ["example.com"])
    sid = session["session_id"]
    registry.set_mode(sid, "owner", "AGENT_CONTROL")
    registry.record_action(sid, "owner", "jarvis", "observe",
                           "https://status.example.com/", outcome="succeeded")
    events = registry.events(sid, "owner")
    assert len(events) == 1
    assert "password" not in events[0]
    with pytest.raises(LookupError):
        registry.events(sid, "someone-else")
