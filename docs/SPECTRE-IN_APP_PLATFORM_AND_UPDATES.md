# Spectre in-app platform and conversation-driven updates

Status: architecture requirement and implementation plan. This document does not claim the update pipeline is deployed.

## Product rule

Spectre is the primary GhostCorp client. Normal GhostCorp work must remain inside the installed app. Do not send the owner to GitHub, a website, a separate browser tab, or a file manager for routine product workflows. Embedded, first-party screens are the default. If an operating-system permission, account-provider consent, or Android package-install confirmation is required, explain why and return to Spectre automatically when the platform allows it.

The owner must not repeatedly uninstall/reinstall Spectre to receive ordinary improvements.

## Two update lanes

### 1. Live app-content and capability updates

Use this lane for changes that do not require replacing the Android executable:
- feature flags and navigation configuration;
- dashboard layouts, labels, help, and workflow definitions;
- approved business tools and service catalogues;
- remote data schemas and compatible API-driven modules;
- map layers, public data-source catalogues, and other content;
- versioned declarative UI bundles rendered by a restricted in-app renderer.

The installed native app owns the renderer and its permission boundary. Remote bundles must be declarative and schema-validated. Do not download arbitrary executable Kotlin, DEX, native libraries, or scripts and execute them as an app-update shortcut. Remote content cannot grant itself camera, location, file, payment, account, or device permissions.

A conversation-driven change should flow through: conversation request -> repository change -> tests and security checks -> owner-reviewed release -> signed versioned content manifest -> app fetch/verify/stage -> atomic activation -> health check -> automatic rollback to last-known-good content on failure.

### 2. Native Android updates

Changes to Kotlin/Compose code, Android permissions, dependencies, native libraries, or the app manifest require a new signed Android package. Use Google Play In-App Updates when distributed through Play. For a privately distributed APK, use Android's supported PackageInstaller flow from inside Spectre and retain the existing application ID and signing identity.

Android controls installation of native packages. On ordinary consumer devices, Spectre cannot silently bypass Android's package-install confirmation or Play's update policy. The user should remain in the Spectre update flow as far as Android permits; a system confirmation may still appear. The normal path must never require uninstalling the app first.

Never change the application ID or signing key for an update. Keep versionCode monotonic. Test update-over-existing-install before release.

## Update manifest contract

The eventual HTTPS endpoint is /api/mobile/spectre/manifest. Until that endpoint and release signing are deployed, the client must report updates as unavailable and must not pretend an update check succeeded.

A manifest should include schema version and channel (stable, preview); monotonically increasing release sequence; minimum supported native app version; issued-at and expiry timestamps; content bundle version, URL, byte size, and SHA-256 digest; native package version and URL only when a native update is available; release notes, compatibility declarations, and rollback target; and a cryptographic signature over canonical manifest bytes.

Client validation must fail closed: HTTPS origin allowlist, signature verification against a pinned public key, expiry/replay checks, monotonic sequence checks, size limits, digest verification, schema validation, compatibility checks, and atomic activation. A digest alone is not publisher authentication. Never accept an unsigned manifest or content bundle.

Signing private keys belong in restricted CI secrets or a release-signing service, never in the Android app or repository. The pinned verification public key is shipped in the native app and rotated through a reviewed key-rotation protocol.

## State and continuity

- Keep the Android application ID and release signing identity stable.
- Keep installation credentials in Android Keystore; do not store them in remote content bundles.
- Preserve local encrypted notes, preferences, user-selected modules, and update history across upgrades.
- Do not re-enroll a device merely because its native version changed.
- Stage updates and retain a last-known-good content bundle for rollback.
- Never overwrite user data as part of a feature update.
- Update checks use WorkManager with network constraints and bounded backoff; manual Check now is also available inside Spectre.
- Provide pause/resume, release notes, current version, last check, result, and rollback status in the in-app Update Center.

## Update notifications

The owner must receive an Android notification when a verified update becomes available, even when Spectre is not currently open, subject to Android notification permission and device connectivity.

- Use Firebase Cloud Messaging (FCM) for prompt server-to-device update-available notifications when the push service is deployed and the device is enrolled. Push payloads are hints only; the app must fetch the manifest over HTTPS and verify its signature, expiry, compatibility, and digest before showing an actionable update.
- Keep WorkManager as a resilient fallback: check on app launch and schedule bounded periodic checks with network constraints. Android may defer background work, so polling alone cannot guarantee an immediate alert.
- Create a dedicated `spectre_updates` notification channel. Request Android 13+ `POST_NOTIFICATIONS` permission in a clear in-app explanation; if denied, keep the Update Center status visible and do not claim notifications are enabled.
- Notify once per release sequence when a verified update is available. Avoid repeated alerts for the same release. A newly published release sequence may trigger a new alert.
- Tapping the notification opens the Update Center directly inside Spectre, showing release notes, update type, compatibility, and an in-app install/apply action.
- For content updates, notify when the signed bundle is verified and ready to apply. For native updates, explain that Android may require its normal package-install confirmation.
- Optionally show completion, failure, or rollback notifications for an update the owner initiated. Do not send promotional or unrelated notifications.
- Persist notification and release-sequence state locally so process restarts do not create duplicate alerts. Keep notification preferences and permission status visible in Settings.

Notification delivery is not operational until the push sender, device token registration, authenticated token lifecycle, FCM configuration, Android notification channel, permission handling, and physical-device tests are deployed. Never send sensitive business data or pairing credentials in push payloads.

## In-app navigation and external services

All first-party GhostCorp destinations (owner workspace, Jarvis, maps, Hive, Radar, VR, business operations, developer tools, and account settings) should be implemented as native screens or trusted embedded experiences with a shared session. Do not launch a generic browser intent for first-party workflows.

External providers should use secure supported authentication handoffs and return to Spectre using verified app links. Do not embed third-party login pages in an unsafe WebView to avoid a browser switch. Provider consent and Android system permission/install screens remain platform-controlled.

The public scanner directory and other third-party content should be shown in an in-app, clearly labelled external-content viewer when its terms and security allow it; otherwise explain why the provider must open separately.

## Release acceptance checklist

- [ ] Existing installation updates in place; no uninstall step.
- [ ] Same application ID, signing identity, and Keystore-backed installation identity.
- [ ] Manifest signature, expiry, replay, size, schema, digest, and compatibility checks have automated tests.
- [ ] Bad signature, corrupt bundle, expired manifest, downgrade, and interrupted download all fail safely.
- [ ] Content update activates atomically and rolls back if health validation fails.
- [ ] Local notes, preferences, enrollment, and module selection survive both content and native updates.
- [ ] WorkManager checks only under configured network/battery constraints and uses bounded retries.
- [ ] Owner can check, pause, resume, inspect history, and read release notes inside Spectre.
- [ ] Verified update availability triggers one Android notification per release sequence, including while the app is closed, when push delivery and notification permission are available.
- [ ] Notification tap deep-links to the in-app Update Center; denied notification permission is clearly surfaced without falsely claiming alerts are enabled.
- [ ] FCM push payloads are treated only as hints; the app independently fetches and cryptographically verifies the signed manifest before offering an update.
- [ ] WorkManager provides a bounded network-constrained fallback and notification deduplication survives process restarts.
- [ ] Native update uses Play In-App Updates or Android PackageInstaller; no silent-install bypass.
- [ ] First-party workflows do not require a generic browser handoff.
- [ ] Physical-device tests cover update-over-install, process death, offline recovery, low storage, and rollback.
- [ ] CI produces a signed release artifact and publishes the matching signed manifest only after required tests and owner approval.

## Current blockers

The inspected Spectre preview does not yet have a deployed mobile update manifest endpoint, pinned release verification key, production release-signing configuration, or an established Play/private-package distribution channel. The Android app currently contains external browser intents for several first-party flows. Those are implementation gaps, not capabilities to claim as complete.