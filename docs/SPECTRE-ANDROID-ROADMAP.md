# Spectre Android roadmap

## Current foundation

- Native Android Kotlin/Compose project with CameraX visible-scene preview.
- Runtime camera permission; no background camera use or frame uploads.
- Current phone network transport display.
- Clear limitation notice: no Wi-Fi CSI sensing or through-wall imaging.
- Private preview UI and website owner-sign-in entry point.
- The website's GitHub OAuth browser session does not authenticate the native
  app. App-bound device authorization is not implemented.
- Android APK build/install has not yet been verified by a successful CI run.

## Publication control contract

The app must expose one mutually exclusive owner action based on a canonical
backend state: PRIVATE shows Publish; PUBLISHED shows Unpublish. Successful
publication updates the website from that same server-side record. Successful
unpublication hides the public listing/download route and restores Publish.
The app must wait for a confirmed API response before changing its displayed
state. Publication is disabled until app authentication, signed release
verification, server persistence, audit logging, website consumption, and
security tests are complete. See SPECTRE-PRIVATE-RELEASE-POLICY.md.

## Benchmarks and continuous completion

The benchmark scorecard, event families, completion-state definitions, and continuous engineering loop are defined in [GHOSTCORP-GENESIS-BENCHMARKS-AND-CONTINUOUS-COMPLETION.md](GHOSTCORP-GENESIS-BENCHMARKS-AND-CONTINUOUS-COMPLETION.md). These are proposed acceptance contracts until implemented and measured.

## Capability catalogue

The 100-item capability catalogue is a prioritized backlog, not a list of
implemented capabilities. Each capability must be decomposed into an issue
with owner, purpose, data collected, permissions, dependencies, tests,
acceptance criteria, failure mode, cost, and status.

## Next implementation sequence

1. Device authorization and app-bound credentials.
2. Canonical private/public release state and owner-only publish/unpublish API.
3. Website release visibility driven by that API.
4. In-app development workstation and backend build orchestration; then signed APK release pipeline, staged update manifest, Android installer handoff, post-install health reporting, and recovery. See SPECTRE-IN-APP-WORKSTATION.md.
5. Device inventory for explicitly enrolled/authorized nodes.
6. On-device visible-scene motion detection, opt-in event reporting, and
   privacy controls.
7. Expand the remaining capability backlog in independently testable slices.

Unavailable hardware/API capabilities remain BLOCKED. Do not simulate radio
sensing, device discovery, or completed integrations.
