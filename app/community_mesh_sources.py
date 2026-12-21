"""Fetch and extract only explicitly allowlisted public status pages.

No device discovery, network probing, or authenticated access is performed.
"""
import ipaddress
import json
import re
import socket
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_RESPONSE_BYTES = 1_000_000
TIMEOUT_SECONDS = 8


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("redirects are not allowed for allowlisted sources")


class _ListItems(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "li":
            if self.depth == 0:
                self.parts = []
            self.depth += 1

    def handle_endtag(self, tag):
        if tag.lower() == "li" and self.depth:
            self.depth -= 1
            if self.depth == 0:
                text = re.sub(r"\\s+", " ", " ".join(self.parts)).strip()
                if text:
                    self.items.append(text[:2000])

    def handle_data(self, data):
        if self.depth and data:
            self.parts.append(data)


def _public_https_url(value):
    parsed = urlparse(value or "")
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("source must be an HTTPS URL without embedded credentials")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise ValueError("allowlisted host could not be resolved") from exc
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("source host resolved to a non-public address")
    return parsed


def load_source(source_id, registry_path=None):
    path = Path(registry_path) if registry_path else Path(__file__).resolve().parents[1] / "config" / "community_mesh_sources.json"
    registry = json.loads(path.read_text(encoding="utf-8"))
    for source in registry.get("sources", []):
        if source.get("id") == source_id:
            return source
    raise ValueError("source_id is not in the curated allowlist")


def fetch_allowlisted_status_page(source_id, registry_path=None):
    source = load_source(source_id, registry_path)
    if source.get("format") != "public_html_status_history":
        raise ValueError("source is not an approved HTML status-history source")
    parsed = _public_https_url(source["source_url"])
    request = Request(
        source["source_url"],
        headers={"User-Agent": "GhostCorp-Community-Mesh-Observatory/1.0", "Accept": "text/html"},
        method="GET",
    )
    opener = build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise ValueError("status page returned a non-success response")
            final = urlparse(response.geturl())
            if final.scheme != "https" or final.hostname != parsed.hostname:
                raise ValueError("response origin changed")
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise ValueError("public status page could not be retrieved") from exc
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("status page exceeds the one-megabyte limit")
    parser = _ListItems()
    parser.feed(body.decode("utf-8", errors="replace"))
    dated = [item for item in parser.items if re.search(r"20\\d{2}-\\d{2}-\\d{2}", item)]
    return {
        "source_id": source_id,
        "source_url": source["source_url"],
        "evidence_status": "PUBLICLY_REPORTED",
        "retrieved_items": len(dated),
        "items": dated[:100],
        "note": "Public page text only; keyword extraction is not root-cause diagnosis."
    }
