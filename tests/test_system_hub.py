import hashlib
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.system_hub import TOKEN_TTL_SECONDS, SystemHub


def test_registration_requires_explicit_consent_and_returns_one_time_token(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    with pytest.raises(ValueError, match="consent"):
        hub.register(display_name="Laptop", platform="windows",
                     app_version="1.0.0", consent=False)
    result = hub.register(display_name="Laptop", platform="windows",
                          app_version="1.0.0", consent=True)
    assert result["installation_id"].startswith("gch_")
    assert result["installation_token"]
    stored = hub.conn.execute(
        "SELECT token_hash FROM system_hub_installations WHERE installation_id=?",
        (result["installation_id"],),
    ).fetchone()[0]
    assert stored != result["installation_token"]


def test_heartbeat_authentication_and_activity_states(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"), active_window_seconds=180,
                    offline_window_seconds=900)
    item = hub.register(display_name="Browser", platform="web",
                        app_version="1.0.0", consent=True)
    with pytest.raises(PermissionError):
        hub.heartbeat(item["installation_id"], "wrong", state="active",
                      app_version="1.0.0")
    hub.heartbeat(item["installation_id"], item["installation_token"],
                  state="active", app_version="1.0.1")
    listed = hub.list_installations()
    assert listed["counts"]["active"] == 1
    assert listed["items"][0]["app_version"] == "1.0.1"


def test_revocation_invalidates_credential_and_is_visible(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    item = hub.register(display_name="Desktop", platform="windows",
                        app_version="1.0.0", consent=True)
    assert hub.revoke(item["installation_id"]) is True
    with pytest.raises(PermissionError):
        hub.heartbeat(item["installation_id"], item["installation_token"],
                      state="active", app_version="1.0.0")
    assert hub.list_installations()["counts"]["revoked"] == 1


def test_user_can_remove_own_installation(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    item = hub.register(display_name="Phone", platform="android",
                        app_version="1.0.0", consent=True)
    assert hub.remove_self(item["installation_id"], item["installation_token"])
    assert hub.list_installations()["total_returned"] == 0


def test_invalid_platform_and_state_are_rejected(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    with pytest.raises(ValueError, match="platform"):
        hub.register(display_name="Unknown", platform="firmware",
                     app_version="1.0.0", consent=True)
    item = hub.register(display_name="Phone", platform="android",
                        app_version="1.0.0", consent=True)
    with pytest.raises(ValueError, match="state"):
        hub.heartbeat(item["installation_id"], item["installation_token"],
                      state="sleeping", app_version="1.0.0")


def test_heartbeat_and_revocation_are_serialized_across_connections(tmp_path):
    db_path = str(tmp_path / "hub.db")
    owner = SystemHub(db_path)
    worker = SystemHub(db_path)
    item = owner.register(display_name="Laptop", platform="linux",
                          app_version="1.0.0", consent=True)
    barrier = Barrier(2)

    def send_heartbeat():
        barrier.wait()
        try:
            worker.heartbeat(item["installation_id"], item["installation_token"],
                             state="active", app_version="1.0.1")
            return "accepted-before-revocation"
        except PermissionError:
            return "rejected-after-revocation"

    def revoke():
        barrier.wait()
        return owner.revoke(item["installation_id"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        heartbeat_result = pool.submit(send_heartbeat)
        revoke_result = pool.submit(revoke)
        assert revoke_result.result() is True
        assert heartbeat_result.result() in {
            "accepted-before-revocation", "rejected-after-revocation"
        }

    with pytest.raises(PermissionError, match="revoked"):
        worker.heartbeat(item["installation_id"], item["installation_token"],
                         state="active", app_version="1.0.2")
    assert owner.list_installations()["counts"]["revoked"] == 1
    owner.conn.close()
    worker.conn.close()


def test_failed_heartbeat_transaction_rolls_back_and_connection_recovers(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    item = hub.register(display_name="Desktop", platform="windows",
                        app_version="1.0.0", consent=True)
    hub.conn.execute("""
        CREATE TRIGGER reject_system_hub_heartbeat
        BEFORE UPDATE OF app_version ON system_hub_installations
        BEGIN SELECT RAISE(ABORT, 'simulated write failure'); END
    """)
    hub.conn.commit()

    with pytest.raises(sqlite3.IntegrityError, match="simulated write failure"):
        hub.heartbeat(item["installation_id"], item["installation_token"],
                      state="active", app_version="1.0.1")

    row = hub.conn.execute(
        "SELECT app_version FROM system_hub_installations WHERE installation_id=?",
        (item["installation_id"],),
    ).fetchone()
    assert row["app_version"] == "1.0.0"

    hub.conn.execute("DROP TRIGGER reject_system_hub_heartbeat")
    hub.conn.commit()
    accepted = hub.heartbeat(item["installation_id"], item["installation_token"],
                             state="active", app_version="1.0.2")
    assert accepted["accepted"] is True
    hub.conn.close()


def test_concurrent_registrations_from_separate_connections_are_preserved(tmp_path):
    db_path = str(tmp_path / "hub.db")
    first = SystemHub(db_path)
    second = SystemHub(db_path)
    barrier = Barrier(2)

    def register(hub, name):
        barrier.wait()
        return hub.register(display_name=name, platform="linux",
                            app_version="1.0.0", consent=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(register, first, "Workstation A")
        b = pool.submit(register, second, "Workstation B")
        registered = [a.result(), b.result()]

    ids = {item["installation_id"] for item in registered}
    assert len(ids) == 2
    assert first.list_installations()["total_returned"] == 2
    assert second.list_installations()["total_returned"] == 2
    first.conn.close()
    second.conn.close()


def test_owner_rotation_invalidates_old_token_and_returns_replacement_once(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    item = hub.register(display_name="Laptop", platform="linux",
                        app_version="1.0.0", consent=True)

    rotated = hub.rotate(item["installation_id"])

    assert rotated is not None
    assert rotated["installation_token"] != item["installation_token"]
    assert rotated["token_expires_at"] > rotated["rotated_at"]
    with pytest.raises(PermissionError):
        hub.heartbeat(item["installation_id"], item["installation_token"],
                      state="active", app_version="1.0.1")
    accepted = hub.heartbeat(item["installation_id"], rotated["installation_token"],
                             state="active", app_version="1.0.1")
    assert accepted["accepted"] is True
    listed = hub.list_installations()["items"][0]
    assert listed["token_expires_at"] == rotated["token_expires_at"]
    assert "installation_token" not in listed
    hub.conn.close()


def test_expired_installation_credential_is_rejected_and_owner_rotation_recovers(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    item = hub.register(display_name="Phone", platform="android",
                        app_version="1.0.0", consent=True)
    hub.conn.execute(
        "UPDATE system_hub_installations SET token_expires_at=1 WHERE installation_id=?",
        (item["installation_id"],),
    )
    hub.conn.commit()

    with pytest.raises(PermissionError, match="invalid or revoked"):
        hub.heartbeat(item["installation_id"], item["installation_token"],
                      state="active", app_version="1.0.1")

    rotated = hub.rotate(item["installation_id"])
    assert rotated is not None
    assert hub.heartbeat(item["installation_id"], rotated["installation_token"],
                         state="active", app_version="1.0.2")["accepted"] is True
    hub.conn.close()


def test_revoked_installation_cannot_be_rotated(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    item = hub.register(display_name="Desktop", platform="windows",
                        app_version="1.0.0", consent=True)
    assert hub.revoke(item["installation_id"]) is True
    assert hub.rotate(item["installation_id"]) is None
    hub.conn.close()


def test_existing_installation_schema_receives_expiry_without_losing_valid_token(tmp_path):
    db_path = tmp_path / "legacy-hub.db"
    created_at = int(time.time())
    token = "legacy-installation-token"
    legacy = sqlite3.connect(db_path)
    legacy.execute("""
        CREATE TABLE system_hub_installations (
            installation_id TEXT PRIMARY KEY,
            token_hash TEXT NOT NULL,
            display_name TEXT NOT NULL,
            platform TEXT NOT NULL,
            app_version TEXT NOT NULL,
            channel TEXT NOT NULL DEFAULT 'stable',
            consented_at INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            last_seen_at INTEGER NOT NULL,
            last_active_at INTEGER,
            reported_state TEXT NOT NULL DEFAULT 'idle',
            revoked_at INTEGER
        )
    """)
    legacy.execute(
        """INSERT INTO system_hub_installations
           (installation_id,token_hash,display_name,platform,app_version,channel,
            consented_at,created_at,last_seen_at,reported_state)
           VALUES(?,?,?,?,?,?,?,?,?,'active')""",
        ("gch_legacyfixture", hashlib.sha256(token.encode()).hexdigest(),
         "Legacy browser", "web", "1.0.0", "stable",
         created_at, created_at, created_at),
    )
    legacy.commit()
    legacy.close()

    hub = SystemHub(str(db_path))
    row = hub.conn.execute(
        "SELECT token_created_at,token_expires_at FROM system_hub_installations WHERE installation_id=?",
        ("gch_legacyfixture",),
    ).fetchone()
    assert row["token_created_at"] == created_at
    assert row["token_expires_at"] == created_at + TOKEN_TTL_SECONDS
    assert hub.heartbeat("gch_legacyfixture", token, state="active",
                         app_version="1.0.1")["accepted"] is True
    hub.conn.close()



def test_credential_lifecycle_events_are_append_only_and_never_include_tokens(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    item = hub.register(display_name="Quest 3", platform="android",
                        app_version="1.0.0", consent=True)
    rotated = hub.rotate(item["installation_id"])
    assert rotated is not None
    assert hub.revoke(item["installation_id"]) is True

    audit = hub.list_credential_events(installation_id=item["installation_id"])
    assert [event["event_type"] for event in reversed(audit["items"])] == [
        "registered", "credential_rotated", "revoked"
    ]
    assert all("token" not in str(event).lower() for event in audit["items"])
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        hub.conn.execute(
            "UPDATE system_hub_credential_events SET detail='tampered' WHERE event_id=?",
            (audit["items"][0]["event_id"],),
        )
    hub.conn.rollback()
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        hub.conn.execute(
            "DELETE FROM system_hub_credential_events WHERE event_id=?",
            (audit["items"][0]["event_id"],),
        )
    hub.conn.rollback()
    hub.conn.close()


def test_self_removal_keeps_secret_free_lifecycle_audit_event(tmp_path):
    hub = SystemHub(str(tmp_path / "hub.db"))
    item = hub.register(display_name="Phone", platform="ios",
                        app_version="1.0.0", consent=True)
    assert hub.remove_self(item["installation_id"], item["installation_token"])
    audit = hub.list_credential_events(installation_id=item["installation_id"])
    assert audit["total_returned"] == 2
    assert {event["event_type"] for event in audit["items"]} == {
        "registered", "self_removed"
    }
    assert hub.list_installations()["total_returned"] == 0
    hub.conn.close()
