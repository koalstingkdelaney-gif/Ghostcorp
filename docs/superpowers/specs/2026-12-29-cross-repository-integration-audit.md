# GhostCorp cross-repository integration audit

**Date:** 2026-12-29  
**Status:** READ-ONLY AUDIT — NO CLIENT OR BACKEND CODE CHANGED  
**Related design:** [Comprehensive foundation design](2026-12-29-comprehensive-foundation-design.md)

## 1. Canonical repository boundaries

- Backend/control plane: https://github.com/koalstingkdelaney-gif/Ghostcorp
- Website, WebXR/Quest client, and Android shell: https://github.com/koalstingkdelaney-gif/ghostcorpnet-site

The backend remains authoritative for owner identity, authorization, policy, task state, audit, and service-reported component status. The website and VR client are separate clients; they must not hold backend master credentials or independently invent operational status.

## 2. Current cross-repository integration findings

### Platform manifest

- Backend PR #106 proposes owner-authenticated GET /api/platform/manifest. It changes only app/main.py and reports server-side component metadata, queue state, artifact quarantine state, shared contract names, and explicit limitations.
- Website PR #70 adds a "Unified platform connectivity" panel to the existing Owner Action Center and calls /api/platform/manifest through the existing authenticated API helper.
- The website main-branch vr/action-center.html currently does not contain loadPlatformManifest or the /api/platform/manifest call.
- The backend main-branch state has not yet been changed by PR #106. Therefore the manifest is not established as available on main or in production.
- The two PRs form a cross-repository dependency pair: backend API contract and website consumer. They need coordinated review and end-to-end verification after both changes are merged and deployed.

Backend PR: https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/106  
Website PR: https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/pull/70

### Quest owner gateway

- Website PR #14 proposes replacing the current public-feed-only Quest bridge with the existing owner-authenticated API routes /api/vr/world/snapshot and /api/vr/events.
- The current website main-branch vr/world-connection.js still describes the public live-data feed bridge and says the older snapshot routes were never built.
- PR #14's branch is not the current main implementation. Its changes must be reviewed against the current backend route definitions, owner session/OAuth configuration, schema validation, no-store behavior, and current smoke tests before merge.
- Public business metrics and private owner world state must remain distinct data paths. Do not relabel public-feed counts as live agent presence.

Website PR: https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/pull/14

### GHOSTMIND owner console

- Website PR #66 proposes an owner-only idea capture and dispatch panel using the existing GHOSTMIND API.
- It uses the existing owner session and CSRF flow and describes explicit user-consented voice transcripts rather than always-on audio.
- Verify the exact backend endpoints and authorization behavior before enabling the client panel. The branch is not proof of deployed backend connectivity.

Website PR: https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/pull/66

### Android client

- Website PR #59 adds a Capacitor Android shell around the existing VR/PWA experience and a debug APK build workflow.
- It explicitly does not claim background Jarvis execution, a signed production APK, or live owner OAuth routing.
- Keep debug build, signed release, device installation, owner sign-in, and live backend connectivity as separate evidence states.

Website PR: https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/pull/59

### Atlas map

- Website PR #58 adds an interactive Leaflet/OpenStreetMap map foundation with explicit user-triggered geolocation and viewport-based public data layers.
- OSM/Nominatim/Overpass results are public geographic data and may be incomplete or stale; they are not verified ownership, security status, or proof a business is operating.
- Keep Atlas map queries isolated from private agent and customer data. Respect source attribution, rate limits, terms, and location privacy.

Website PR: https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/pull/58

## 3. Pull-request review state observed

The following website PRs were open when inspected:
- #14 Quest owner gateway integration.
- #58 Atlas map foundation.
- #59 Android client.
- #66 GHOSTMIND owner console.
- #70 platform manifest consumer.
- #71 Care Plan billing label correction.
- #72 repository identity manifest correction.

The inspected snapshots for these PRs reported mergeable=false. This is a point-in-time GitHub API value, not a diagnosis of the conflict or proof that the branch cannot be repaired. Re-fetch current base/head commits, changed files, and CI before deciding whether to update, close, or supersede any branch. Do not force-push or merge without review.

Backend PR #106 was open and reported mergeable=true at the time of inspection, but its head had no commit status records in the inspected combined-status endpoint. Treat CI as unverified until actual workflow runs are inspected.

## 4. Recommended integration sequence

1. Reconcile the Quest gateway contract (#14) with current backend routes and the current site main branch. Preserve public feed and private owner session separation.
2. Review backend manifest API (#106), then website consumer (#70). Validate schema version, owner auth, no-store behavior, no secret leakage, error states, and live API compatibility.
3. Validate GHOSTMIND endpoints and client auth before considering #66.
4. Validate Android debug build and client API contract before any signed release or device deployment.
5. Keep Atlas map as a public-data client feature with source attribution and explicit location consent.
6. For each paired backend/client feature, run backend tests, site smoke tests, contract tests, and a deployed end-to-end check. Do not mark LIVE_VERIFIED from PR merge or CI alone.

## 5. Immediate cross-repository contract gap

The current main branch website Owner Action Center does not yet consume the platform manifest. The current main branch Quest bridge is still the public-feed path. These are specific integration gaps, not evidence that the entire site or VR client is nonfunctional.

No code was changed to resolve these gaps in this audit. The correct next step is to coordinate and verify the existing paired PR work rather than create a duplicate status endpoint or new client shell.
