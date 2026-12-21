import pytest
from app.owned_device_security import assess_owned_device


def test_requires_explicit_owner_authorization():
    with pytest.raises(ValueError, match="authorization"):
        assess_owned_device({"asset_id": "phone-1", "platform": "android"})


def test_reports_android_hardening_findings_from_supplied_inventory():
    result = assess_owned_device({
        "asset_id": "phone-1",
        "platform": "android",
        "authorized_owner": True,
        "screen_lock": False,
        "encryption_enabled": False,
        "automatic_updates": False,
        "developer_options_enabled": True,
        "usb_debugging_enabled": True,
        "unknown_app_sources_allowed": True,
        "backups_verified": False
    })
    codes = {item["code"] for item in result["findings"]}
    assert {"DEVICE-001", "DEVICE-002", "DEVICE-003", "ANDROID-001",
            "ANDROID-002", "ANDROID-003", "DEVICE-005"} <= codes
    assert result["assessment_type"] == "PASSIVE_INVENTORY_BASELINE"


def test_rejects_unsupported_platform_and_bad_patch_date():
    with pytest.raises(ValueError, match="unsupported"):
        assess_owned_device({"asset_id": "x", "platform": "alien",
                             "authorized_owner": True})
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        assess_owned_device({"asset_id": "x", "platform": "android",
                             "authorized_owner": True, "security_patch_date": "yesterday"})
