"""Bounded website audit with connection-time DNS pinning.

Only public addresses are allowed. Each redirect is re-resolved and checked,
then the socket connects to the validated numeric IP. HTTPS verifies the
original hostname. The transport intentionally ignores environment proxies.
Network-level egress controls remain necessary as defense in depth.
"""
import http.client
import ipaddress
import re
import socket
import ssl
import time
from urllib.parse import urljoin, urlparse

UA = "GhostCorpAgencyAudit/0.1 (+https://koalstingkdelaney-gif.github.io/kestrelattice/)"
MAX_BYTES = 512_000
TIMEOUT_S = 8
MAX_REDIRECTS = 3


class UnsafeURL(Exception):
    pass


def _checked_destination(url: str):
    if not isinstance(url, str) or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise UnsafeURL("URL contains invalid characters")
    try:
        parsed = urlparse(url)
        host = parsed.hostname
        port = parsed.port if parsed.port is not None else (443 if parsed.scheme == "https" else 80)
        if (parsed.scheme not in ("http", "https") or not host or parsed.username is not None
                or parsed.password is not None or not 1 <= port <= 65535):
            raise UnsafeURL("URL must use HTTP(S) with a valid host and no credentials")
        # HTTP Host and TLS SNI use the validated ASCII name, not a resolved IP.
        host = host.encode("idna").decode("ascii")
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (ValueError, UnicodeError, OSError) as exc:
        raise UnsafeURL("URL or DNS resolution is invalid") from exc
    addresses = []
    for info in infos:
        try:
            address = ipaddress.ip_address(info[4][0])
        except ValueError as exc:
            raise UnsafeURL("DNS returned an invalid address") from exc
        if not address.is_global or address.is_multicast or address.is_unspecified or address.is_reserved:
            raise UnsafeURL("host resolves to a non-public IP")
        if str(address) not in addresses:
            addresses.append(str(address))
    if not addresses:
        raise UnsafeURL("DNS returned no addresses")
    return parsed, host, port, addresses[0]


def validate_public_url(url: str) -> str:
    _checked_destination(url)
    return url


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port, address):
        super().__init__(host, port, timeout=TIMEOUT_S)
        self._address = address

    def connect(self):
        # Numeric IP prevents a second hostname lookup at connection time.
        self.sock = socket.create_connection((self._address, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, address):
        super().__init__(host, port, timeout=TIMEOUT_S, context=ssl.create_default_context())
        self._address = address

    def connect(self):
        sock = socket.create_connection((self._address, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except Exception:
            sock.close()
            raise


class _Redirect(Exception):
    def __init__(self, location):
        self.location = location


def _fetch(url: str) -> tuple[int, dict, bytes]:
    parsed, host, port, address = _checked_destination(url)
    conn_cls = _PinnedHTTPSConnection if parsed.scheme == "https" else _PinnedHTTPConnection
    conn = conn_cls(host, port, address)
    target = parsed.path or "/"
    if parsed.params:
        target += ";" + parsed.params
    if parsed.query:
        target += "?" + parsed.query
    try:
        conn.request("GET", target, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        response = conn.getresponse()
        headers = dict(response.getheaders())
        if response.getheader("Content-Type") is not None:
            headers["Content-Type"] = response.getheader("Content-Type")
        if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
            raise _Redirect(response.getheader("Location"))
        return response.status, headers, response.read(MAX_BYTES + 1)[:MAX_BYTES]
    finally:
        conn.close()


def fetch_public(url: str) -> tuple[int, dict, bytes]:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        try:
            return _fetch(current)
        except _Redirect as redirect:
            current = urljoin(current, redirect.location)
    raise UnsafeURL("too many redirects")


def robots_allows(url: str) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        status, _, body = fetch_public(robots_url)
    except Exception:
        # RFC 9309 section 2.3.1.4: network/server failures mean complete
        # disallow. Do not turn a DNS, TLS, timeout, or redirect failure into
        # permission to crawl.
        return False
    if 400 <= status < 500:
        # RFC 9309 section 2.3.1.3: an unavailable (4xx) robots.txt MAY be
        # treated as allowing access.
        return True
    if not 200 <= status < 300:
        # Server errors (5xx) and unexpected/non-success responses fail closed.
        return False
    text = body.decode("utf-8", "ignore")
    path = parsed.path or "/"
    agent_block = False
    disallows = []
    for line in text.splitlines():
        line = line.strip()
        if line.lower().startswith("user-agent:"):
            token = line.split(":", 1)[1].strip().casefold()
            agent_block = token in ("*", "ghostcorpagencyaudit")
        elif agent_block and line.lower().startswith("disallow:"):
            disallows.append(line.split(":", 1)[1].strip())
    return not any(d and path.startswith(d) for d in disallows)


def audit_website(url: str) -> dict:
    """Return evidence-backed findings. Never raises for a bad site — an
    unreachable or broken site is itself a finding."""
    result = {"url": url, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "findings": [], "evidence": {}}
    try:
        validate_public_url(url)
    except UnsafeURL as e:
        result["findings"].append(f"URL refused by safety checks: {e}")
        return result
    if not robots_allows(url):
        result["findings"].append("robots.txt disallows our audit crawler — audit skipped")
        result["evidence"]["robots_blocked"] = True
        return result
    started = time.time()
    try:
        status, headers, body = fetch_public(url)
    except Exception as e:
        result["findings"].append(f"site unreachable: {type(e).__name__}: {e}")
        return result
    elapsed_ms = int((time.time() - started) * 1000)
    result["evidence"] = {"http_status": status, "response_ms": elapsed_ms,
                          "bytes": len(body), "content_type": headers.get("Content-Type", "")}
    if status != 200:
        result["findings"].append(f"homepage returns HTTP {status}, not 200")
    if urlparse(url).scheme != "https":
        result["findings"].append("site is not on HTTPS")
    html = body.decode("utf-8", "ignore")
    low = html.lower()
    if "<title" not in low or not re.search(r"<title[^>]*>\s*\S", low):
        result["findings"].append("missing or empty page <title> (SEO basics)")
    if 'name="description"' not in low:
        result["findings"].append("missing meta description (SEO basics)")
    if 'name="viewport"' not in low:
        result["findings"].append("missing mobile viewport meta — likely poor mobile usability")
    if "<h1" not in low:
        result["findings"].append("no <h1> heading on homepage")
    if not any(k in low for k in ("contact", "book", "call", "quote", "appointment")):
        result["findings"].append("no visible call to action (contact/book/call) on homepage")
    if len(body) >= MAX_BYTES:
        result["findings"].append(f"homepage is very heavy (>= {MAX_BYTES} bytes served)")
    if elapsed_ms > 3000:
        result["findings"].append(f"slow homepage response ({elapsed_ms} ms)")
    result["evidence"]["findings_count"] = len(result["findings"])
    return result
