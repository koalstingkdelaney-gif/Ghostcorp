# GhostCorp Spectre Android app

Native Android client for the GhostCorp owner workspace.

## Current scope (0.3.0)

- Native Android Kotlin/Compose application with Home, Jarvis, Maps, Radar, Hive, Camera and Device modules.
- Device-local typed notes and voice-note transcription through the Android speech-recognition activity; up to 100 notes are encrypted at rest with a separate Android Keystore AES-GCM key and can be deleted.
- Browser handoff to the existing small WebGPU starter chat. It is not Jarvis, has no business-data access or tools, requires WebGPU and an approximately 580 MB model download plus runtime files; mobile support is not yet verified.
- Existing GhostCorp VR world handoff.
- Public Fayette County scanner-directory handoff; audio playback remains on the provider's page and is not represented as an in-app feed integration.
- CameraX visible-scene preview only after the user opens Camera and grants permission; camera use is stopped when leaving the Camera screen.
- User-triggered one-time foreground location in Maps and Radar, with Android permission prompts. Coordinates remain in app memory only and are not uploaded or persisted. No background location access.
- Owner-approved System Hub enrollment client: HTTPS-only backend origin, one-use pairing code, explicit consent, Android Keystore AES-GCM credential storage, manual heartbeat and self-removal. Enrollment and heartbeat remain consent-gated.
- Persistent WorkManager backend-health checks are scheduled after the app's first launch, require network connectivity, and use a 15-minute minimum periodic interval. WorkManager persists the schedule across app process death and device restarts; Android may defer execution due to Doze, battery restrictions, OEM policies or force-stop. This is health monitoring, not a guarantee of uninterrupted execution or a background heartbeat.
- Honest connection states: live Jarvis service, native map tiles, satellite imagery, incident ingestion and agent workers are not connected until the corresponding backend/providers are configured and verified.
- No background camera/microphone capture, face recognition, through-wall imaging, Wi-Fi CSI sensing, device enumeration or unsolicited telemetry.

## Build and artifact

Build with Gradle 8.9+ and JDK 17 from this directory:

`gradle assembleDebug`

GitHub Actions builds a private debug APK artifact. A successful debug build is not a signed production release and does not verify installation on a physical Android device. Android package installation and updates require the user's approval through the supported package installer.

## 24/7 availability model

Spectre schedules bounded, network-constrained backend health checks with Android WorkManager. The scheduler survives ordinary process termination and reschedules after reboot. The Android OS controls the exact execution time; periodic work is not real-time and may be delayed. A user force-stop prevents background work until the app is launched again. Continuous, latency-sensitive agent execution belongs on the separately hosted GhostCorp backend/worker fleet, not inside a phone process. No always-on backend host or worker fleet is claimed by this Android feature.

The periodic worker performs only a read-only HTTPS health request. It does not send installation heartbeats, access owner/business APIs, collect sensors, or execute queued agent tasks. Background heartbeats remain disabled until a separate explicit consent design and implementation are reviewed.

## Device enrollment

1. Deploy the GhostCorp backend with the System Hub routes and durable storage.
2. Create a short-lived owner pairing code through the authenticated owner API: `POST /api/system-hub/pairing-codes`.
3. In the app's Device tab, enter the backend's HTTPS origin and the one-use code, then explicitly consent.
4. The app exchanges the code at `POST /api/system-hub/installations/enroll`, stores the returned per-installation token encrypted with Android Keystore, and offers manual heartbeat/removal controls.

Pairing codes expire after 60–600 seconds and cannot be reused. The installation token grants only heartbeat and self-removal, not owner/admin access or access to business data. No background heartbeat is sent. The owner pairing page source is in the website repository at `/device-pairing.html`; its live route, owner OAuth session and HTTPS API proxy still require deployment verification. Pairing-code revocation and live end-to-end enrollment tests remain outstanding.

## Integration roadmap

1. Add an owner dashboard control to create/revoke pairing codes and verify real Android enrollment against the deployed backend.
2. Connect Jarvis chat to a documented authenticated conversation API; the current local chat handoff is a separate browser-only WebGPU model.
3. Identify and integrate the user's existing GhostCorp map implementation and licensed tile/satellite providers; do not substitute another provider or claim it is connected.
4. Add public-safety source registry, permitted feed playback and incident-level event ingestion with provenance and privacy safeguards.
5. Connect agent and knowledge-graph status through authenticated read-only APIs; 6,000+ logical agents remain a target, not a runtime claim.
6. Add signed release metadata, signing-key protection, update verification, Android installer handoff and physical-device tests.

## Privacy and reliability

Local notes are encrypted at rest with an Android Keystore AES-GCM key and can be deleted. Existing 0.2.0 plaintext notes are migrated into encrypted storage on first 0.3.0 launch; the legacy copy is removed only after the encrypted write succeeds. Notes can be exported/imported as user-controlled JSON; exports are plaintext and must be kept private. Voice dictation is delegated to the speech-recognition service installed on Android; Spectre stores only the returned transcript, not raw audio. Availability, provider data handling and offline behavior depend on that service. The app does not upload notes in this build. Camera use and location access are visible and user-triggered. Location is not sent to the backend or saved by this build. Installation credentials are encrypted at rest using Android Keystore and sent only over HTTPS with redirects disabled.

Never embed owner tokens, provider credentials or signing keys in the APK or repository. Never download or execute an unsigned or unverified APK.
