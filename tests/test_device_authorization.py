import time

from app.device_authorization import DeviceAuthorization


def test_device_code_requires_owner_approval_and_issues_scoped_token(tmp_path):
    auth = DeviceAuthorization(str(tmp_path / "devices.db"))
    issued = auth.begin("Spectre test phone")
    assert auth.poll(issued["device_code"])["status"] == "pending"
    assert auth.approve(issued["user_code"], "owner-login") is True
    result = auth.poll(issued["device_code"])
    assert result["status"] == "authorized"
    assert result["scope"] == "spectre:device"
    assert auth.authenticate(result["access_token"])["device_id"] == result["device_id"]
    assert auth.poll(issued["device_code"])["status"] == "consumed"


def test_device_code_cannot_be_approved_twice_or_after_denial(tmp_path):
    auth = DeviceAuthorization(str(tmp_path / "devices.db"))
    denied = auth.begin()
    assert auth.deny(denied["user_code"]) is True
    assert auth.approve(denied["user_code"], "owner-login") is False
    assert auth.poll(denied["device_code"])["status"] == "denied"


def test_device_credentials_are_revocable(tmp_path):
    auth = DeviceAuthorization(str(tmp_path / "devices.db"))
    issued = auth.begin()
    assert auth.approve(issued["user_code"], "owner-login")
    result = auth.poll(issued["device_code"])
    assert auth.authenticate(result["access_token"])
    assert auth.revoke(result["device_id"])
    assert auth.authenticate(result["access_token"]) is None


def test_device_code_expires(tmp_path, monkeypatch):
    auth = DeviceAuthorization(str(tmp_path / "devices.db"))
    issued = auth.begin()
    with auth._connect() as conn:
        conn.execute("UPDATE app_device_codes SET expires_at=?",
                     (int(time.time()) - 1,))
    assert auth.approve(issued["user_code"], "owner-login") is False
    assert auth.poll(issued["device_code"])["status"] == "expired"
