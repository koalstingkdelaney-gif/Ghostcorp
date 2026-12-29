# GhostCorp operational metrics

**Status:** implemented in source; CI and deployment evidence tracked separately.

## Endpoint

`GET /api/ops/metrics` is protected by the existing federation-admin dependency.
It reports a versioned, privacy-minimized snapshot of the local API process and
the existing durable task queue:

- queue totals and status counts;
- host OS and architecture;
- CPU count and one-minute load average where supported;
- physical memory size and process peak resident memory where supported;
- free/used/total capacity of the volume containing the configured database.

The response deliberately omits task payloads, task results, credentials, and
filesystem paths. It reports worker presence as `NOT_REPORTED`: a queue count
is not proof that a remote worker is alive. A later increment should add a
separate authenticated heartbeat with bounded resource declarations and
staleness semantics before reporting worker availability.

## Deployment and node portability

The endpoint is part of the existing FastAPI application and uses only Python
standard-library host measurements. It adds no dependency and does not change
the existing database schema, task protocol, or model gateway. The existing
worker installer PR #117 remains the installation path under review; it has
not yet been validated on a Raspberry Pi or other physical host.

## Verification

The focused tests validate the response schema, queue mapping, privacy
exclusions, and absence of filesystem path disclosure. CI must execute these
tests on the exact branch head. A live host measurement and authenticated
endpoint check remain separate deployment gates.
