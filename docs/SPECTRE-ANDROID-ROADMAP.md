# GhostCorp Spectre Android delivery plan

## Status
**Private preview foundation expanded; APK build and installation not yet verified.** The app is not yet connected to the production backend, owner admin dashboard, or website release feed. No signed production APK exists.

## Private access status\n- App now displays a private-preview gate and links to the existing GhostCorp GitHub owner sign-in entry point.\n- This is not yet app authentication: web OAuth does not automatically create an Android app session. The app remains locked from GhostCorp services until a backend app-session exchange is implemented and verified.\n- Public release remains disabled by policy. A CI build or Git tag must never publish publicly by itself.\n- A 100-capability expansion catalogue is maintained in `docs/SPECTRE-100-CAPABILITY-CATALOGUE.md`; its entries are backlog items, not completed features.\n\n## Existing integration points
- Backend: `koalstingkdelaney-gif/Ghostcorp` (FastAPI, owner-authenticated API patterns).
- Website/admin: `koalstingkdelaney-gif/ghostcorpnet-site` (existing admin-app and GitHub Pages deployment).
- Tool lifecycle: `docs/TOOL-TELEMETRY.md` defines metadata-only lifecycle events; it does not yet provide a live receiver.

## Delivery phases
1. **Android build foundation (this change):** native project, CameraX preview, current network status, CI artifact build.
2. **Secure enrollment:** one-time enrollment, installation-scoped revocable credential, TLS-only API calls, owner-visible device inventory.
3. **Backend integration:** device registration, heartbeat, bounded sensor events, app release metadata, audit trail and owner-only query endpoints. Reuse the existing owner authorization and store patterns; do not reuse the global admin token as an app credential.
4. **Admin/website integration:** admin-only Spectre page, release metadata, APK checksum/signature display, update availability. Website never silently installs packages.
5. **Motion detection:** on-device visible-scene frame analysis, opt-in event reporting, clear camera indicator and local processing by default.
6. **Radio sensing research:** test actual chipset/driver support for CSI before implementing a reader. No claim of through-wall imaging without measured evidence.

## Security and privacy
- Camera access only after Android runtime permission.
- No background camera operation in the prototype.
- No collection of images or frames to a server.
- Do not enumerate networks or devices without authorization.
- Device IDs should be pseudonymous; avoid collecting precise location by default.
- App updates must use signed APKs, checksum verification and Android's user-approved package installer.
- Never place owner/admin secrets in the APK or public website.

## Acceptance criteria before calling it operational
- CI produces an installable APK and artifact is downloaded and installed on the target Android phone.
- Production release is signed with a protected signing key; key is never committed.
- Enrollment/revocation and event ingestion tests pass.
- Owner dashboard shows only enrolled devices and truthful last-seen state.
- Website release metadata points to the exact signed artifact and checksum.
- Android update flow displays release notes and requires Android installation approval.
