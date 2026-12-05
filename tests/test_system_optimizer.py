import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.system_optimizer import build_optimizer_router


@pytest.fixture
def client():
    api = FastAPI()
    api.include_router(build_optimizer_router())
    return TestClient(api)


def test_explicit_consent_stateless_suggestions(client):
    path = '/api/system-hub/optimizer/advice'
    result = client.post(path, json={'consent': True, 'online': False, 'storage_used_bytes': 90,
                                     'storage_quota_bytes': 100, 'api_latency_ms': 800})
    assert result.status_code == 200 and result.headers['cache-control'] == 'no-store'
    body = result.json()
    assert [x['id'] for x in body['suggestions']] == ['offline', 'browser_storage_high', 'latency_high']
    assert body['stored'] is False and body['changes_made'] is False
    assert 'not total disk space' in body['limitations']
    assert client.post(path, json={'consent': True}).json()['suggestions'][0]['id'] == 'no_observations'
    assert client.post(path, json={'consent': False, 'online': True}).status_code == 422


@pytest.mark.parametrize('payload', [
    {'consent': 'true'}, {'consent': 1}, {'consent': True, 'online': 'yes'},
    {'consent': True, 'storage_used_bytes': 1},
    {'consent': True, 'storage_used_bytes': 1, 'storage_quota_bytes': 0},
    {'consent': True, 'storage_used_bytes': -1, 'storage_quota_bytes': 100},
    {'consent': True, 'api_latency_ms': 300001}, {'consent': True, 'device_name': 'private'},
])
def test_invalid_and_unwanted_fields_rejected_without_echo(client, payload):
    response = client.post('/api/system-hub/optimizer/advice', json=payload)
    assert response.status_code == 422
    assert response.json() == {'detail': 'Invalid request'}
    assert 'private' not in response.text


def test_boundary_values_and_mixed_observations(client):
    result = client.post('/api/system-hub/optimizer/advice', json={'consent': True, 'online': True,
        'storage_used_bytes': 84, 'storage_quota_bytes': 100, 'api_latency_ms': 799.9}).json()
    assert [x['id'] for x in result['suggestions']] == ['online', 'browser_storage', 'latency']
    result = client.post('/api/system-hub/optimizer/advice', json={'consent': True,
        'storage_used_bytes': 85, 'storage_quota_bytes': 100}).json()
    assert result['suggestions'][0]['id'] == 'browser_storage_high'
