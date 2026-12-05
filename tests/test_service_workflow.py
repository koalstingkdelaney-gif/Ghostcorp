import pytest

from app.service_workflow import ServiceWorkflowError, WebsiteServiceWorkflow


def create_request(workflow):
    fingerprint = workflow.fingerprint("203.0.113.70", "service-secret-" + "q" * 40)
    return workflow.create_request(
        "Local Shop", "https://shop.example", "owner@shop.example",
        "AI Website", fingerprint,
        {"AI Website", "AI Front Desk", "Property Video Walkthroughs"},
    )


def test_website_service_requires_explicit_contact_and_https():
    workflow = WebsiteServiceWorkflow(":memory:")
    fp = workflow.fingerprint("203.0.113.71", "service-secret-" + "r" * 40)
    with pytest.raises(ServiceWorkflowError):
        workflow.create_request("Local Shop", "http://shop.example", "owner@shop.example",
                                "AI Website", fp, {"AI Website"})


def test_customer_must_approve_proposal_before_paid_delivery():
    workflow = WebsiteServiceWorkflow(":memory:")
    request = create_request(workflow)
    workflow.record_audit(request["id"], {"findings": ["Missing page title"]})
    workflow.record_proposal(request["id"], {
        "package": "AI Website", "total_upfront_usd": 499,
        "body": "A fixed-price website proposal for Local Shop.",
    })
    item, token = workflow.issue_customer_approval(request["id"])
    assert item["status"] == "AWAITING_CUSTOMER_APPROVAL"
    with pytest.raises(ServiceWorkflowError, match="customer approval"):
        workflow.update_delivery(request["id"], "IN_PROGRESS", payment_sale_id="sale-1")
    accepted = workflow.customer_decide(token, "ACCEPTED")
    assert accepted["status"] == "CUSTOMER_APPROVED"
    with pytest.raises(ServiceWorkflowError, match="verified Gumroad"):
        workflow.update_delivery(request["id"], "IN_PROGRESS")
    started = workflow.update_delivery(request["id"], "IN_PROGRESS", payment_sale_id="sale-1")
    assert started["status"] == "IN_PROGRESS"
    delivered = workflow.update_delivery(
        request["id"], "DELIVERED", "Completed the agreed site build and tested the contact form.",
        "https://deliverables.example/site", "sale-1",
    )
    assert delivered["status"] == "DELIVERED"
    assert delivered["payment_sale_id"] == "sale-1"


def test_customer_approval_link_is_single_use():
    workflow = WebsiteServiceWorkflow(":memory:")
    request = create_request(workflow)
    workflow.record_audit(request["id"], {"findings": []})
    workflow.record_proposal(request["id"], {"body": "Proposal body."})
    _, token = workflow.issue_customer_approval(request["id"])
    workflow.customer_decide(token, "DECLINED")
    with pytest.raises(LookupError):
        workflow.get_public_approval(token)


def test_website_service_intake_rate_limit():
    workflow = WebsiteServiceWorkflow(":memory:")
    fp = workflow.fingerprint("203.0.113.72", "service-secret-" + "s" * 40)
    for _ in range(3):
        workflow.create_request("Local Shop", "https://shop.example", "owner@shop.example",
                                "AI Website", fp, {"AI Website"})
    with pytest.raises(ServiceWorkflowError, match="limit"):
        workflow.create_request("Local Shop", "https://shop.example", "owner@shop.example",
                                "AI Website", fp, {"AI Website"})


def test_sale_can_only_be_assigned_to_one_request_across_instances(tmp_path):
    path = str(tmp_path / 'services.db')
    first = WebsiteServiceWorkflow(path)
    second = WebsiteServiceWorkflow(path)
    a, b = create_request(first), create_request(first)
    first.conn.execute("UPDATE website_service_requests SET status='CUSTOMER_APPROVED' WHERE id IN (?,?)", (a['id'], b['id']))
    first.conn.commit()
    assert first.update_delivery(a['id'], 'IN_PROGRESS', payment_sale_id='sale-one')['status'] == 'IN_PROGRESS'
    with pytest.raises(ServiceWorkflowError, match='already assigned'):
        second.update_delivery(b['id'], 'IN_PROGRESS', payment_sale_id='sale-one')
    with pytest.raises(ServiceWorkflowError, match='cannot be changed'):
        second.update_delivery(a['id'], 'IN_PROGRESS', payment_sale_id='sale-two')
    assert first.get(b['id'])['status'] == 'CUSTOMER_APPROVED'
    assert second.update_delivery(a['id'], 'DELIVERED', 'Completed work and verified all the pages.',
                                  'https://example.org/result', 'sale-one')['status'] == 'DELIVERED'


def test_sale_assignment_concurrent_requests(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    path = str(tmp_path / 'concurrent.db')
    writer = WebsiteServiceWorkflow(path)
    a, b = create_request(writer), create_request(writer)
    writer.conn.execute("UPDATE website_service_requests SET status='CUSTOMER_APPROVED' WHERE id IN (?,?)", (a['id'], b['id']))
    writer.conn.commit()
    workers = [WebsiteServiceWorkflow(path), WebsiteServiceWorkflow(path)]
    def claim(args):
        workflow, item = args
        try:
            return workflow.update_delivery(item['id'], 'IN_PROGRESS', payment_sale_id='sale-race')['status']
        except ServiceWorkflowError:
            return 'blocked'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, zip(workers, [a, b])))
    assert sorted(results) == ['IN_PROGRESS', 'blocked']


def test_approval_token_must_still_be_unexpired_at_update(monkeypatch):
    workflow = WebsiteServiceWorkflow(':memory:')
    request = create_request(workflow)
    workflow.record_audit(request['id'], {'findings': []})
    workflow.record_proposal(request['id'], {'body': 'Proposal body.'})
    _, token = workflow.issue_customer_approval(request['id'])
    original = workflow.get_public_approval
    def expire_after_preview(value):
        result = original(value)
        workflow.conn.execute('UPDATE website_service_requests SET token_expires_at=1 WHERE id=?', (request['id'],))
        workflow.conn.commit()
        return result
    monkeypatch.setattr(workflow, 'get_public_approval', expire_after_preview)
    with pytest.raises(LookupError):
        workflow.customer_decide(token, 'ACCEPTED')
    assert workflow.get(request['id'])['status'] == 'AWAITING_CUSTOMER_APPROVAL'


def test_old_database_without_payment_column_is_preserved(tmp_path):
    import sqlite3
    path = str(tmp_path / 'legacy.db')
    with sqlite3.connect(path) as conn:
        conn.executescript('''
            CREATE TABLE website_service_requests (
              id INTEGER PRIMARY KEY AUTOINCREMENT, business_name TEXT NOT NULL,
              website_url TEXT NOT NULL, contact_email TEXT NOT NULL, package TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'RECEIVED', audit_json TEXT NOT NULL DEFAULT '{}',
              proposal_json TEXT NOT NULL DEFAULT '{}', approval_token_hash TEXT NOT NULL DEFAULT '',
              token_expires_at INTEGER NOT NULL DEFAULT 0, accepted_at INTEGER NOT NULL DEFAULT 0,
              delivery_notes TEXT NOT NULL DEFAULT '', deliverable_url TEXT NOT NULL DEFAULT '',
              created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
            );
            INSERT INTO website_service_requests(business_name,website_url,contact_email,package,created_at,updated_at)
            VALUES('Old Shop','https://example.org','owner@example.org','AI Website',1,1);
        ''')
    workflow = WebsiteServiceWorkflow(path)
    assert workflow.get(1)['business_name'] == 'Old Shop'
    assert workflow.get(1)['payment_sale_id'] == ''
    assert workflow.conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='idx_website_service_payment'").fetchone()
