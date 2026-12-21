import hashlib
import pytest
from app.webhook_inbox import WebhookInbox, WebhookInboxError
from app.webhook_security import WebhookVerification

def proof(body):
    return WebhookVerification("example",hashlib.sha256(body).hexdigest(),1000)

def test_verified_event_is_accepted_once_and_processed_once():
    inbox=WebhookInbox(":memory:")
    verified=proof(b'{"id":"evt_1"}')
    first=inbox.accept_verified(verification=verified,event_id="evt_1")
    second=inbox.accept_verified(verification=verified,event_id="evt_1")
    assert first.accepted is True
    assert second.accepted is False
    assert inbox.mark_processed(provider="example",event_id="evt_1") is True
    assert inbox.mark_processed(provider="example",event_id="evt_1") is False
    assert inbox.get(provider="example",event_id="evt_1")["status"]=="PROCESSED"

def test_event_id_cannot_be_reused_for_different_body():
    inbox=WebhookInbox(":memory:")
    inbox.accept_verified(verification=proof(b'{"id":"evt_1","amount":100}'),event_id="evt_1")
    with pytest.raises(WebhookInboxError,match="different payload"):
        inbox.accept_verified(verification=proof(b'{"id":"evt_1","amount":999}'),event_id="evt_1")

def test_inbox_requires_verification_object():
    inbox=WebhookInbox(":memory:")
    with pytest.raises(WebhookInboxError,match="verified"):
        inbox.accept_verified(verification=None,event_id="evt_1")
