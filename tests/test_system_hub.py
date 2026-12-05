import time

import pytest

from app.system_hub import SystemHub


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
