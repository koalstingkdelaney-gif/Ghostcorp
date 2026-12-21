"""Local socket/TLS tests; no external sites are contacted."""
import http.server
import shutil
import socket
import ssl
import subprocess
import threading

import pytest

from app import audit_site


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/redirect':
            self.send_response(302)
            self.send_header('Location', 'http://127.0.0.1/private')
            self.end_headers()
            return
        body = ('host=' + self.headers.get('Host', '')).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def local_server():
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join()


def pin_local_for_test(monkeypatch):
    original_resolve = socket.getaddrinfo
    original_connect = socket.create_connection
    looked_up = []
    connected = []

    def resolver(host, port, *args, **kwargs):
        if host in {'example.test', 'other.test'}:
            looked_up.append(host)
            # A hypothetical second DNS resolution would return loopback.
            ip = '93.184.216.34' if len(looked_up) == 1 else '127.0.0.1'
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (ip, port))]
        return original_resolve(host, port, *args, **kwargs)

    def connect(address, timeout=None, *args, **kwargs):
        connected.append(address)
        # Test-only network translation after observing the validated numeric IP.
        return original_connect(('127.0.0.1', address[1]), timeout, *args, **kwargs)

    monkeypatch.setattr(socket, 'getaddrinfo', resolver)
    monkeypatch.setattr(socket, 'create_connection', connect)
    return looked_up, connected


def test_pins_dns_and_ignores_proxy_environment(local_server, monkeypatch):
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:1')
    looked_up, connected = pin_local_for_test(monkeypatch)
    port = local_server.server_port
    status, _, body = audit_site.fetch_public(f'http://example.test:{port}/')
    assert status == 200 and body == f'host=example.test:{port}'.encode()
    assert looked_up == ['example.test']
    assert connected == [('93.184.216.34', port)]


def test_redirect_revalidates_destination_before_connect(local_server, monkeypatch):
    looked_up, connected = pin_local_for_test(monkeypatch)
    with pytest.raises(audit_site.UnsafeURL):
        audit_site.fetch_public(f'http://example.test:{local_server.server_port}/redirect')
    assert looked_up == ['example.test']
    assert len(connected) == 1


@pytest.mark.parametrize('url', [
    'http://127.0.0.1/', 'http://169.254.169.254/', 'http://[::1]/',
    'http://[64:ff9b::a00:1]/',
    'http://user:password@example.org/', 'http://example.org:0/', 'file:///etc/passwd',
    'http://example.org/\r\nInjected: yes',
])
def test_invalid_or_private_urls_are_refused(url):
    with pytest.raises(audit_site.UnsafeURL):
        audit_site.validate_public_url(url)


def test_mixed_public_private_dns_is_refused(monkeypatch):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **kw: [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', ('93.184.216.34', 443)),
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', ('10.0.0.1', 443)),
    ])
    with pytest.raises(audit_site.UnsafeURL):
        audit_site.validate_public_url('https://example.test/')


def test_https_verifies_original_hostname(local_server, monkeypatch, tmp_path):
    if not shutil.which('openssl'):
        pytest.skip('openssl required to generate a local test certificate')
    cert, key = tmp_path / 'cert.pem', tmp_path / 'key.pem'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                    '-keyout', str(key), '-out', str(cert), '-days', '1',
                    '-subj', '/CN=example.test', '-addext', 'subjectAltName=DNS:example.test'],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(str(cert), str(key))
    local_server.socket = server_context.wrap_socket(local_server.socket, server_side=True)
    default_context = ssl.create_default_context
    def trusted_context():
        context = default_context()
        context.load_verify_locations(cafile=str(cert))
        return context
    monkeypatch.setattr(audit_site.ssl, 'create_default_context', trusted_context)
    looked_up, connected = pin_local_for_test(monkeypatch)
    status, _, body = audit_site.fetch_public(f'https://example.test:{local_server.server_port}/')
    assert status == 200 and b'host=example.test' in body
    assert connected[0][0] == '93.184.216.34'
    looked_up.clear()
    with pytest.raises(ssl.SSLCertVerificationError):
        audit_site.fetch_public(f'https://other.test:{local_server.server_port}/')


@pytest.mark.parametrize("status, expected", [
    (404, True),   # robots.txt unavailable: RFC 9309 permits access
    (503, False),  # robots.txt unreachable: complete disallow
    (200, True),   # successful empty robots.txt
])
def test_robots_status_policy(monkeypatch, status, expected):
    monkeypatch.setattr(audit_site, "fetch_public", lambda url: (status, {}, b""))
    assert audit_site.robots_allows("https://example.test/public") is expected


def test_robots_network_failure_fails_closed(monkeypatch):
    def fail(url):
        raise OSError("temporary DNS failure")
    monkeypatch.setattr(audit_site, "fetch_public", fail)
    assert audit_site.robots_allows("https://example.test/public") is False


def test_robots_disallow_is_applied_case_insensitively_to_agent(monkeypatch):
    body = b"User-agent: ghostcorpagencyaudit\\nDisallow: /private\\n"
    monkeypatch.setattr(audit_site, "fetch_public", lambda url: (200, {}, body))
    assert audit_site.robots_allows("https://example.test/private/report") is False
    assert audit_site.robots_allows("https://example.test/public") is True
