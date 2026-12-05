"""Opt-in presence heartbeat for an approved contributor node. No workloads."""
import logging
import os
import re
import signal
import ssl
import stat
import threading
from urllib.parse import urlsplit

import httpx

LOG = logging.getLogger('ghostcorp.node')
STOP = threading.Event()
HEARTBEAT_PATH = '/api/platform/compute/heartbeat'


def coordinator_origin(value, allow_loopback_http=False):
    try:
        parts = urlsplit(value)
        port = parts.port
        local = parts.hostname in {'127.0.0.1', '::1'}
        if (not parts.hostname or parts.username is not None or parts.password is not None
                or parts.path not in ('', '/') or parts.query or parts.fragment
                or (port is not None and not 1 <= port <= 65535)
                or any(ord(c) < 33 or ord(c) == 127 for c in value)
                or not (parts.scheme == 'https' or (parts.scheme == 'http' and local and allow_loopback_http))):
            raise ValueError('invalid coordinator origin')
        return value.rstrip('/')
    except ValueError as exc:
        raise ValueError('coordinator must be an HTTPS origin without credentials or paths') from exc


def read_token(path):
    """Read an owner-only regular file; never print or send its path or contents."""
    if not path or not hasattr(os, 'O_NOFOLLOW'):
        raise ValueError('private token file is required on a supported system')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError('token file must be a regular file owned by this user and private')
        value = os.read(fd, 257)
        if len(value) > 256:
            raise ValueError('token file is too large')
        token = value.decode('ascii').strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', token):
            raise ValueError('invalid token format')
        return token
    finally:
        os.close(fd)


def heartbeat(origin, token, transport=None):
    try:
        with httpx.Client(timeout=httpx.Timeout(10.0), follow_redirects=False, trust_env=False,
                          verify=ssl.create_default_context(), transport=transport) as client:
            response = client.post(origin + HEARTBEAT_PATH,
                                   headers={'Authorization': 'Bearer ' + token},
                                   json={'cpu_percent': None, 'ram_used_mb': None, 'paused': False})
        if response.status_code == 200:
            return 'ok'
        if response.status_code in (401, 403):
            return 'revoked_or_unauthorized'
        return 'unavailable'
    except httpx.HTTPError:
        return 'unavailable'


def _stop(_signum, _frame):
    STOP.set()


def main():
    if os.environ.get('GHOSTCORP_NODE_ENABLED', '0').strip().lower() not in {'1', 'true', 'yes', 'on'}:
        print('Node presence disabled.')
        return 0
    try:
        origin = coordinator_origin(os.environ.get('GHOSTCORP_NODE_COORDINATOR', ''),
                                    os.environ.get('GHOSTCORP_NODE_ALLOW_LOOPBACK_HTTP') == '1')
        token = read_token(os.environ.get('GHOSTCORP_NODE_TOKEN_FILE', ''))
    except (ValueError, OSError, UnicodeError):
        print('Node configuration invalid; see docs/DEVICE-MESH.md.')
        return 2
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    delay = 60
    while not STOP.is_set():
        outcome = heartbeat(origin, token)
        if outcome == 'revoked_or_unauthorized':
            LOG.warning('Node credential rejected; stopping.')
            return 1
        if outcome == 'unavailable':
            LOG.warning('Coordinator unavailable; waiting before retry.')
            delay = min(delay * 2, 900)
        else:
            delay = 60
        STOP.wait(delay)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
