# GhostCorp Spectre Android app

Native Android client for the GhostCorp owner workspace.

## Current scope (0.2.0)

- Native Android Kotlin/Compose application with a six-module navigation shell: Home, Jarvis, Maps, Radar, Hive and Camera.
- Device-local typed notes and voice-note transcription through the Android speech-recognition activity; up to 100 notes are stored locally and can be deleted.
- CameraX visible-scene preview only after the user opens Camera and grants permission.
- Current phone network transport status.
- Public Fayette County scanner-directory link; audio playback remains on the provider's page and is not represented as an in-app feed integration.
- Honest connection states: backend owner session, Jarvis conversation, GhostCorp map tiles, satellite imagery, live incident ingestion and AI workers are not connected in this build.
- No background camera/microphone capture, face recognition, through-wall imaging, Wi-Fi CSI sensing, device enumeration or telemetry.

## Build and artifact

Build with Gradle 8.9+ and JDK 17 from this directory:

`gradle assembleDebug`

GitHub Actions builds a private debug APK artifact. A successful debug build is not a signed production release and does not verify installation on a physical Android device. Android package installation and updates require the user's approval through the supported package installer.

## Next integration milestones

1. Implement owner-approved native device authorization with short-lived, revocable app credentials. The current backend System Hub registration route is protected by the server mutation gate and is not safe to call from an unauthenticated APK.
2. Connect the native client to the existing Jarvis conversation API only after a documented, authenticated endpoint and permission contract are available.
3. Identify and integrate the user's existing GhostCorp map implementation and its licensed tile/satellite providers; do not substitute another provider or claim it is connected.
4. Add public-safety source registry, permitted feed playback and incident-level event ingestion with provenance and privacy safeguards.
5. Connect agent and knowledge-graph status through authenticated read-only APIs; 6,000+ logical agents remain a target, not a runtime claim.
6. Add signed release metadata, signing-key protection, update verification, Android installer handoff and physical-device testing.

## Privacy and reliability

Local notes are stored in app-private preferences and can be deleted from the Jarvis screen. Voice recognition is delegated to the speech-recognition service installed on the Android device; availability and offline behavior depend on that service. The app does not upload notes in this build.

Never embed owner tokens, provider credentials or signing keys in the APK or repository. Never download or execute an unsigned or unverified APK.
