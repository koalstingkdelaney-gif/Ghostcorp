"""Read-only parser for operator-published community mesh RSS/Atom feeds.
Parses caller-supplied bytes only: no network requests or device probing.
"""
import hashlib
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

MAX_FEED_BYTES = 1_000_000
MAX_ITEMS = 200
MAX_TEXT_CHARS = 2_000
INCIDENT_TERMS = {
    "outage": ("outage", "offline", "unavailable", "down", "disconnected"),
    "wireless_quality": ("packet loss", "interference", "signal", "link quality", "weather"),
    "capacity": ("congestion", "overloaded", "capacity", "bandwidth", "saturated"),
    "power": ("power", "battery", "electricity", "ups"),
    "routing": ("routing", "route", "dns", "gateway", "flapping"),
    "security": ("security", "vulnerability", "firmware", "credential", "exposed"),
}

class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip_depth = 0
    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style"}:
            self._skip_depth += 1
    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style"} and self._skip_depth:
            self._skip_depth -= 1
    def handle_data(self, data):
        if data and not self._skip_depth and len(" ".join(self.parts)) < MAX_TEXT_CHARS:
            self.parts.append(data)

def _plain_text(value):
    parser = _TextExtractor()
    try:
        parser.feed(value or "")
        text = " ".join(parser.parts)
    except Exception:
        text = value or ""
    return re.sub(r"\\s+", " ", text).strip()[:MAX_TEXT_CHARS]

def _local_name(tag):
    return tag.rsplit("}", 1)[-1].lower()

def _child_text(element, names):
    for child in element.iter():
        if _local_name(child.tag) in names and child.text:
            return child.text.strip()
    return ""

def _timestamp(value, fallback):
    if not value:
        return fallback
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc).isoformat()
        except (TypeError, ValueError, OverflowError):
            return fallback

def _categories(text):
    lowered = text.lower()
    return sorted(category for category, terms in INCIDENT_TERMS.items()
                  if any(term in lowered for term in terms))

def parse_public_feed(xml_bytes, *, source_url, retrieved_at=None):
    """Parse RSS 2.0 or Atom bytes into sanitized, provenance-tagged entries."""
    if not isinstance(xml_bytes, (bytes, bytearray)) or not xml_bytes:
        raise ValueError("feed must be non-empty bytes")
    if len(xml_bytes) > MAX_FEED_BYTES:
        raise ValueError("feed exceeds the one-megabyte limit")
    parsed_url = urlparse(source_url or "")
    if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username or parsed_url.password:
        raise ValueError("source_url must be an HTTPS URL without embedded credentials")
    retrieved = retrieved_at or datetime.now(timezone.utc).isoformat()
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError("feed XML is invalid") from exc
    entries = [node for node in root.iter() if _local_name(node.tag) in {"item", "entry"}]
    results = []
    seen = set()
    for entry in entries[:MAX_ITEMS]:
        title = _plain_text(_child_text(entry, {"title"}))
        summary = _plain_text(_child_text(entry, {"description", "summary", "content"}))
        link = ""
        for child in entry.iter():
            if _local_name(child.tag) == "link":
                link = child.attrib.get("href", "") or (child.text or "").strip()
                if link:
                    break
        if link:
            target = urlparse(link)
            if target.scheme != "https" or not target.hostname or target.username or target.password:
                link = ""
        if not title and not summary:
            continue
        published = _child_text(entry, {"pubdate", "published", "updated", "date"})
        identity = link or title + "|" + summary
        fingerprint = hashlib.sha256((source_url + "|" + identity).encode("utf-8")).hexdigest()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        results.append({
            "id": fingerprint, "title": title[:240], "summary": summary,
            "url": link, "source_url": source_url, "retrieved_at": retrieved,
            "published_at": _timestamp(published, retrieved),
            "evidence_status": "PUBLICLY_REPORTED",
            "categories": _categories((title + " " + summary).strip()),
        })
    return results