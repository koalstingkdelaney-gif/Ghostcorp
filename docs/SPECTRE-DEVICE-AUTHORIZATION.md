# Spectre native device authorization foundation

This change adds the persistence and credential primitives for a native-device
authorization flow. It is intentionally not wired to public API routes yet.

## Flow contract

1. The native app requests a short-lived device code and displays a user code.
2. The owner signs into the existing GitHub OAuth website session.
3. An owner-only website action approves the user code.
4. The app polls using its device code and receives a random per-install token.
5. The backend stores only a SHA-256 hash of that token. The token is scoped to
   `spectre:device`, not federation-admin.
6. The owner can revoke the device credential; subsequent authentication fails.

## Implemented in this PR

- SQLite schema for one-time device codes and per-install credentials.
- Ten-minute device-code expiry.
- One-time approval and consumption.
- Atomic poll transaction to prevent two concurrent polls consuming the same
  approval.
- Hashed device tokens at rest.
- Explicit revocation and last-seen tracking.
- Tests for approval, denial, expiry, consumption, and revocation.

## Not yet implemented

- FastAPI routes and owner-session approval UI.
- Polling rate limits and abuse throttles at the HTTP boundary.
- Native Android enrollment UI and Android Keystore storage.
- Token rotation/refresh and owner device-management screen.
- API scope enforcement on individual endpoints.
- End-to-end integration tests against the deployed API.

Do not ship or enable native app authentication based on this module alone.
Until the HTTP and Android layers are completed and tested, Spectre remains
unauthenticated to GhostCorp services. Never put the federation admin token
inside the APK.
