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

## Jarvis hands-free voice assistant and phone actions

Product requirement: the owner can invoke Jarvis while Spectre is not visible, including from the Android home screen or while using another app, using a configurable wake phrase such as “Hey Jarvis”, where the device and Android assistant role support it. Jarvis should present a compact, accessible assistant surface and return to the prior app when dismissed.

### Invocation and microphone privacy

- Preferred integration: implement a proper Android VoiceInteractionService and request the system assistant role where supported. Evaluate Android hotword enrollment / DSP support per device; do not assume every Android OEM exposes third-party always-on hotword detection.
- If system hotword integration is unavailable, offer an explicit user-started foreground listening mode with a persistent Android microphone notification and visible stop control. Do not secretly or invisibly record audio, and do not claim reliable wake-word detection while the app is force-stopped, microphone access is denied, or Android/OEM background restrictions prevent it.
- Request microphone permission in context, explain battery impact, provide a clear pause/disable control, and never upload continuous ambient audio. Prefer on-device wake-word detection; only stream audio after wake phrase and an explicit interaction, with a visible listening indicator.
- Respect Android microphone privacy indicators, foreground-service types and restrictions, battery optimizations, lock-screen security, and notification permission. Never try to bypass OS privacy controls.

### Phone and app actions

- Open Google/search inside Spectre's trusted in-app search surface by default. If the user explicitly asks to open the Google app, use the Android app launch mechanism when installed and permitted.
- Calls: resolve the intended contact and number, read back the recipient, and ask for confirmation before initiating a call. Use the system dialer flow by default; direct calling requires the appropriate Android permission and explicit user approval.
- Texts: compose the message, show the recipient and exact message, and obtain confirmation before sending. Use the system SMS composer by default. Direct SMS sending requires the relevant permission and, on many Android versions/distribution channels, default-SMS-role and policy requirements; do not silently send texts or evade those requirements.
- Contact lookup must use the least-privilege supported contact picker where possible. Do not upload the address book or call/message people without the owner's explicit instruction and confirmation.
- Require confirmation for consequential actions, ambiguous contacts, premium-rate numbers, international calls, and messages with sensitive content. Provide cancel and undo where technically possible.
- Keep a visible action history showing what Jarvis heard, what it interpreted, the recipient/action, the confirmation, and the result. Do not claim a call connected or message delivered until Android/service results confirm it.
- First-party GhostCorp controls remain inside Spectre. Android-owned permission, role-selection, call, and SMS confirmation surfaces may appear when required by the OS; return to the Jarvis surface afterward where possible.

### Acceptance tests

- [ ] User can choose and configure the supported Jarvis invocation method from Spectre settings.
- [ ] On supported devices, the VoiceInteractionService / assistant-role invocation works from the home screen and while another app is foregrounded.
- [ ] If hardware hotword is unsupported, Spectre clearly offers the foreground listening alternative and does not claim background wake-word availability.
- [ ] Microphone permission denial, revocation, force-stop, reboot, battery restrictions, and notification denial are handled honestly and safely.
- [ ] Wake-word detection is on-device where supported; ambient audio is not continuously uploaded.
- [ ] Google search opens in the in-app surface by default.
- [ ] Call and SMS recipient plus exact action are confirmed before execution; permission and Android role requirements are respected.
- [ ] Contact ambiguity, cancellation, denied permission, offline backend, and failed call/SMS actions produce clear in-app results.
- [ ] No app action silently bypasses Android privacy controls or sends a call/message without the owner's authorization.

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
## Reference-device profile: Samsung Galaxy A16 5G (Verizon)

Initial physical-device target is the owner's Samsung Galaxy A16 5G, model SM-S166V. The supplied device screen identifies the model and carrier; Verizon's published A16 5G specifications list Exynos 1330 octa-core, 4 GB RAM, 128 GB storage, 6.7-inch 90 Hz FHD+ Super AMOLED display, 5,000 mAh battery, 5G, and Bluetooth 5.3. Confirm the exact installed Android / One UI build and available storage on-device before release qualification.

### Architecture sized for this device

- Treat the phone as the secure edge client, not the fleet inference server. Do not attempt to run thousands of model instances or large frontier models concurrently on 4 GB RAM.
- Keep the always-available voice entrypoint lightweight: Android VoiceInteractionService / supported hotword DSP path when selected as the system assistant and available on the device; use on-device wake-word detection only when hardware/API support is verified.
- Run the compact wake-word and command capture path locally. Send only the post-wake user request to the selected inference backend; show a clear listening state and provide mute/disable controls.
- Use cloud or remote workers for large language models, multi-agent orchestration, long-running research, indexing, simulation, and business workflows. Apply timeouts, quotas, queueing, and graceful offline behavior.
- Keep local persistence small and encrypted: device identity in Android Keystore, private notes and pending actions in app-private storage, bounded cache with eviction, and no raw ambient-audio archive.
- Schedule background sync and update checks through WorkManager with network/battery constraints and bounded backoff. Use push notifications for prompt release alerts; do not poll continuously.
- Make UI responsive on the 6.7-inch 90 Hz display and avoid heavyweight animations, oversized webviews, or keeping every module alive in memory. Load modules on demand and release inactive resources.
- Add a low-memory mode that reduces cache, pauses nonessential background work, unloads inactive model/runtime components, and preserves the voice/notification control path.
- Provide a diagnostics screen showing actual RAM pressure, free storage, battery restrictions, network state, backend reachability, wake-word availability, assistant-role status, and notification permission. Never display assumed connectivity as verified.

### Device qualification and honest limits

- [ ] Record exact Android version, One UI version, security patch, build fingerprint, RAM class, free storage, and battery-optimization state from the physical A16.
- [ ] Verify whether this exact Verizon firmware exposes a usable third-party always-on hotword DSP model for the selected wake phrase. Do not infer support from the chipset alone.
- [ ] Test the selected VoiceInteractionService as default digital assistant, screen-off invocation, app-switched invocation, reboot recovery, battery saver, and microphone permission revocation.
- [ ] Benchmark startup latency, wake-word false accepts/rejects, memory use, thermal behavior, battery drain, and network failure on the actual handset.
- [ ] Test content updates and signed APK update-over-install without uninstalling, while preserving Keystore identity and app data.
- [ ] Verify notification delivery with Spectre foregrounded, backgrounded, process removed, network unavailable, and notification permission denied.
- [ ] Keep features marked unavailable until a physical-device test passes; offer a clearly labeled fallback instead of pretending a hardware capability exists.



## Reference device: Samsung Galaxy A16 5G (SM-S166V, Verizon)

The owner's supplied Android settings screenshot identifies the reference handset as Galaxy A16 5G, model SM-S166V. The screenshot does not establish RAM, chipset, Android release, free storage, or hotword-DSP support. Read those values from the handset at runtime and record them in a device diagnostic report; do not hard-code marketing specifications as observed device facts.

### Resource budget and workload placement

- Treat the A16 as the secure edge terminal and interaction device, not the AI fleet host.
- Keep the native shell lightweight. Load one feature module at a time, release inactive views and media resources, paginate long feeds, and avoid retaining multiple WebViews or model runtimes.
- Keep always-on wake detection, if supported by the exact firmware, to a small on-device keyword model. Do not run a general-purpose LLM continuously in the background.
- Run large language models, multi-agent orchestration, research crawling, embeddings/indexing, simulation, and business workloads on remote workers with quotas, queues, timeouts, and per-agent resource limits.
- Provide graceful offline behavior: local notes and cached read-only content remain available; actions requiring backend authorization are queued only when safe and are never represented as completed until confirmed by the service.
- Use bounded encrypted local storage for notes, settings, cached manifests, and pending drafts. Evict caches before user data. Preserve the installation identity in Android Keystore across ordinary app updates.
- Add a low-memory mode that pauses nonessential sync, unloads inactive modules, caps image/cache sizes, and leaves essential navigation, notifications, and user-initiated voice capture responsive.
- Schedule bounded background work with WorkManager constraints and exponential backoff. Use push delivery for release alerts; do not maintain a permanent polling loop.

### Runtime diagnostics required on the handset

Expose actual Android API level, One UI/build fingerprint, available memory class, current memory pressure, free app storage, battery optimization state, notification permission, microphone permission, assistant-role state, network reachability, last successful backend health check, and update-manifest verification result. Mark unknown values as unknown. Distinguish phone connectivity from backend connectivity.

### A16 acceptance tests before enabling hands-free claims

- [ ] Confirm exact Android / One UI version and security patch from the physical handset.
- [ ] Verify whether the exact Verizon firmware supports third-party VoiceInteractionService hotword enrollment and a DSP-backed hotword path. Chipset presence alone is not proof.
- [ ] Test invocation from home screen, while another app is foregrounded, screen-off, after reboot, under battery saver, and after process recreation.
- [ ] Verify clear microphone indicators, foreground-service notification where required, immediate mute/stop, permission revocation, and no ambient-audio upload or retention.
- [ ] Measure cold start, wake false-accept / false-reject rates, memory pressure, thermal behavior, battery drain, and offline recovery on the actual device.
- [ ] Verify content update staging, signature validation, atomic activation, rollback, and preservation of encrypted local data.
- [ ] Verify native update-over-install with the same application ID and signing identity; uninstall-first is a release-blocking defect.
- [ ] Verify push notification delivery in foreground, background, process-removed, battery-restricted, offline, and permission-denied states. Show in-app update history even when push delivery is unavailable.

### Delivery status discipline

The device profile and tests above are requirements, not proof that the feature exists. Keep wake-word support, update notifications, background delivery, and native in-app updates labeled planned or unverified until a signed build passes the corresponding physical-device tests. Never report a GitHub commit or pull request as an installed phone update.


## Conversation-to-build automation

The owner wants improvements discussed in ChatGPT conversations to reach the installed Spectre app without repeated manual APK downloads. Treat the conversation as a product request source, not as an executable deployment channel.

Required pipeline:

1. A conversation produces a scoped change proposal with affected modules, acceptance criteria, data/privacy impact, and rollback plan.
2. The implementation is committed to the existing GhostCorp repository. Only committed repository changes can trigger CI; a chat message by itself cannot alter an installed APK or grant the assistant persistent access to the handset.
3. The Spectre Android workflow runs unit tests and builds a preview APK automatically when Android source or this update specification changes.
4. A production candidate is built only when the established release keystore is supplied through protected GitHub Actions secrets. The signing key must never be generated per run, placed in source control, or sent in a conversation.
5. A release publication service must create a signed, monotonic manifest and publish compatible declarative content bundles. Spectre must fetch and verify them in-app, stage them, run health checks, then activate or roll back.
6. Native APK updates use the same application ID and long-lived signing identity. Android/Play may require a system confirmation; a normal app cannot silently bypass that operating-system control.

### Safe autonomy policy

- Automatically build and test committed changes. Automatically stage and apply only signed, schema-valid, backward-compatible declarative content that passes the release policy.
- Do not let arbitrary chat text, generated code, remote JavaScript, or a model response execute directly on the phone.
- Native code, permissions, authentication, payments, device control, data export, and security-boundary changes require protected review and appropriate owner authorization before release.
- Never install an unsigned APK, change the signing identity, disable Android protections, or represent a CI artifact as an installed update.
- Preserve an immutable release record: source commit, CI run, test results, manifest sequence, content digest, signing-key identifier, rollout state, and rollback result.

### Current pipeline implementation status

- [x] Android CI runs unit tests and assembles a preview APK on relevant repository changes.
- [x] CI emits a SHA-256 checksum for the preview artifact.
- [x] CI supports a signed release-candidate build when protected release-keystore secrets are configured.
- [ ] Production signing secrets and the owner's stable release keystore are configured and verified.
- [ ] Signed manifest publisher and deployed /api/mobile/spectre/manifest endpoint exist.
- [ ] In-app manifest verifier, content staging/rollback client, and update history are implemented.
- [ ] Push notification sender, FCM token registration, and release notifications are deployed.
- [ ] Physical Galaxy A16 update-over-install and content-update tests pass.

A successful CI build is not the same as a release published to the phone. Until the unchecked items are complete, Spectre must display the update channel as not configured rather than claim hands-free updates are live.


## Standing conversation-driven engineering policy

Every substantive GhostCorp conversation is an engineering intake event. This applies to new feature requests, bug reports, design feedback, constraints, corrections, and decisions across Spectre, Jarvis, the AI Hive, maps, VR, backend, website, security, and business operations.

For each conversation:

1. Extract actionable requirements and distinguish decisions, ideas, bugs, questions, and blocked requests.
2. Reconcile them against the current canonical repositories, open pull requests, tests, and project status before changing anything. Preserve existing architecture and avoid duplicate or replacement projects.
3. Create or update scoped backlog items with acceptance criteria, dependencies, security/privacy impact, and verification steps.
4. Implement the highest-priority safe work in small reviewable changes. Do not stop at planning when repository access and sufficient context permit implementation.
5. Run relevant tests and CI, inspect failures, and repair regressions before presenting a change as complete.
6. Update status documentation to distinguish implemented, partially implemented, planned, blocked, and verified-deployed work.
7. Build preview/release candidates when appropriate. Publish only through the verified signing and release pipeline. Never claim a build is installed or deployed without evidence.
8. Carry unresolved work forward between conversations; do not silently drop accepted requirements.

A conversation is a source of requirements, not a trusted executable payload. Never execute arbitrary conversation text or model-generated code on a user's device. Automatically apply only signed, schema-validated, backward-compatible content packages. Native code, permissions, authentication, financial actions, device-control capabilities, and security-boundary changes must pass tests and the appropriate protected approval gates. Human-only identity verification, payment authorization, platform installation prompts, and third-party consent cannot be bypassed.

This policy does not mean every casual message must trigger a code commit. It means every substantive project conversation must be reviewed, converted into tracked engineering work, and carried through implementation and verification where feasible.
