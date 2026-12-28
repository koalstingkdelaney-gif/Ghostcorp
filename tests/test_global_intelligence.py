from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.global_intelligence import (
    IntelligenceEvent,
    PlaceReference,
    SourceReference,
    SpatialPrecision,
    VerificationStatus,
    normalize_utc,
)


def source(source_id="wire-a", url="https://example.org/report"):
    return SourceReference(
        source_id=source_id,
        publisher="Example Publisher",
        url=url,
        retrieved_at=datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc),
        license_or_terms="Public reporting terms",
        source_kind="news",
    )


def event(**changes):
    payload = {
        "event_id": "evt-2026-001",
        "title": "Regional infrastructure update",
        "category": "public_notice",
        "place": {"label": "Example City", "precision": "city",
                  "latitude": 39.1, "longitude": -84.5},
        "summary": "A public notice was published by the source.",
        "ingested_at": datetime(2026, 12, 28, 10, 5, tzinfo=timezone.utc),
        "sources": [source()],
    }
    payload.update(changes)
    return IntelligenceEvent.model_validate(payload)


def test_event_requires_at_least_one_source_and_preserves_verification_state():
    with pytest.raises(ValidationError):
        event(sources=[])
    item = event()
    assert item.verification_status is VerificationStatus.UNREVIEWED
    assert item.sources[0].publisher == "Example Publisher"


@pytest.mark.parametrize("place", [
    {"label": "Example country", "precision": "country",
     "latitude": 39.1, "longitude": -84.5},
    {"label": "Example region", "precision": "region",
     "latitude": 39.1, "longitude": -84.5},
    {"label": "Example city", "precision": "city", "latitude": 91, "longitude": 0},
    {"label": "Example city", "precision": "city", "latitude": 39, "longitude": None},
])
def test_place_rejects_precision_or_coordinate_mismatch(place):
    with pytest.raises(ValidationError):
        PlaceReference.model_validate(place)


def test_place_accepts_coarse_label_without_coordinates():
    place = PlaceReference(label="Example country", precision=SpatialPrecision.COUNTRY)
    assert place.latitude is None and place.longitude is None


@pytest.mark.parametrize("url", [
    "file:///etc/passwd",
    "javascript:alert(1)",
    "https://user:password@example.org/private",
    "/relative/path",
])
def test_source_rejects_non_http_or_credential_bearing_urls(url):
    with pytest.raises(ValidationError):
        source(url=url)


def test_corroboration_requires_two_distinct_sources():
    with pytest.raises(ValidationError):
        event(verification_status="corroborated")
    item = event(verification_status="corroborated",
                 sources=[source(), source("wire-b", "https://example.net/notice")])
    assert len(item.sources) == 2


def test_confidence_requires_explanation_and_is_bounded():
    with pytest.raises(ValidationError):
        event(confidence=0.8)
    with pytest.raises(ValidationError):
        event(confidence=1.2, confidence_method="test rubric")
    item = event(confidence=0.7, confidence_method="two-source agreement rubric v1")
    assert item.confidence == 0.7


def test_timestamps_must_be_timezone_aware():
    with pytest.raises(ValidationError):
        event(ingested_at=datetime(2026, 12, 28, 10, 5))


def test_utc_normalization_does_not_guess_timezone():
    stamp = datetime(2026, 12, 28, 5, 0, tzinfo=timezone.utc)
    assert normalize_utc(stamp).hour == 5
    with pytest.raises(ValueError):
        normalize_utc(datetime(2026, 12, 28, 5, 0))
