import hashlib
import hmac
import json
import time
import uuid

import pytest

from app.tool_telemetry import TelemetryPolicyError, ToolTelemetry


def signed_event(token, **overrides):
    event = {
        "schema_version": 1,
        "event_id": str(uuid.uuid4()),
        "event_type": "tool.run.completed",
        "occurred_at": "2026-12-18T12:00:00+00:00",
        "tool_id": "ghostcorp.sample",
        "tool_version": "1.0.0",
        "installation_id": "install-001",
        "origin": "owner",
        "status": "success",
        "run_id": "run-001",
        "duration_ms": 123,
        "platform": "android",
    }
    event.update(overrides)
    timestamp = str(int(time.time()))
    body = json.dumps(event, separators=(",", ":"), sort_keys=True).encode()
    signature = hmac.new(token.encode(), timestamp.encode() + b"." + body,
                         hashlib.sha256).hexdigest()
    return event, timestamp, signature


def test_issue_store_hash_and_accept_signed_metadata_event(tmp_path):
    telemetry = ToolTelemetry(str(tmp_path / "events.db"))
    issued = telemetry.issue_token("ghostcorp.sample", "install-001")
    token = issued["token"]
    with telemetry._connect() as conn:
        stored = conn.execute(
            "SELECT token_hash FROM tool_telemetry_tokens"
        ).fetchone()[0]
    assert stored == hashlib.sha256(token.encode()).hexdigest()
    event, timestamp, signature = signed_event(token)
    result = telemetry.ingest(event, token=token, timestamp=timestamp, signature=signature)
    assert result["accepted"] is True
    assert result["duplicate"] is False
    assert telemetry.summary()["events_returned"] == 1


def test_duplicate_event_is_idempotent(tmp_path):
    telemetry = ToolTelemetry(str(tmp_path / "events.db"))
    token = telemetry.issue_token("ghostcorp.sample", "install-001")["token"]
    event, timestamp, signature = signed_event(token)
    assert telemetry.ingest(event, token=token, timestamp=timestamp, signature=signature)["duplicate"] is False
    assert telemetry.ingest(event, token=token, timestamp=timestamp, signature=signature)["duplicate"] is True
    assert telemetry.summary()["events_returned"] == 1


@pytest.mark.parametrize("change", [
    {"origin": "unknown"},
    {"event_type": "admin.payment.sent"},
    {"schema_version": 2},
    {"secret": "should-not-be-accepted"},
    {"duration_ms": -1},
])
def test_rejects_invalid_or_unapproved_event_fields(tmp_path, change):
    telemetry = ToolTelemetry(str(tmp_path / "events.db"))
    token = telemetry.issue_token("ghostcorp.sample", "install-001")["token"]
    event, timestamp, signature = signed_event(token, **change)
    with pytest.raises(TelemetryPolicyError):
        telemetry.ingest(event, token=token, timestamp=timestamp, signature=signature)


def test_rejects_tampering_stale_signature_and_scope_mismatch(tmp_path):
    telemetry = ToolTelemetry(str(tmp_path / "events.db"))
    token = telemetry.issue_token("ghostcorp.sample", "install-001")["token"]
    event, timestamp, signature = signed_event(token)
    changed = dict(event, status="failure")
    with pytest.raises(TelemetryPolicyError, match="signature"):
        telemetry.ingest(changed, token=token, timestamp=timestamp, signature=signature)
    with pytest.raises(TelemetryPolicyError, match="timestamp"):
        telemetry.ingest(event, token=token, timestamp=str(int(time.time()) - 900),
                         signature=signature)
    wrong_token_event, wrong_timestamp, wrong_signature = signed_event("wrong-token")
    with pytest.raises(TelemetryPolicyError, match="scope"):
        telemetry.ingest(wrong_token_event, token="wrong-token",
                         timestamp=wrong_timestamp, signature=wrong_signature)


def test_revocation_blocks_future_events(tmp_path):
    telemetry = ToolTelemetry(str(tmp_path / "events.db"))
    token = telemetry.issue_token("ghostcorp.sample", "install-001")["token"]
    event, timestamp, signature = signed_event(token)
    assert telemetry.revoke_token("ghostcorp.sample", "install-001")
    with pytest.raises(TelemetryPolicyError, match="revoked"):
        telemetry.ingest(event, token=token, timestamp=timestamp, signature=signature)


def test_summary_never_exposes_tokens(tmp_path):
    telemetry = ToolTelemetry(str(tmp_path / "events.db"))
    token = telemetry.issue_token("ghostcorp.sample", "install-001")["token"]
    result = telemetry.summary()
    assert token not in json.dumps(result)
    assert "token" not in json.dumps(result)
    assert "token_hash" not in json.dumps(result)


def test_event_persists_across_connections_and_idempotency_conflicts_are_rejected(tmp_path):
    telemetry = ToolTelemetry(str(tmp_path / "events.db"))
    token = telemetry.issue_token("ghostcorp.sample", "install-001")["token"]
    event, timestamp, signature = signed_event(token)
    accepted = telemetry.ingest(event, token=token, timestamp=timestamp, signature=signature)
    assert accepted["accepted"] is True
    assert accepted["duplicate"] is False

    # An exact replay is idempotent, but reusing the UUID for changed content is not.
    replay = telemetry.ingest(event, token=token, timestamp=timestamp, signature=signature)
    assert replay["duplicate"] is True
    changed = dict(event, status="failure")
    changed_body = json.dumps(changed, separators=(",", ":"), sort_keys=True).encode()
    changed_signature = hmac.new(
        token.encode(), timestamp.encode() + b"." + changed_body, hashlib.sha256
    ).hexdigest()
    with pytest.raises(TelemetryPolicyError, match="conflicts"):
        telemetry.ingest(changed, token=token, timestamp=timestamp, signature=changed_signature)

    # A fresh connection must see the committed row.
    with telemetry._connect() as conn:
        rows = conn.execute(
            "SELECT COUNT(*) FROM tool_telemetry_events WHERE event_id=?",
            (event["event_id"],),
        ).fetchone()[0]
    assert rows == 1


def test_revocation_persists_across_connections(tmp_path):
    telemetry = ToolTelemetry(str(tmp_path / "events.db"))
    token = telemetry.issue_token("ghostcorp.sample", "install-001")["token"]
    assert telemetry.revoke_token("ghostcorp.sample", "install-001") is True
    event, timestamp, signature = signed_event(token)
    with pytest.raises(TelemetryPolicyError, match="revoked"):
        telemetry.ingest(event, token=token, timestamp=timestamp, signature=signature)
