import time
import uuid

import pytest

from app.device_contracts import (
    DeviceCapabilityManifest,
    DeviceContractError,
    DeviceRequest,
)


INSTALLATION = "gch_" + "a" * 32


def manifest():
    return {
        "installation_id": INSTALLATION,
        "platform": "android",
        "platform_version": "16",
        "adapter_version": "0.1.0",
        "capabilities": [{
            "capability_id": "jarvis.read_status",
            "version": "1",
            "risk_level": "read_only",
            "required_scopes": ["status.read"],
        }],
    }


def request(**overrides):
    now = int(time.time())
    value = {
        "request_id": str(uuid.uuid4()),
        "correlation_id": str(uuid.uuid4()),
        "installation_id": INSTALLATION,
        "capability_id": "jarvis.read_status",
        "capability_version": "1",
        "issued_at": now,
        "expires_at": now + 60,
        "idempotency_key": "device-request-0001",
        "data_classification": "internal",
        "requested_scopes": ["status.read"],
        "input": {"section": "health"},
    }
    value.update(overrides)
    return value, now


def test_manifest_accepts_supported_platform_and_capabilities():
    parsed = DeviceCapabilityManifest.from_mapping(manifest())
    assert parsed.platform == "android"
    assert parsed.capabilities[0].risk_level == "read_only"
    assert parsed.capabilities[0].required_scopes == ("status.read",)


def test_manifest_rejects_invalid_installation_and_duplicate_capabilities():
    value = manifest()
    value["installation_id"] = "gch_not-a-valid-id"
    with pytest.raises(DeviceContractError, match="installation_id"):
        DeviceCapabilityManifest.from_mapping(value)

    value = manifest()
    value["capabilities"].append(value["capabilities"][0])
    with pytest.raises(DeviceContractError, match="unique"):
        DeviceCapabilityManifest.from_mapping(value)


def test_manifest_rejects_unknown_platform_and_risk():
    value = manifest()
    value["platform"] = "unknown-device"
    with pytest.raises(DeviceContractError, match="platform"):
        DeviceCapabilityManifest.from_mapping(value)

    value = manifest()
    value["capabilities"][0]["risk_level"] = ["unrestricted"]
    with pytest.raises(DeviceContractError, match="risk_level"):
        DeviceCapabilityManifest.from_mapping(value)


def test_device_request_accepts_valid_bounded_envelope():
    value, now = request()
    parsed = DeviceRequest.from_mapping(value, now=now)
    assert parsed.installation_id == INSTALLATION
    assert parsed.requested_scopes == ("status.read",)
    assert parsed.input == {"section": "health"}


@pytest.mark.parametrize("changes,match", [
    ({"expires_at": 1}, "currently valid"),
    ({"issued_at": 1000, "expires_at": 1060}, "currently valid"),
    ({"expires_at": int(time.time()) + 600}, "maximum allowed TTL"),
    ({"data_classification": "secret"}, "data_classification"),
    ({"requested_scopes": ["status.read", "status.read"]}, "unique"),
    ({"idempotency_key": "x"}, "too short"),
])
def test_device_request_rejects_invalid_envelope(changes, match):
    value, now = request(**changes)
    with pytest.raises(DeviceContractError, match=match):
        DeviceRequest.from_mapping(value, now=now)


def test_device_request_rejects_credential_material_in_payload():
    value, now = request(input={"access_token": "do-not-store"})
    with pytest.raises(DeviceContractError, match="credential-like"):
        DeviceRequest.from_mapping(value, now=now)


def test_device_request_rejects_non_finite_numbers_and_non_json_objects():
    value, now = request(input={"measurement": float("nan")})
    with pytest.raises(DeviceContractError, match="finite"):
        DeviceRequest.from_mapping(value, now=now)

    value, now = request(input={"measurement": object()})
    with pytest.raises(DeviceContractError, match="JSON-compatible"):
        DeviceRequest.from_mapping(value, now=now)


def test_device_request_rejects_oversized_payload():
    value, now = request(input={"blob": "x" * 17000})
    with pytest.raises(DeviceContractError, match="too large"):
        DeviceRequest.from_mapping(value, now=now)


def test_device_request_rejects_boolean_timestamps():
    value, now = request(issued_at=True)
    with pytest.raises(DeviceContractError, match="integer timestamps"):
        DeviceRequest.from_mapping(value, now=now)
