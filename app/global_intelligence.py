"""Typed, provenance-first records for the GhostCorp Global Intelligence layer.

This module intentionally provides validation only. It does not fetch sources,
persist events, publish records, or expose a public API.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SpatialPrecision(str, Enum):
    COUNTRY = "country"
    REGION = "region"
    CITY = "city"
    APPROXIMATE_AREA = "approximate_area"


class VerificationStatus(str, Enum):
    UNREVIEWED = "unreviewed"
    CORROBORATED = "corroborated"
    DISPUTED = "disputed"
    RETRACTED = "retracted"
    UNKNOWN = "unknown"


class PlaceReference(BaseModel):
    """A place label whose coordinates never imply greater precision."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=180)
    precision: SpatialPrecision
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def validate_coordinates(self):
        has_lat = self.latitude is not None
        has_lon = self.longitude is not None
        if has_lat != has_lon:
            raise ValueError("latitude and longitude must be supplied together")
        if has_lat and self.precision not in {
            SpatialPrecision.CITY, SpatialPrecision.APPROXIMATE_AREA
        }:
            raise ValueError("coordinates require city or approximate_area precision")
        return self


class SourceReference(BaseModel):
    """Attribution and provenance for one permitted public/authorized source."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{1,119}$")
    publisher: str = Field(min_length=1, max_length=180)
    url: str = Field(min_length=8, max_length=2048)
    retrieved_at: datetime
    published_at: Optional[datetime] = None
    license_or_terms: str = Field(min_length=1, max_length=240)
    source_kind: str = Field(min_length=1, max_length=40)

    @field_validator("url")
    @classmethod
    def validate_public_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("source URL must be absolute HTTP(S)")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("source URL must not contain credentials")
        if any(ord(char) < 32 for char in value):
            raise ValueError("source URL contains control characters")
        return value

    @field_validator("retrieved_at", "published_at")
    @classmethod
    def require_timezone(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a timezone")
        return value


class IntelligenceEvent(BaseModel):
    """Neutral, source-backed event summary suitable for a map/list API."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: str = "1.0"
    event_id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{1,119}$")
    title: str = Field(min_length=1, max_length=220)
    category: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,59}$")
    place: PlaceReference
    summary: str = Field(min_length=1, max_length=1600)
    event_time: Optional[datetime] = None
    ingested_at: datetime
    last_verified_at: Optional[datetime] = None
    verification_status: VerificationStatus = VerificationStatus.UNREVIEWED
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    confidence_method: Optional[str] = Field(default=None, max_length=240)
    sources: list[SourceReference] = Field(min_length=1, max_length=20)
    related_event_ids: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("event_time", "ingested_at", "last_verified_at")
    @classmethod
    def require_timezone(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a timezone")
        return value

    @model_validator(mode="after")
    def validate_evidence_and_confidence(self):
        source_ids = [source.source_id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("source IDs must be unique within an event")
        if self.confidence is not None and not self.confidence_method:
            raise ValueError("confidence requires an explanation/method")
        if self.verification_status == VerificationStatus.CORROBORATED and len(self.sources) < 2:
            raise ValueError("corroborated events require at least two source records")
        return self


def normalize_utc(value: datetime) -> datetime:
    """Return a timezone-aware UTC timestamp without inventing missing timezones."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must include a timezone")
    return value.astimezone(timezone.utc)
