# GhostCorp Spectre 0.3.1-preview

This is the existing native Kotlin/Compose Spectre client, incorporated from backend PR [#62](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/62), commit `4c318deab5e3a72d06f68c7a973bfec25ac076de`. It is an early private **debug preview**, not a finished operating client or production release. The original PR remains open; do not merge conflicting versions without reconciliation.

## What this branch changes

- Startup does not contact the website or schedule background requests; it cancels the previous preview's periodic health job. In Device, the owner can enter a verified HTTPS backend origin and tap **Check backend health**. A healthy response only proves that origin returned `{"ok": true}`; it does not authenticate the owner or establish the identity of the server as GhostCorp.
- Device pairing/enrollment is disabled because this branch lacks the compatible pairing endpoints. Existing-credential heartbeat and server removal are also disabled until endpoint binding and server compatibility are reviewed. No pairing code should be sent to an unverified server. The separate website OAuth flow does not sign in this Android app.
- Camera and one-shot location require Android permissions and explicit actions; notes are stored on-device with Android Keystore protection. Speech transcription is delegated to the device's speech provider, which may use a network service. Exported JSON is plaintext. Location and notes are not synced to GhostCorp by this app. External links open other services subject to their own terms and privacy policies.
- Jarvis chat, map tiles, satellite imagery, routing, saved places, authenticated business records, Hive execution and synchronization are **not connected**. Hive targets are not live counts. The browser chat link is a separate WebGPU app, may download roughly 580 MB, and is not Jarvis. The Fayette County scanner link is an external directory, not current location or verified coverage.

## Build

Requires JDK 17, Gradle 8.9 and Android SDK 35 with build tools, with dependencies downloaded from Google Maven/Maven Central. From `android/spectre` run:

```sh
gradle --no-daemon testDebugUnitTest assembleDebug
```

Output: `app/build/outputs/apk/debug/app-debug.apk`. The `.github/workflows/spectre-android.yml` job runs those commands and stores a private, short-lived debug artifact. Debug signing uses a generated debug key, **not** the owner's production release key; it is not a reproducible bit-for-bit signed release and cannot be treated as a secure update channel. Never publish or install a binary from an untrusted source. Owner approval, reviewed release signing, secure update verification, actual device testing and deployed-backend security review are prerequisites for a release.

This build has not been verified on a physical Android device. Installing and launching, Android permission flows, camera, location, persistence, accessibility and real backend connectivity remain unverified. No code provisions cloud hosting or guarantees 24/7 operation.


## In-app operation and updates

Spectre's product requirement is that first-party GhostCorp workflows remain inside the app and ordinary feature/content updates do not require uninstalling or reinstalling. See [the in-app platform and update architecture](../../docs/SPECTRE-IN_APP_PLATFORM_AND_UPDATES.md) for the two-lane update model, security requirements, Android platform limits, and release acceptance checklist. The current preview does not yet ship the update client, deployed manifest endpoint, pinned verification key, or production release-signing pipeline. Do not describe automatic updates as operational until those pieces and physical-device update-over-install tests pass.
