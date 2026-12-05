"""Default-off, short-lived scheduler trigger; never collects data locally."""
import os
import ssl

import httpx

from scripts.compute_presence import coordinator_origin, read_token


def trigger(origin, token, transport=None):
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0), verify=ssl.create_default_context(),
                          trust_env=False, follow_redirects=False, transport=transport) as client:
            response = client.post(origin + '/api/v1/collection/tick',
                                   headers={'Authorization': 'Bearer ' + token})
        if response.status_code == 200:
            return 0
        if response.status_code == 429:
            return 0  # coordinator is already receiving frequent ticks
        return 1
    except httpx.HTTPError:
        return 1


def main():
    if os.environ.get('GHOSTCORP_TRIGGER_ENABLED', '0').strip().lower() not in {'1', 'true', 'yes', 'on'}:
        print('Collection trigger disabled.')
        return 0
    try:
        origin = coordinator_origin(os.environ.get('GHOSTCORP_NODE_COORDINATOR', ''),
                                    os.environ.get('GHOSTCORP_NODE_ALLOW_LOOPBACK_HTTP') == '1')
        token = read_token(os.environ.get('GHOSTCORP_NODE_TOKEN_FILE', ''))
    except (ValueError, OSError, UnicodeError):
        print('Trigger configuration invalid; see docs/SCHEDULED-TRIGGERS.md.')
        return 2
    result = trigger(origin, token)
    print('Collection trigger completed.' if result == 0 else 'Collection trigger failed.')
    return result


if __name__ == '__main__':
    raise SystemExit(main())
