# GhostCorp Universal Forge — Milestone 1

**Status:** implementation branch; not merged or production-deployed.

## Five deliverables

1. **GitHub discovery:** owner-only `POST /api/forge/discover?query=...` searches public GitHub repository metadata. It is metadata-only, bounded to 20 results, and subject to GitHub's public API rate limits.
2. **License/security evaluator:** records SPDX metadata, archive/disabled state, last-push age and review flags. This is preliminary triage, not legal advice, dependency scanning, malware analysis, or a security certification. License compatibility still needs human review.
3. **Capability registry:** owner-only records connect a named capability and evidence description to a discovered repository.
4. **Isolated build/test engine:** build requests begin as `AWAITING_OWNER_APPROVAL`. After approval, source is cloned without submodules and fixed Python/Node test commands run in a preinstalled Docker image with no network, read-only source mount, read-only root, dropped capabilities, no-new-privileges, CPU/memory/PID limits, and a timeout. Docker images are never pulled automatically. This is defense in depth, not a perfect sandbox; use disposable hosts and review source before approval.
5. **Owner dashboard:** `GET /api/forge/ui` serves a small owner-only browser dashboard; `GET /api/forge/dashboard` and `GET /api/forge/status` expose bounded repository, capability and build summaries behind the existing owner gate.

## API

All routes use the existing `require_federation_admin` owner gate and global pause switch for mutations. The existing `FEDERATION_ADMIN_TOKEN` or owner OAuth session is required. No credentials belong in Git.

- `GET /api/forge/status`
- `GET /api/forge/dashboard?limit=25`
- `POST /api/forge/discover?query=vector+database&limit=10`
- `POST /api/forge/capabilities` JSON: `{"repository_full_name":"owner/repo","capability":"vector-search","description":"Evidence and intended GhostCorp use"}`
- `POST /api/forge/builds` JSON: `{"repository_full_name":"owner/repo","profile":"python"}`
- `POST /api/forge/builds/{id}/approve`

## Environment and operations

- Reuses the configured GhostCorp SQLite database path; no new database service is required.
- Install Git and Docker on the worker host. Build and preload the locally maintained `ghostcorp-forge-python:3.12` and/or `ghostcorp-forge-node:22` worker images manually. They must contain the relevant test runner and approved dependency cache; the service uses `--pull=never` and will not install packages or fetch dependencies during a build.
- Optional `GHOSTCORP_FORGE_WORKSPACES` sets the temporary clone workspace; default is `/tmp/ghostcorp-forge`.
- Add `httpx` (already a project dependency).
- Do not expose build approval to untrusted users. Do not mount secrets or production data into the Docker container.
- This PR does not connect a production dashboard UI, run an always-on worker, provision hosting, or deploy the backend.

## Verification

Unit tests cover metadata triage, capability persistence, and approval gating. CI must execute them before merge. The external GitHub search and Docker execution paths require separately configured runtime verification.
