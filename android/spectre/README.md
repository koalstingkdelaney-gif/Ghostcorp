# GhostCorp Spectre Android app

Native Android starter project for the phone-only Spectre client.

## Current scope (0.1.0)
- Native installable Android application source.
- CameraX visible-scene preview with runtime camera permission.
- Current network transport status (Wi-Fi/mobile/ethernet).
- Explicit capability notice: no through-wall imaging and no Wi-Fi CSI reader in this build.
- No telemetry or credentials are sent anywhere.

## Build
Open this directory in Android Studio, or build with Gradle 8.9+ and JDK 17:
`gradle assembleDebug`

The GitHub Actions workflow currently builds a private debug APK artifact only. It does not publish a release or install updates. See docs/SPECTRE-IN-APP-WORKSTATION.md for the planned in-app development workstation and validated update lifecycle.

## Integration roadmap
1. Add a device enrollment flow using short-lived, revocable per-install credentials.
2. Add backend endpoints for device registration, sensor events, app version metadata, and owner-only inventory.
3. Add the Spectre section to the existing owner admin dashboard and website release page.
4. Add visible-scene motion detection with on-device processing and opt-in event reporting.
5. Investigate CSI sensing only for Android chipsets and firmware that expose supported radio measurements.

## Update behavior
The website/admin dashboard may advertise signed releases and show the latest version. Android package installation still requires the user to approve installation through Android's supported package installer. Never download and execute an unsigned or unverified APK.
