import pytest
from fastapi.testclient import TestClient

from app import main
from app.service_workflow import WebsiteServiceWorkflow


@pytest.fixture
def workflow():
    service = WebsiteServiceWorkflow(":memory:")
    service.create_request("Example Shop", "https://example.invalid", "owner@example.invalid",
                           "AI Website", "synthetic-fingerprint", {"AI Website"},
                           contact_permission=True)
    yield service
    service.conn.close()


@pytest.mark.parametrize("status,action", [
    ("RECEIVED", "review_request"), ("AUDITED", "review_audit"),
    ("PROPOSAL_READY", "review_proposal"), ("AWAITING_CUSTOMER_APPROVAL", "await_decision"),
    ("CUSTOMER_APPROVED", "verify_payment"), ("CUSTOMER_DECLINED", "respect_decline"),
    ("IN_PROGRESS", "review_delivery"), ("DELIVERED", "review_completion"),
    ("UNRECOGNIZED", "manual_review"),
])
def test_next_steps_are_status_aware_and_read_only(workflow, status, action):
    workflow.conn.execute("UPDATE website_service_requests SET status=?,token_expires_at=200 WHERE id=1", (status,))
    workflow.conn.commit()
    before = list(workflow.conn.iterdump())
    result = workflow.next_step(1, now=100)
    assert result["next_action"] == action
    assert result["contact_permission"] == "recorded"
    assert result["automatic_contact"] is result["automatic_payment"] is result["automatic_execution"] is False
    assert "owner@example.invalid" not in str(result)
    assert list(workflow.conn.iterdump()) == before


def test_expiry_unknown_or_absent_consent_and_missing_request(workflow):
    workflow.conn.execute("UPDATE website_service_requests SET status='AWAITING_CUSTOMER_APPROVAL',token_expires_at=99 WHERE id=1")
    workflow.conn.execute("DELETE FROM website_service_intake WHERE request_id=1")
    workflow.conn.commit()
    result = workflow.next_step(1, now=100)
    assert result["next_action"] == "approval_link_expired"
    assert result["contact_permission"] == "unknown"
    with pytest.raises(LookupError):
        workflow.next_step(42)
    workflow.conn.execute("INSERT INTO website_service_intake (request_id,consent_recorded,created_at) VALUES (1,0,1)")
    workflow.conn.commit()
    assert workflow.next_step(1)["contact_permission"] == "not_recorded"


def test_owner_api_auth_no_store_and_not_found(workflow, monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "test-sales-owner-secret")
    monkeypatch.setattr(main, "service_workflow", workflow)
    client = TestClient(main.app)
    path = "/api/service/requests/1/next-step"
    denied = client.get(path)
    assert denied.status_code == 403
    assert denied.headers["cache-control"] == "no-store"
    headers = {"X-Federation-Admin": "test-sales-owner-secret"}
    result = client.get(path, headers=headers)
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert result.json()["next_action"] == "review_request"
    missing = client.get("/api/service/requests/42/next-step", headers=headers)
    assert missing.status_code == 404
    assert missing.headers["cache-control"] == "no-store"
