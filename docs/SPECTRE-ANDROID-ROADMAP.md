# Spectre Android roadmap

## Implemented in source (0.2.0)

- Native Android Kotlin/Compose app with Home, Jarvis, Maps, Radar, Hive and Camera modules.
- Device-local typed notes and voice-note transcription through the Android speech-recognition activity.
- Local note deletion and a bounded 100-note retention limit.
- CameraX visible-scene preview is user-opened and permission-gated.
- Phone network transport status.
- Public scanner directory handoff for Fayette County.
- Java and Kotlin bytecode targets aligned to Java 17.

## Verified build state

- The earlier Java 8 versus Kotlin 17 target mismatch was fixed.
- GitHub Actions run 50304249207 completed successfully and uploaded a private debug APK artifact for commit 27bf90661c27cd9e3bcc662276363fece0da0123.
- The expanded module-shell and voice-note commit is 28dd3162604ce36d4032fdde516cc5bf53d65ef6. Its own CI result must be checked separately.
- No physical-device install, production signing, live backend connection or deployed service has been verified.

## Explicitly not connected

- Native owner authentication and app-bound device enrollment.
- Jarvis chat and real-time voice conversation.
- User-owned map tiles, satellite imagery and live map layers.
- In-app scanner audio streaming or public camera feed ingestion.
- Live incident analysis, shared knowledge graph and agent execution.
- Production signing, signed update manifest and verified update lifecycle.

## Security and publication contract

The website's browser OAuth session does not authenticate the native app. Backend System Hub registration is currently behind the server mutation gate; do not call it from the APK without a short-lived owner-approved enrollment exchange. Credentials must be installation-scoped, revocable, stored in Android Keystore-backed storage, and never embedded in source or APK resources.

Publication remains disabled until authentication, signed release verification, server persistence, audit logging, website consumption and security tests are complete. The app must wait for confirmed server responses before displaying a changed publication state.

## Next implementation sequence

1. Add a backend-mediated, owner-approved native device authorization flow and Android Keystore storage.
2. Add authenticated read-only health/status endpoints for Jarvis, maps, global intelligence and agent workers.
3. Connect Jarvis chat after endpoint and permission contracts are verified.
4. Identify and connect the user's existing mapping implementation and licensed satellite providers.
5. Add authorized public-safety source registry and incident-level event ingestion with provenance and privacy safeguards.
6. Add signed release metadata, signing-key protection, update verification, Android installer handoff and physical-device tests.

The 6,000+ logical-agent target is a scheduling and orchestration goal, not a claim that thousands of frontier models are running simultaneously. No capability is marked operational without code, tests and runtime evidence.
