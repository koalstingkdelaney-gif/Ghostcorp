from concurrent.futures import ThreadPoolExecutor
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import main
from app.service_workflow import ServiceWorkflowError, WebsiteServiceWorkflow


def test_api_prepares_consent_based_draft_and_owner_only_queue(tmp_path, monkeypatch):
    service = WebsiteServiceWorkflow(str(tmp_path / 'intake.db'))
    monkeypatch.setattr(main, 'service_workflow', service)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'owner-secret')
    monkeypatch.setenv('PUBLIC_FEEDBACK_RATE_SECRET', 'z' * 40)
    client = TestClient(main.app)
    body = {'business_name': 'Example Business', 'website_url': 'https://example.org',
            'contact_email': 'test@example.org', 'package': 'AI Website',
            'contact_permission': True, 'region_code': 'ca'}
    result = client.post('/api/public/website-audit-requests', json=body)
    assert result.status_code == 200
    assert 'draft' not in result.text and 'test@example.org' not in result.text
    assert client.get('/api/service/intake').status_code == 403
    headers = {'x-federation-admin': 'owner-secret'}
    queue = client.get('/api/service/intake?region_code=CA', headers=headers)
    assert queue.status_code == 200 and queue.headers['cache-control'] == 'no-store'
    item = queue.json()['items'][0]
    assert item['id'] == result.json()['request_id'] and item['region_code'] == 'CA'
    assert item['consent_recorded'] == 1 and item['draft_body']
    assert queue.json()['automatic_send_enabled'] is False
    assert queue.json()['automatic_payment_enabled'] is False
    assert client.get('/api/service/intake?region_code=NY', headers=headers).json()['total'] == 0
    assert client.get('/api/service/intake?region_code=ZZ', headers=headers).status_code == 422
    assert client.get('/api/service/intake?limit=101', headers=headers).status_code == 422
    assert client.post('/api/public/website-audit-requests', json={**body, 'contact_permission': False}).status_code == 422
    assert client.post('/api/public/website-audit-requests', json={**body, 'region_code': 'ZZ'}).status_code == 422
    assert service.intake_overview()['total'] == 1


def test_unrecorded_consent_has_no_draft_and_legacy_is_unknown(tmp_path):
    path = str(tmp_path / 'legacy.db')
    service = WebsiteServiceWorkflow(path)
    service.create_request('Shop', 'https://example.org', 'a@example.org', 'AI Website',
                           'fingerprint', {'AI Website'})
    service.conn.execute("""INSERT INTO website_service_requests
        (business_name,website_url,contact_email,package,created_at,updated_at)
        VALUES('Old','https://example.org','old@example.org','AI Website',1,1)""")
    service.conn.commit()
    queue = WebsiteServiceWorkflow(path).intake_overview()['items']
    assert queue[0]['consent_recorded'] == 0 and not queue[0]['draft_body']
    assert queue[1]['consent_recorded'] is None and queue[1]['draft_body'] is None


def test_atomic_intake_rolls_back_rate_limit_and_request_on_failure(tmp_path):
    service = WebsiteServiceWorkflow(str(tmp_path / 'rollback.db'))
    service.conn.execute("CREATE TRIGGER fail_intake BEFORE INSERT ON website_service_intake BEGIN SELECT RAISE(ABORT, 'test failure'); END")
    service.conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        service.create_request('Shop', 'https://example.org', 'a@example.org', 'AI Website',
                               'fingerprint', {'AI Website'}, contact_permission=True)
    assert service.conn.execute('SELECT count(*) FROM website_service_requests').fetchone()[0] == 0
    assert service.conn.execute('SELECT count(*) FROM website_service_limits').fetchone()[0] == 0


def test_concurrent_intake_honors_per_fingerprint_limit(tmp_path):
    path = str(tmp_path / 'concurrent.db')
    WebsiteServiceWorkflow(path)
    workers = [WebsiteServiceWorkflow(path) for _ in range(5)]
    def submit(service):
        try:
            service.create_request('Shop', 'https://example.org', 'a@example.org', 'AI Website',
                                   'one-fingerprint', {'AI Website'}, contact_permission=True)
            return 'accepted'
        except ServiceWorkflowError:
            return 'limited'
    with ThreadPoolExecutor(max_workers=5) as pool:
        outcomes = list(pool.map(submit, workers))
    assert outcomes.count('accepted') == 3 and outcomes.count('limited') == 2
    assert WebsiteServiceWorkflow(path).intake_overview()['total'] == 3


def test_paused_intake_does_not_create_any_request(monkeypatch, tmp_path):
    service = WebsiteServiceWorkflow(str(tmp_path / 'paused.db'))
    monkeypatch.setattr(main, 'service_workflow', service)
    monkeypatch.setattr(main.settings, 'paused', True)
    monkeypatch.setenv('PUBLIC_FEEDBACK_RATE_SECRET', 'z' * 40)
    client = TestClient(main.app)
    response = client.post('/api/public/website-audit-requests', json={
        'business_name': 'Example Business', 'website_url': 'https://example.org',
        'contact_email': 'test@example.org', 'package': 'AI Website',
        'contact_permission': True, 'region_code': 'IN',
    })
    assert response.status_code == 503
    assert service.intake_overview()['total'] == 0
