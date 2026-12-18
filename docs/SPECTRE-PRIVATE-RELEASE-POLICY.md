# Spectre publication and access policy

- Default visibility: PRIVATE.
- Public signup: DISABLED.
- Public APK distribution: DISABLED until owner approval.
- Public telemetry endpoints: DISABLED until documented, secured and approved.
- Only an authenticated owner may change release visibility.
- A release cannot be published without a production-signed APK, checksum, version metadata, release notes, permission review, security checks, and a rollback plan.
- Website and admin dashboard may display private draft releases only to authenticated owner sessions.
- Android installation and updates must use Android's user-approved package installer. No silent installation.
- The app must not contain owner tokens, signing keys, or long-lived backend secrets.
- If the backend cannot verify the app session, the app remains locked.
- Public release is a deliberate owner action, not a side effect of a Git tag or CI build.
