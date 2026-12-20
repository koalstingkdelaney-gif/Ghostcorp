"""Consent-aware public-business prospect ingestion.

The OpenStreetMap adapter reads only structured OSM business tags through a
fixed Overpass endpoint. It does not crawl business websites or submit forms.
All collected records remain owner-review leads; public contact details are
not treated as consent to send marketing.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from .scoring import score_lead

OVERPASS_URL = "https://overpass.private.coffee/api/interpreter"
OVERPASS_USER_AGENT = "GhostCorp-ProspectResearch/1.0 (+https://ghostcorpnet.com)"
MAX_OVERPASS_BYTES = 2 * 1024 * 1024
MAX_OVERPASS_ELEMENTS = 50
OVERPASS_MIN_INTERVAL_SECONDS = 15 * 60
_OVERPASS_LOCK = threading.Lock()
_LAST_OVERPASS_QUERY_AT: float | None = None


class DiscoveryRecordError(ValueError):
    """A provider result is missing trustworthy provenance or is malformed."""


def _validate_public_url(value: str, field: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise DiscoveryRecordError(f"{field} must be an absolute HTTP(S) URL")
    if parsed.username or parsed.password:
        raise DiscoveryRecordError(f"{field} must not contain credentials")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise DiscoveryRecordError(f"{field} must identify a public host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise DiscoveryRecordError(f"{field} must identify a public host")
    return value[:2048]


def normalize_result(item: dict, provider: str) -> dict:
    if not provider or not provider.strip():
        raise DiscoveryRecordError("provider name is required")
    name = str(item.get("name") or "").strip()
    email = str(item.get("email") or "").strip().lower()
    source_url = str(item.get("source_url") or "").strip()
    if not name:
        raise DiscoveryRecordError("business name is required")
    _validate_public_url(source_url, "source_url")
    if email and ("@" not in email or email.startswith("@") or email.endswith("@") or len(email) > 320):
        raise DiscoveryRecordError("email is not a usable public business address")
    contact_url = str(item.get("contact_url") or "").strip()
    if contact_url:
        _validate_public_url(contact_url, "contact_url")
    phone = str(item.get("public_phone") or "").strip()
    if len(phone) > 60 or (phone and not re.fullmatch(r"[+()0-9 .xX-]{7,60}", phone)):
        raise DiscoveryRecordError("public_phone contains unsupported characters")
    permission = str(item.get("contact_permission") or "not_recorded")
    if permission not in {"not_recorded", "explicit_opt_in", "opted_out"}:
        raise DiscoveryRecordError("contact_permission is not a supported state")
    city = str(item.get("city") or "").strip()[:120]
    vertical = str(item.get("vertical") or "").strip()[:120]
    website_host = urlparse(contact_url).hostname or ""
    key_material = "|".join((name.casefold(), city.casefold(), website_host.casefold()))
    prospect_key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
    channel = "email" if email else "phone" if phone else "web" if contact_url else "none"
    return {
        "name": name[:200],
        "email": email,
        "public_phone": phone,
        "contact_url": contact_url,
        "contact_channel": channel,
        "contact_permission": permission,
        "prospect_key": prospect_key,
        "city": city,
        "vertical": vertical,
        "service": str(item.get("service") or "").strip()[:120],
        "source_url": source_url,
        "source": f"discovery:{provider.strip()[:80]}",
        "source_collected_at": str(item.get("source_collected_at") or datetime.now(timezone.utc).isoformat())[:40],
        "evidence": item.get("evidence", []) if isinstance(item.get("evidence", []), list) else [],
    }


def ingest_results(store, results: list[dict], provider: str) -> dict:
    """Validate and import provider results; dedup/suppression rules stay in Store."""
    if len(results) > 100:
        raise DiscoveryRecordError("maximum 100 records per import")
    counts = {"added": 0, "duplicate": 0, "suppressed": 0, "rejected": 0}
    errors = []
    for index, item in enumerate(results):
        try:
            normalized = normalize_result(item, provider)
            score, reasons = score_lead(normalized)
            normalized["score"], normalized["score_reasons"] = score, reasons
            outcome = store.add_lead(normalized)
            counts[outcome] = counts.get(outcome, 0) + 1
        except (DiscoveryRecordError, TypeError, AttributeError) as exc:
            counts["rejected"] += 1
            errors.append({"index": index, "reason": str(exc)})
    store.log("discovery", "provider_import", f"provider={provider}; counts={counts}")
    return {"provider": provider, "counts": counts, "errors": errors}


def build_overpass_query(city: str, state: str, limit: int = MAX_OVERPASS_ELEMENTS) -> str:
    city, state = city.strip(), state.strip()
    if not re.fullmatch(r"[A-Za-z .'-]{2,80}", city):
        raise DiscoveryRecordError("city must contain only ordinary place-name characters")
    if not re.fullmatch(r"[A-Za-z .'-]{2,80}", state):
        raise DiscoveryRecordError("state must be a full state name")
    if type(limit) is not int or not 1 <= limit <= MAX_OVERPASS_ELEMENTS:
        raise DiscoveryRecordError(f"limit must be between 1 and {MAX_OVERPASS_ELEMENTS}")
    city_q = city.replace("\\", "\\\\").replace('"', '\\"')
    state_q = state.replace("\\", "\\\\").replace('"', '\\"')
    return f'''[out:json][timeout:20];
area["name"="{state_q}"]["admin_level"="4"]->.state;
area["name"="{city_q}"]["boundary"="administrative"](area.state)->.city;
(
  nwr["name"]["shop"](area.city);
  nwr["name"]["office"](area.city);
  nwr["name"]["craft"](area.city);
  nwr["name"]["amenity"~"restaurant|cafe|fast_food|bar|pub|theatre|cinema|car_repair|car_rental|fuel"](area.city);
  nwr["name"]["tourism"~"hotel|guest_house|attraction|museum"](area.city);
);
out center tags {limit};'''


def fetch_openstreetmap_businesses(
    city: str,
    state: str = "Indiana",
    limit: int = MAX_OVERPASS_ELEMENTS,
    *,
    transport=None,
) -> dict:
    """Fetch one small OSM business extract, with conservative shared-service use."""
    global _LAST_OVERPASS_QUERY_AT
    query = build_overpass_query(city, state, limit)
    with _OVERPASS_LOCK:
        now = time.monotonic()
        if (_LAST_OVERPASS_QUERY_AT is not None
                and now - _LAST_OVERPASS_QUERY_AT < OVERPASS_MIN_INTERVAL_SECONDS):
            raise DiscoveryRecordError("OpenStreetMap discovery is rate-limited to one query every 15 minutes per worker")
        _LAST_OVERPASS_QUERY_AT = now
    try:
        with httpx.Client(
            timeout=httpx.Timeout(25),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        ) as client:
            with client.stream(
                "POST",
                OVERPASS_URL,
                data={"data": query},
                headers={
                    "User-Agent": OVERPASS_USER_AGENT,
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                },
            ) as response:
                if response.status_code == 429 or response.status_code >= 500:
                    raise DiscoveryRecordError("OpenStreetMap provider is busy; retry later")
                if not 200 <= response.status_code < 300:
                    raise DiscoveryRecordError("OpenStreetMap provider rejected the query")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    if len(raw) + len(chunk) > MAX_OVERPASS_BYTES:
                        raise DiscoveryRecordError("OpenStreetMap response exceeded the size limit")
                    raw.extend(chunk)
        payload = json.loads(raw)
    except DiscoveryRecordError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise DiscoveryRecordError("OpenStreetMap provider request or response failed") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        raise DiscoveryRecordError("OpenStreetMap returned an invalid data structure")
    elements = payload["elements"][:limit]
    results = []
    for element in elements:
        tags = element.get("tags") if isinstance(element, dict) else None
        if not isinstance(tags, dict) or not tags.get("name"):
            continue
        osm_type = str(element.get("type") or "")
        osm_id = element.get("id")
        if osm_type not in {"node", "way", "relation"} or type(osm_id) is not int:
            continue
        website = tags.get("contact:website") or tags.get("website") or ""
        if website and not urlparse(website).scheme:
            website = "https://" + website
        category = next((tags.get(k) for k in ("shop", "office", "craft", "amenity", "tourism") if tags.get(k)), "business")
        results.append({
            "name": tags.get("name", ""),
            "email": tags.get("contact:email") or tags.get("email") or "",
            "public_phone": tags.get("contact:phone") or tags.get("phone") or "",
            "contact_url": website,
            "city": city.strip(),
            "vertical": str(category)[:120],
            "source_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
            "contact_permission": "not_recorded",
            "evidence": [{
                "provider": "OpenStreetMap",
                "osm_type": osm_type,
                "osm_id": osm_id,
                "osm_base": (payload.get("osm3s") or {}).get("timestamp_osm_base", ""),
                "license": "ODbL 1.0",
            }],
        })
    return {
        "provider": "openstreetmap-overpass",
        "city": city.strip(),
        "state": state.strip(),
        "osm_base": (payload.get("osm3s") or {}).get("timestamp_osm_base", ""),
        "attribution": "© OpenStreetMap contributors, ODbL 1.0",
        "results": results,
    }
