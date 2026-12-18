# GhostCorp System Hub

**Product status:** first web-first foundation submitted for review; not deployed.

## Product promise

GhostCorp System Hub is a lightweight, cross-platform system companion that users can open in a browser or install as a Progressive Web App (PWA). The browser edition provides useful diagnostics without pretending it has operating-system privileges. A future native companion may add genuine hardware and OS controls after a security review.

## Browser edition

- JavaScript execution benchmark (not a hardware stress test or universal score).
- Browser-reported logical CPU count and approximate device-memory hint when exposed.
- WebGPU capability detection.
- Browser storage quota estimate where supported.
- Online/offline state and measured round-trip latency to the GhostCorp API.
- Service-health display with clear unavailable state.
- Installable PWA with offline shell and automatic service-worker update checks.
- Optional installation enrollment and active/idle heartbeat.

## Installation telemetry

Enrollment requires an explicit user checkbox. The backend stores a random installation ID, hash of a random credential, display name, platform, app version, update channel, consent/enrollment timestamps, last-seen and last-active timestamps, reported state and revocation timestamp.

No file contents, browsing history, keystrokes, screenshots, precise location or unrelated process command lines are collected. The installation credential is shown once and stored locally by the PWA. Users can remove their own record; owner fleet views and revocation are protected by the existing owner-admin authorization.

The initial activity rule is active if the last foreground heartbeat is within 180 seconds, idle if recent heartbeat exists without a recent foreground signal, and offline after 900 seconds without a heartbeat. These windows are server-side and included in the fleet response.

## Updates

The PWA checks for a service-worker update on launch and every 30 minutes while open. New worker installation uses skip-waiting and cache versioning; the app reloads when control changes. This provides automatic web-app updates on supported browsers when the website is deployed and the app is opened.

A native desktop auto-updater is not included in this phase. Native installers require reproducible builds, code signing, release manifests, signature verification, staged rollout, rollback and explicit user update preferences. Do not ship arbitrary remote commands or privileged background control.

## Deployment prerequisites

- Deploy the FastAPI backend with durable persistent storage. Do not use ephemeral SQLite storage.
- Route the website's /api/system-hub/* requests to the backend through a same-origin authenticated proxy or configure a narrowly scoped API origin with correct CORS and cookie policy.
- Configure existing owner OAuth/admin authorization for fleet management.
- Deploy the website PWA at /system-hub/ with HTTPS.
- Run backend CI and browser smoke tests, then verify a real enrollment, heartbeat, owner inventory and revocation against the deployed environment.

## Honest capability labels

| Capability | Browser edition |
|---|---|
| Browser CPU benchmark | Available |
| Browser storage estimate | Available where supported |
| Network latency to GhostCorp API | Available when API is reachable |
| OS CPU/GPU temperature | Not available |
| GPU utilization / fan curves | Not available |
| Driver / startup app management | Not available |
| Process termination / disk cleanup | Not available |
| PWA automatic updates | Supported service-worker flow; deployment verification pending |
| Native desktop updates | Planned |

## Advice endpoint follow-up

A consent-required, stateless API for suggestions from browser-supplied connectivity, browser storage and latency observations exists locally. It does not optimize or inspect the device and the website has not been wired to it. See `docs/MESHTASTIC-AND-OPTIMIZER.md` for privacy, limitations and testing.


## Native Android owner-approved enrollment

The Spectre native client must not reuse the website's browser OAuth cookie as an app credential. The Android pairing flow uses two separate steps:

1. An authenticated owner creates a one-use pairing code with `POST /api/system-hub/pairing-codes`. The route requires the existing federation-admin dependency and respects the global pause gate. The response includes the plaintext code once and an expiry timestamp; only its SHA-256 hash is stored.
2. The owner enters that code in the Android app. The app submits explicit consent and installation metadata to `POST /api/system-hub/installations/enroll`. The backend atomically consumes the code and returns a random, installation-scoped token once.

Pairing codes expire after 60–600 seconds (default 300), cannot be reused, and are consumed in a SQLite immediate transaction to prevent concurrent double enrollment. The installation token is stored only as a hash on the server. Heartbeats and self-removal continue to require the per-install token; owner fleet inventory and revocation remain admin-only.

The enrollment endpoint does not grant owner/admin permissions and must not be used as a substitute for user authentication to business data. The Android client still needs secure local credential storage (Android Keystore), HTTPS endpoint configuration, explicit consent UI, enrollment/heartbeat/revocation tests, and deployed-backend verification before the app can be called connected. These endpoints are source code, not evidence of a deployed enrollment service.
