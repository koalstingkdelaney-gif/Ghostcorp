# GhostCorp Telemetry SDK (Python)

Use `ghostcorp_telemetry.emit` after a successful install/uninstall and around real tool execution. See ../../docs/TOOL-TELEMETRY.md for the event contract, privacy requirements, and rollout status.

Required environment:
- `GHOSTCORP_TELEMETRY_ENABLED=true` (explicit opt-in)
- `GHOSTCORP_TELEMETRY_URL=https://your-ghostcorp-api-host`
- `GHOSTCORP_TOOL_TOKEN=<scoped per-installation token>`

The SDK posts metadata-only events to `POST /api/telemetry/events`, signs the body with HMAC, uses bounded timeouts, and never blocks the primary tool operation. It returns false if disabled, unconfigured, or not acknowledged.

**Important:** The backend receiver and token-issuance endpoint are not implemented by this SDK commit. Until those are deployed, telemetry is not connected and this client will not report successful delivery. Do not ship it as a working telemetry integration yet.
