"""Fetch and extract only explicitly allowlisted public status pages.

Connections are pinned to validated public DNS addresses. Redirects, private
addresses, credentials, and oversized responses are rejected.
"""
import http.client
import ipaddress
import json
import re
import socket
import ssl
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

MAX_RESPONSE_BYTES = 1_000_000
TIMEOUT_SECONDS = 8


class _ListItems(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.depth = 0
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in {"script", "style"}:
            self.skip_depth += 1
        if tag == "li":
            if self.depth == 0:
                self.parts = []
            self.depth += 1

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"script", "style"} and self.skip_depth:
            self.skip_depth -= 1
        if tag == "li" and self.depth:
            self.depth -= 1
            if self.depth == 0:
                text = re.sub(r"\s+", " ", " ".join(self.parts)).strip()
                if text:
                    self.items.append(text[:2000])

    def handle_data(self, data):
        if self.depth and not self.skip_depth and data:
            self.parts.append(data)


def load_source(source_id, registry_path=None):
    path = Path(registry_path) if registry_path else Path(__file__).resolve().parents[1] / "config" / "community_mesh_sources.json"
    registry = json.loads(path.read_text(encoding="utf-8"))
    for source in registry.get("sources", []):
        if source.get("id") == source_id:
            return source
    raise ValueError("source_id is not in the curated allowlist")


def _resolve_public_addresses(host):
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("allowlisted host could not be resolved") from exc
    addresses = sorted({record[4][0] for record in records})
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("source host resolved to a non-public address")
    return addresses


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, 443, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def fetch_allowlisted_status_page(source_id, registry_path=None):
    source = load_source(source_id, registry_path)
    if source.get("format") != "public_html_status_history":
        raise ValueError("source is not an approved HTML status-history source")
    parsed = urlparse(source.get("source_url", ""))
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("source must be an HTTPS URL without embedded credentials")
    if parsed.port not in (None, 443):
        raise ValueError("non-standard ports are not allowed")
    addresses = _resolve_public_addresses(parsed.hostname)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    body = None
    last_error = None
    for address in addresses:
        connection = _PinnedHTTPSConnection(parsed.hostname, address)
        try:
            connection.request("GET", path, headers={
                "User-Agent": "GhostCorp-Community-Mesh-Observatory/1.0",
                "Accept": "text/html",
                "Connection": "close",
            })
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError("status page returned a non-success response; redirects are not followed")
            content_type = response.getheader("Content-Type", "").lower()
            if "text/html" not in content_type:
                raise ValueError("allowlisted status source did not return HTML")
            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise ValueError("status page exceeds the one-megabyte limit")
            break
        except (OSError, ssl.SSLError, http.client.HTTPException, ValueError) as exc:
            last_error = exc
            if isinstance(exc, ValueError):
                raise
        finally:
            connection.close()
    if body is None:
        raise ValueError("public status page could not be retrieved") from last_error
    parser = _ListItems()
    parser.feed(body.decode("utf-8", errors="replace"))
    dated = [item for item in parser.items if re.search(r"20\d{2}-\d{2}-\d{2}", item)]
    return {
        "source_id": source_id,
        "source_url": source["source_url"],
        "evidence_status": "PUBLICLY_REPORTED",
        "retrieved_items": len(dated),
        "items": dated[:100],
        "note": "Public page text only; keyword extraction is not root-cause diagnosis."
    }
