# Spectre publication and access policy

## Owner-controlled publication state

Spectre starts PRIVATE. The Android app is the control surface for publication:
- While PRIVATE, the owner sees one **Publish** action.
- After a successful owner-authorized publish, the Publish action disappears
  and is replaced by one **Unpublish** action.
- Unpublish returns the canonical publication state to PRIVATE. The app then
  shows Publish again.
- The app and website must read the same backend publication record. Neither
  client may maintain an independent visibility flag or assume a mutation
  succeeded before the server confirms it.
- The website must immediately reflect the server-confirmed state: published
  means the explicitly approved public app listing/release is visible;
  unpublished means it is hidden from public pages and public download routes.
- Only the verified owner may change this state. Ordinary app enrollment,
  Git tags, CI builds, and deploys are not publication consent.
- Every transition records actor, previous state, new state, release version,
  timestamp, and result in an audit trail.
- A failed request leaves the previous state intact and the UI unchanged.
- Repeated requests must be idempotent. Concurrent conflicting transitions
  must not silently overwrite each other.

## Release safety

- Public signup and public APK distribution remain DISABLED until the owner
  explicitly publishes a validated release.
- A release cannot be published without a production-signed APK, checksum,
  version metadata, release notes, permission review, security checks, and a
  rollback plan.
- Website/admin pages show private draft releases only to authenticated owner
  sessions.
- Android installation and updates must use Android's user-approved package
  installer. No silent installation.
- The app must not contain owner tokens, signing keys, or long-lived backend
  secrets.
- If the backend cannot verify the owner session or app-bound credential, the
  publication controls remain unavailable and the app stays private.
- CI may build and retain private artifacts. CI must never publish a public
  release or change website visibility.

## Required implementation before enabling the controls

1. Complete a secure Android device authorization flow. Website GitHub OAuth
   proves owner identity in the browser; it does not, by itself, authenticate
   the native app.
2. Issue short-lived, revocable, per-install app credentials after owner
   approval. Store them using Android Keystore-backed storage. Never embed
   FEDERATION_ADMIN_TOKEN or reuse the browser cookie as a native bearer token.
3. Persist one canonical release visibility record in the backend.
4. Expose owner-authenticated, CSRF-protected publication and unpublication
   mutations plus a public read-only release status that reveals no private
   metadata while unpublished.
5. Have the website and Android app consume that same API state.
6. Test authorization, expiry, revocation, replay, idempotency, concurrent
   transitions, hidden public routes, audit records, and rollback.
7. Require a signed release and verified checksum before publication.

Until those requirements are implemented and tested, publication remains
disabled. The intended Publish/Unpublish UI is specified here, not represented
as a working feature.
