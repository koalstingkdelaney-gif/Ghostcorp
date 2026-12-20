import sqlite3
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.camera_intelligence import CameraCatalogue, build_camera_router

def make_client(tmp_path):
    catalogue=CameraCatalogue(str(tmp_path/"cameras.db"))
    api=FastAPI()
    api.include_router(build_camera_router(catalogue,lambda: True,lambda: None,lambda request:"test-owner"))
    return TestClient(api),catalogue

def record(**overrides):
    data={"source_id":"osm-123","source_name":"OpenStreetMap",
          "source_url":"https://www.openstreetmap.org/node/123",
          "latitude":39.7,"longitude":-85.1,"camera_type":"ALPR",
          "manufacturer":"Flock Safety","operator":"Example agency",
          "direction_degrees":137,"confidence":"reported","status":"unverified",
          "source_edited_at":"2026-12-15"}
    return {**data,**overrides}

def test_import_and_bounding_box_query(tmp_path):
    client,catalogue=make_client(tmp_path)
    response=client.post("/api/v1/cameras/import",json={"records":[record()]})
    assert response.status_code==200
    assert response.json()["count"]==1
    result=client.get("/api/v1/cameras",params={"south":39,"west":-86,"north":40,"east":-85})
    assert result.status_code==200
    assert result.json()["items"][0]["manufacturer"]=="Flock Safety"
    assert result.json()["location_tracking"]=="not performed"
    assert len(catalogue.list_records(None,None,None,None,10))==1

def test_import_is_idempotent_and_updates_source_record(tmp_path):
    client,_=make_client(tmp_path)
    assert client.post("/api/v1/cameras/import",json={"records":[record()]}).status_code==200
    assert client.post("/api/v1/cameras/import",json={"records":[record(latitude=39.8)]}).status_code==200
    items=client.get("/api/v1/cameras").json()["items"]
    assert len(items)==1 and items[0]["latitude"]==39.8

def test_bounding_box_must_be_complete_and_ordered(tmp_path):
    client,_=make_client(tmp_path)
    assert client.get("/api/v1/cameras",params={"south":39}).status_code==422
    assert client.get("/api/v1/cameras",params={"south":40,"west":-86,"north":39,"east":-85}).status_code==422

@pytest.mark.parametrize("url",[
    "http://example.org/node/1","https://user:pass@example.org/node/1",
    "https://example.org/node/1?token=secret","https://example.org/node/1#fragment"
])
def test_rejects_unsafe_provenance_urls(tmp_path,url):
    client,_=make_client(tmp_path)
    response=client.post("/api/v1/cameras/import",json={"records":[record(source_url=url)]})
    assert response.status_code==422

def test_rejects_out_of_range_coordinates(tmp_path):
    client,_=make_client(tmp_path)
    assert client.post("/api/v1/cameras/import",json={"records":[record(latitude=91)]}).status_code==422

def test_read_endpoint_accepts_explicit_permissive_test_gate(tmp_path):
    client,_=make_client(tmp_path)
    assert client.get("/api/v1/cameras").status_code==200


def test_camera_api_requires_owner_and_keeps_data_private(tmp_path, monkeypatch):
    from app import main
    from fastapi import FastAPI
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "synthetic-camera-owner")
    monkeypatch.setattr(main.settings, "paused", False)
    catalogue = CameraCatalogue(str(tmp_path / "camera-private.db"))
    api = FastAPI()
    api.include_router(build_camera_router(catalogue, main.require_federation_admin,
                                           main.guard_mutation, main.ai_registry_actor))
    client = TestClient(api)
    owner = {"X-Federation-Admin": "synthetic-camera-owner"}
    for method, path in [("GET", "/api/v1/cameras"), ("POST", "/api/v1/cameras/import")]:
        denied = client.request(method, path, json={"records": [record()]} if method == "POST" else None)
        assert denied.status_code == 403
        assert denied.headers["cache-control"] == "no-store"
    assert client.post("/api/v1/cameras/import", headers=owner, json={"records": [record()]}).status_code == 200
    result = client.get("/api/v1/cameras", headers=owner)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    assert result.json()["public_distribution"] == "not enabled"
    assert "not been independently verified" in result.json()["verification"]
    monkeypatch.setattr(main.settings, "paused", True)
    assert client.post("/api/v1/cameras/import", headers=owner, json={"records": [record()]}).status_code == 503
