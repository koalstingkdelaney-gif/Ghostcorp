# Spectre Driver Safety and Self-Service Workspace

## Product goal
Make Spectre the owner's primary, self-contained GhostCorp control surface for navigation, device inventory, security, project operations, communications, and safety. The app should reduce the need to switch between ChatGPT and unrelated dashboards, while being honest about external services, permissions, and unimplemented capabilities.

## Driver safety scope
- Provide a distraction-minimized driving mode with large, glanceable alerts and optional spoken announcements.
- Require setup and destination entry while parked. During a trip, avoid interactive workflows that require tapping or reading.
- Display official road closures, crash reports, construction, weather hazards, and other verified public traffic advisories with source and last-updated timestamps.
- Allow users to submit road hazards for review, clearly labeled as community reports until verified.
- Do not build real-time police-car/patrol-location tracking, patrol prediction, or alerts intended to help drivers evade law enforcement. Do not use camera recognition to identify or follow individual officers or patrol vehicles.
- Emergency-service activity may be shown only as an official public road-closure or safety incident when the source publishes it for public traffic awareness, not as a live officer-location feed.

## Friends and shared trips
- Friend location sharing is off by default and requires each participant to explicitly opt in.
- Use a visible, time-limited trip-sharing session with a clear stop-sharing control and automatic expiry.
- Share only the minimum precision needed for the chosen feature. No silent background tracking, contact scraping, or location sharing based only on another person's invitation.
- Provide per-person revocation, blocked users, and an audit/history view. Never expose a friend's location to other friends by default.

## Camera and device workflow
- Keep camera use user-initiated and visibly active.
- Identify devices from labels/model numbers and user-provided images. Present confidence and distinguish confirmed facts from guesses.
- Find documented manufacturer remote-management methods and owner-authorized enrollment routes.
- Run active security tests only against explicitly authorized devices and networks. Passive observations must not be presented as proof of compromise or ownership.
- Do not bypass authentication, guess credentials, exploit nearby third-party devices, or access private camera/microphone streams without authorization.

## Self-service app workspace
The app should progressively expose:
1. Jarvis assistant with scoped tools, project memory, task status, and approval queue.
2. Maps, navigation, public traffic advisories, and opt-in friend trips.
3. Device inventory, camera-based identification, enrollment, and authorized security assessments.
4. Security findings, remediation guidance, incident logs, and emergency pause.
5. Repository browsing, branch/diff review, CI status, build artifacts, and draft pull requests.
6. Business operations, approved agent activity, customer support, and verified revenue/payment status.
7. VR command-center access and owner-only system administration.
8. Privacy dashboard, permissions, connected services, export, deletion, and revocation.

## Trust and reliability requirements
- Server-side authorization on every private API and tenant-scoped resource.
- Least privilege, short-lived credentials, explicit consent, audit records, bounded workloads, and a global pause.
- No credentials or signing keys in the APK, source control, or ordinary model prompts.
- Free-first defaults; no paid fallback, transaction, subscription, or provider activation without explicit owner approval.
- Label each integration as implemented, partially implemented, planned, blocked, or verified deployed.
- Show data provenance, freshness, uncertainty, and offline state. Never invent a live connection or real-time feed.
- Do not claim the app can replace every external service. Identity checks, provider authorization, legal consent, Android installation approval, and physical-device actions may still require the owner.

## Acceptance criteria
- Driving mode can be started and ended safely, speaks only high-priority verified road advisories, and does not require driver interaction while moving.
- Public advisories show provider, timestamp, geographic coverage, and stale-data warning.
- Friend trip sharing requires explicit per-person opt-in, expires automatically, and can be stopped immediately by each participant.
- Camera scans do not upload images by default; any optional upload requires a clear purpose and consent.
- Device enrollment requires owner authorization and grants only documented scopes.
- Security assessments reject out-of-scope targets and produce an auditable record.
- Every self-service action shows permission requirements and whether it is actually available.
- Tests cover authorization failures, consent withdrawal, expiry, revocation, stale feeds, offline operation, rate limits, and privacy boundaries.
- Physical Android and Quest testing is required before marking platform integration operational.

## Delivery sequence
1. Inventory existing Spectre Android modules and backend endpoints; reuse existing implementations.
2. Build the safety-mode UI and a provider-neutral public traffic-advisory schema. Do not invent a traffic provider or claim live data until connected.
3. Add opt-in, expiring friend-trip sharing with server-side authorization and tests.
4. Integrate the existing camera catalogue and device enrollment flows into the native app.
5. Add authorized assessment orchestration and findings display.
6. Add the in-app owner workspace for repository/CI/build and business operations.
7. Run Android CI, backend tests, privacy/security tests, and physical-device verification; update status from evidence.

This document is a product/engineering specification, not evidence that these features are implemented or deployed.
