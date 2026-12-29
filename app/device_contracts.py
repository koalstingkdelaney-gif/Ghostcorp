"""Provider-neutral contracts for enrolled Jarvis device clients.

These validators establish message shape and bounds only. They do not
authenticate an installation, grant capability scopes, or authorize actions.
Those decisions remain in the GhostCorp policy and approval layers.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import re
import time
import uuid
from typing import Any, Mapping


SUPPORTED_PLATFORMS = frozenset({
    "android", "ios", "macos", "windows", "linux", "web",
    "alexa", "home_assistant", "vehicle_companion", "robot",
})
DATA_CLASSIFICATIONS = frozenset({"public", "internal", "restricted", "financial"})
RISK_LEVELS = frozenset({"read_only", "low", "moderate", "high", "critical"})
MAX_REQUEST_BYTES = 16_384
MAX_REQUEST_TTL_SECONDS = 300
MAX_SCOPES = 20
MAX_CAPABILITIES = 100
_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{2,79}$")
_INSTALLATION_ID = re.compile(r"^gch_[a-f0-9]{32}$")
_SCOPE = re.compile(r"^[a-z][a-z0-9_.:-]{1,79}$")
_SECRET_KEY = re.compile(
    r"(?:^|[_-])(authorization|access_token|refresh_token|password|passwd|secret|"
    r"api_key|private_key|cookie|session_cookie|mfa_code)(?:$|[_-])",
    re.IGNORECASE,
)


class DeviceContractError(ValueError):
    """A device message violates the shared contract."""


def _bounded_text(value: Any, field: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise DeviceContractError(f"{field} must be non-empty text within {limit} characters")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise DeviceContractError(f"{field} contains control characters")
    return value


def _json_value(value: Any, depth: int = 0) -> Any:
    if depth > 8:
        raise DeviceContractError("payload nesting exceeds the maximum depth")
    if value is None or isinstance(value, (str, bool, int)):
        if isinstance(value, str) and len(value) > 4096:
            raise DeviceContractError("payload string is too large")
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise DeviceContractError("payload numbers must be finite")
        return value
    if isinstance(value, list):
        if len(value) > 100:
            raise DeviceContractError("payload array is too large")
        return [_json_value(item, depth + 1) for item in value]
    if isinstance(value, Mapping):
        if len(value) > 100:
            raise DeviceContractError("payload object has too many fields")
        result = {}
        for key, item in value.items():
            if not isinstance(key, str) or not key or len(key) > 100:
                raise DeviceContractError("payload keys must be bounded strings")
            if _SECRET_KEY.search(key):
                raise DeviceContractError("credential-like fields are not accepted in device payloads")
            result[key] = _json_value(item, depth + 1)
        return result
    raise DeviceContractError("payload must contain JSON-compatible values only")


@dataclass(frozen=True)
class DeviceCapability:
    capability_id: str
    version: str
    risk_level: str
    required_scopes: tuple[str, ...]

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "DeviceCapability":
        if not isinstance(value, Mapping):
            raise DeviceContractError("capability must be an object")
        capability_id = _bounded_text(value.get("capability_id"), "capability_id", 80)
        if not _ID.fullmatch(capability_id):
            raise DeviceContractError("capability_id has an invalid format")
        version = _bounded_text(value.get("version"), "version", 32)
        risk = value.get("risk_level")
        if not isinstance(risk, str) or risk not in RISK_LEVELS:
            raise DeviceContractError("risk_level is not supported")
        scopes = value.get("required_scopes")
        if not isinstance(scopes, list) or len(scopes) > MAX_SCOPES:
            raise DeviceContractError("required_scopes must be a bounded array")
        if any(not isinstance(scope, str) or not _SCOPE.fullmatch(scope) for scope in scopes):
            raise DeviceContractError("required_scopes contains an invalid scope")
        if len(set(scopes)) != len(scopes):
            raise DeviceContractError("required_scopes must be unique")
        return cls(capability_id, version, risk, tuple(scopes))


@dataclass(frozen=True)
class DeviceCapabilityManifest:
    installation_id: str
    platform: str
    platform_version: str
    adapter_version: str
    capabilities: tuple[DeviceCapability, ...]

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "DeviceCapabilityManifest":
        if not isinstance(value, Mapping):
            raise DeviceContractError("manifest must be an object")
        installation_id = value.get("installation_id")
        if not isinstance(installation_id, str) or not _INSTALLATION_ID.fullmatch(installation_id):
            raise DeviceContractError("installation_id is invalid")
        platform = value.get("platform")
        if not isinstance(platform, str) or platform not in SUPPORTED_PLATFORMS:
            raise DeviceContractError("platform is not supported")
        platform_version = _bounded_text(value.get("platform_version"), "platform_version", 40)
        adapter_version = _bounded_text(value.get("adapter_version"), "adapter_version", 40)
        raw_capabilities = value.get("capabilities")
        if not isinstance(raw_capabilities, list) or not 1 <= len(raw_capabilities) <= MAX_CAPABILITIES:
            raise DeviceContractError("capabilities must contain between 1 and 100 entries")
        capabilities = tuple(DeviceCapability.from_mapping(item) for item in raw_capabilities)
        ids = [item.capability_id for item in capabilities]
        if len(ids) != len(set(ids)):
            raise DeviceContractError("capability identifiers must be unique")
        return cls(installation_id, platform, platform_version, adapter_version, capabilities)


@dataclass(frozen=True)
class DeviceRequest:
    request_id: str
    correlation_id: str
    installation_id: str
    capability_id: str
    capability_version: str
    issued_at: int
    expires_at: int
    idempotency_key: str
    data_classification: str
    requested_scopes: tuple[str, ...]
    input: Mapping[str, Any]

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any], *, now: int | None = None) -> "DeviceRequest":
        if not isinstance(value, Mapping):
            raise DeviceContractError("request must be an object")
        current = int(time.time()) if now is None else int(now)
        try:
            request_id = str(uuid.UUID(_bounded_text(value.get("request_id"), "request_id", 36)))
            correlation_id = str(uuid.UUID(_bounded_text(value.get("correlation_id"), "correlation_id", 36)))
        except (ValueError, AttributeError) as exc:
            raise DeviceContractError("request_id and correlation_id must be UUIDs") from exc

        installation_id = value.get("installation_id")
        if not isinstance(installation_id, str) or not _INSTALLATION_ID.fullmatch(installation_id):
            raise DeviceContractError("installation_id is invalid")
        capability_id = _bounded_text(value.get("capability_id"), "capability_id", 80)
        if not _ID.fullmatch(capability_id):
            raise DeviceContractError("capability_id has an invalid format")
        capability_version = _bounded_text(value.get("capability_version"), "capability_version", 32)

        issued_at = value.get("issued_at")
        expires_at = value.get("expires_at")
        if (isinstance(issued_at, bool) or not isinstance(issued_at, int)
                or isinstance(expires_at, bool) or not isinstance(expires_at, int)):
            raise DeviceContractError("issued_at and expires_at must be integer timestamps")
        if issued_at > current + 30 or expires_at <= current or expires_at <= issued_at:
            raise DeviceContractError("request is not currently valid")
        if expires_at - issued_at > MAX_REQUEST_TTL_SECONDS:
            raise DeviceContractError("request lifetime exceeds the maximum allowed TTL")

        idempotency_key = _bounded_text(value.get("idempotency_key"), "idempotency_key", 128)
        if len(idempotency_key) < 8:
            raise DeviceContractError("idempotency_key is too short")
        classification = value.get("data_classification")
        if not isinstance(classification, str) or classification not in DATA_CLASSIFICATIONS:
            raise DeviceContractError("data_classification is not supported")

        scopes = value.get("requested_scopes")
        if not isinstance(scopes, list) or len(scopes) > MAX_SCOPES:
            raise DeviceContractError("requested_scopes must be a bounded array")
        if any(not isinstance(scope, str) or not _SCOPE.fullmatch(scope) for scope in scopes):
            raise DeviceContractError("requested_scopes contains an invalid scope")
        if len(set(scopes)) != len(scopes):
            raise DeviceContractError("requested_scopes must be unique")

        raw_input = value.get("input")
        if not isinstance(raw_input, Mapping):
            raise DeviceContractError("input must be an object")
        safe_input = _json_value(raw_input)
        encoded = json.dumps(safe_input, separators=(",", ":"), ensure_ascii=False,
                             allow_nan=False).encode("utf-8")
        if len(encoded) > MAX_REQUEST_BYTES:
            raise DeviceContractError("request input exceeds the maximum payload size")

        return cls(
            request_id=request_id,
            correlation_id=correlation_id,
            installation_id=installation_id,
            capability_id=capability_id,
            capability_version=capability_version,
            issued_at=issued_at,
            expires_at=expires_at,
            idempotency_key=idempotency_key,
            data_classification=classification,
            requested_scopes=tuple(scopes),
            input=safe_input,
        )
