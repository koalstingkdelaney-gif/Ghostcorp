import os
import sys
from urllib.parse import parse_qs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import httpx
import pytest

from app import discovery
from app.discovery import DiscoveryRecordError, build_overpass_query, fetch_openstreetmap_businesses, ingest_results, normalize_result
from app.store import Store


def valid_record(**overrides):
    record = {"name": "Example Roofing", "email": "info@example.com", "city": "Birdseye",
              "vertical": "roofing", "service": "AI Website", "source_url": "https://example.com/contact"}
    record.update(overrides)
    return record


def test_normalize_requires_provider_and_provenance():
    result = normalize_result(valid_record(), "approved-search")
    assert result["source"] == "discovery:approved-search"
    assert result["email"] == "info@example.com"
    with pytest.raises(DiscoveryRecordError):
        normalize_result(valid_record(source_url=""), "approved-search")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://localhost/admin",
    "http://127.0.0.1/private", "https://user:pass@example.com/", "https://[::1]/"])
def test_normalize_rejects_unsafe_source_urls(url):
    with pytest.raises(DiscoveryRecordError):
        normalize_result(valid_record(source_url=url), "approved-search")


def test_ingestion_deduplicates_and_respects_suppressions():
    store = Store(":memory:")
    store.suppress("optout@example.com", "opt-out")
    result = ingest_results(store, [valid_record(), valid_record(),
        valid_record(name="Opted out", email="optout@example.com"),
        valid_record(name="", email="bad@example.com")], "approved-search")
    assert result["counts"] == {"added": 1, "duplicate": 1, "suppressed": 1, "rejected": 1}
    assert len(result["errors"]) == 1


def test_ingestion_has_bounded_batch_size():
    with pytest.raises(DiscoveryRecordError):
        ingest_results(Store(":memory:"), [valid_record()] * 101, "approved-search")


def test_contact_form_or_phone_only_prospects_are_accepted_without_fake_email():
    store = Store(":memory:")
    result = ingest_results(store, [valid_record(email="", public_phone="(765) 555-0123",
        contact_url="https://example.com/contact", contact_permission="not_recorded")], "approved-search")
    assert result["counts"]["added"] == 1
    lead = store.leads()[0]
    assert lead["email"] is None
    assert lead["public_phone"] == "(765) 555-0123"
    assert lead["contact_channel"] == "phone"
    assert lead["contact_permission"] == "not_recorded"


def test_no_contact_details_are_not_invented_and_same_business_deduplicates():
    store = Store(":memory:")
    item = valid_record(email="", public_phone="", contact_url="")
    assert ingest_results(store, [item], "approved-search")["counts"]["added"] == 1
    assert ingest_results(store, [item], "approved-search")["counts"]["duplicate"] == 1
    assert next(row for row in store.leads() if row["name"] == "Phone Only Prospect")["email"] is None
    assert store.leads()[0]["contact_channel"] == "none"


def test_invalid_contact_url_and_opted_out_record_are_rejected_or_suppressed():
    with pytest.raises(DiscoveryRecordError):
        normalize_result(valid_record(email="", contact_url="http://127.0.0.1/admin"), "approved-search")
    store = Store(":memory:")
    result = ingest_results(store, [valid_record(email="", contact_permission="opted_out")], "approved-search")
    assert result["counts"]["suppressed"] == 1
    assert store.leads() == []
    repeated = ingest_results(store, [valid_record(name="Opted out", email="", contact_permission="not_recorded")], "approved-search")
    assert repeated["counts"]["suppressed"] == 1


def test_overpass_query_is_bounded_and_rejects_query_injection():
    query = build_overpass_query("Connersville", "Indiana", 25)
    assert 'area["name"="Connersville"]' in query
    assert "out center tags 25;" in query
    with pytest.raises(DiscoveryRecordError):
        build_overpass_query('Town"];node(1);out;', "Indiana", 25)
    with pytest.raises(DiscoveryRecordError):
        build_overpass_query("Connersville", "Indiana", 500)


def test_openstreetmap_adapter_maps_public_tags_and_keeps_consent_unknown(monkeypatch):
    payload = {"osm3s": {"timestamp_osm_base": "2026-12-20T12:00:00Z"},
        "elements": [{"type": "node", "id": 12345, "lat": 39.64, "lon": -85.14,
        "tags": {"name": "Example Contractor", "craft": "carpenter",
                 "phone": "+1 765 555 0100", "website": "example.org"}}]}
    def handler(request):
        assert request.url == httpx.URL(discovery.OVERPASS_URL)
        body = parse_qs(request.content.decode())
        assert "Connersville" in body["data"][0]
        assert request.headers["user-agent"] == discovery.OVERPASS_USER_AGENT
        return httpx.Response(200, json=payload)
    monkeypatch.setattr(discovery, "_LAST_OVERPASS_QUERY_AT", None)
    result = fetch_openstreetmap_businesses("Connersville", "Indiana", 10,
        transport=httpx.MockTransport(handler))
    assert result["attribution"] == "© OpenStreetMap contributors, ODbL 1.0"
    assert len(result["results"]) == 1
    lead = normalize_result(result["results"][0], result["provider"])
    assert lead["name"] == "Example Contractor"
    assert lead["contact_url"] == "https://example.org"
    assert lead["public_phone"] == "+1 765 555 0100"
    assert lead["contact_permission"] == "not_recorded"


def test_openstreetmap_adapter_rate_limits_calls(monkeypatch):
    monkeypatch.setattr(discovery, "_LAST_OVERPASS_QUERY_AT", 1000.0)
    monkeypatch.setattr(discovery.time, "monotonic", lambda: 1001.0)
    with pytest.raises(DiscoveryRecordError, match="rate-limited"):
        fetch_openstreetmap_businesses("Connersville", "Indiana", 10)
