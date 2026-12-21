"""Provider-neutral timestamped HMAC-SHA256 webhook verification."""
from __future__ import annotations
import hashlib
import hmac
import re
import time
from dataclasses import dataclass

class WebhookVerificationError(ValueError):
    pass

@dataclass(frozen=True)
class WebhookVerification:
    provider: str
    body_sha256: str
    signed_timestamp: int

_PART = re.compile(r"^(t|v1)=([A-Za-z0-9]+)$")

def verify_hmac_sha256_webhook(*, provider: str, secret: str | bytes,
    body: bytes, signature_header: str, now: int | None = None,
    tolerance_seconds: int = 300, max_body_bytes: int = 1_048_576) -> WebhookVerification:
    """Verify t=<unix>,v1=<hex> over HMAC-SHA256(timestamp + '.' + raw body)."""
    if not isinstance(provider, str) or not provider or provider.strip().lower() != provider:
        raise WebhookVerificationError("provider must be a lowercase identifier")
    if isinstance(secret, str):
        secret_bytes = secret.encode("utf-8")
    elif isinstance(secret, bytes):
        secret_bytes = secret
    else:
        raise WebhookVerificationError("secret must be text or bytes")
    if len(secret_bytes) < 32:
        raise WebhookVerificationError("webhook secret must contain at least 32 bytes")
    if not isinstance(body, bytes) or not body or len(body) > max_body_bytes:
        raise WebhookVerificationError("webhook body is empty or exceeds the size limit")
    if not isinstance(signature_header, str) or len(signature_header) > 1024:
        raise WebhookVerificationError("invalid signature header")
    if tolerance_seconds < 1 or tolerance_seconds > 3600:
        raise WebhookVerificationError("timestamp tolerance is outside the allowed range")
    timestamps, signatures = [], []
    for raw_part in signature_header.split(","):
        match = _PART.fullmatch(raw_part.strip())
        if not match:
            raise WebhookVerificationError("malformed signature header")
        key, value = match.groups()
        if key == "t":
            timestamps.append(value)
        else:
            signatures.append(value)
    if len(timestamps) != 1 or not signatures or not timestamps[0].isdigit():
        raise WebhookVerificationError("signature header requires one timestamp and a v1 signature")
    timestamp_text = timestamps[0]
    timestamp = int(timestamp_text)
    current = int(time.time()) if now is None else int(now)
    if abs(current - timestamp) > tolerance_seconds:
        raise WebhookVerificationError("webhook timestamp is outside the allowed tolerance")
    payload = timestamp_text.encode("ascii") + b"." + body
    expected = hmac.new(secret_bytes, payload, hashlib.sha256).hexdigest()
    valid = any(len(value) == 64 and hmac.compare_digest(expected, value.lower())
                for value in signatures)
    if not valid:
        raise WebhookVerificationError("webhook signature verification failed")
    return WebhookVerification(provider, hashlib.sha256(body).hexdigest(), timestamp)
