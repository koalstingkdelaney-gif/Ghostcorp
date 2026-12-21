import hashlib
import hmac
import pytest
from app.webhook_security import WebhookVerificationError, verify_hmac_sha256_webhook

def signed(secret,body,timestamp):
    payload=str(timestamp).encode()+b"."+body
    return f"t={timestamp},v1="+hmac.new(secret,payload,hashlib.sha256).hexdigest()

def test_valid_signature_returns_verification_reference():
    secret=b"x"*32
    body=b'{"id":"evt_123","type":"payment.succeeded"}'
    result=verify_hmac_sha256_webhook(provider="example",secret=secret,body=body,
        signature_header=signed(secret,body,1000),now=1000)
    assert result.provider=="example"
    assert result.body_sha256==hashlib.sha256(body).hexdigest()

@pytest.mark.parametrize("body,header",[
    (b'{"id":"evt_123"}',"t=1000,v1="+"0"*64),
    (b"","t=1000,v1="+"0"*64),
    (b"x"*40,"bad"),
])
def test_invalid_signature_or_body_is_rejected(body,header):
    with pytest.raises(WebhookVerificationError):
        verify_hmac_sha256_webhook(provider="example",secret=b"x"*32,body=body,
            signature_header=header,now=1000)

def test_stale_signature_is_rejected():
    secret=b"x"*32
    body=b'{"id":"evt_123"}'
    with pytest.raises(WebhookVerificationError,match="timestamp"):
        verify_hmac_sha256_webhook(provider="example",secret=secret,body=body,
            signature_header=signed(secret,body,1000),now=2000)

def test_short_secret_is_rejected():
    with pytest.raises(WebhookVerificationError,match="32 bytes"):
        verify_hmac_sha256_webhook(provider="example",secret="short",body=b"{}",
            signature_header="t=1000,v1="+"0"*64,now=1000)
