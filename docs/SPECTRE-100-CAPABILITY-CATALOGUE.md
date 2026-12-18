# GhostCorp Spectre Capability Expansion Catalogue

**Product rule:** private by default. No public listing, public download, open registration, public API, or public telemetry until the owner explicitly approves a release. An admin publication action must create an auditable release record and require a signed artifact, verified checksum, release notes, privacy review, and rollback target.

**Status legend:** `FOUNDATION` means a limited prototype exists; `PLANNED` means not implemented; `BLOCKED` means it requires external hardware, provider configuration, owner approval, or an integration not yet available. This catalogue is a backlog, not a claim that 100 capabilities already work.

## A. Identity, access and privacy
1. Owner sign-in through the GhostCorp identity provider.
2. Android app-bound session exchange after successful web OAuth.
3. Short-lived access tokens with refresh rotation.
4. Per-installation device identity and revocation.
5. Biometric re-authentication for sensitive actions.
6. Role-based access for owner, operator, auditor and read-only viewers.
7. Explicit device enrollment approval.
8. Session list and remote logout.
9. Login and access audit history.
10. Privacy controls for camera, sensor, network and location permissions.

## B. Private/public release governance
11. Private-by-default release visibility.
12. Owner-only release publishing control.
13. Draft, preview, approved, published, suspended and revoked release states.
14. Public registration disabled unless explicitly enabled.
15. Signed APK release verification.
16. SHA-256 artifact checksums.
17. Release notes and permission-change summaries.
18. Staged rollout percentages.
19. Minimum-version enforcement for security fixes.
20. One-click release withdrawal and rollback metadata.

## C. Device and node radar
21. Enrolled-device inventory.
22. Node-to-device association.
23. Last-seen timestamps.
24. Online/offline status.
25. Connection type reporting.
26. Wi-Fi signal strength where Android exposes it.
27. Device battery status.
28. App version and update status.
29. Node heartbeat monitoring.
30. Unknown-node and unknown-device alerts.

## D. Sensor and motion capabilities
31. Camera preview with visible permission state. `FOUNDATION`
32. On-device frame-difference motion detection.
33. Motion event confidence score.
34. User-defined detection zones.
35. Sensitivity and false-positive controls.
36. Local-only event processing mode.
37. No image upload by default.
38. Explicit recording toggle with visible indicator.
39. Sensor calibration workflow.
40. Sensor health and permission diagnostics.

## E. Wi-Fi and radio research
41. Phone Wi-Fi connection diagnostics. `FOUNDATION`
42. Signal-strength history where available.
43. Supported chipset capability detection.
44. CSI availability probe.
45. Driver and firmware compatibility registry.
46. Controlled lab test harness.
47. Multipath and environmental-noise characterization.
48. Room-level motion feasibility experiments.
49. Occupancy estimation only after validation.
50. Explicit unsupported status when radio measurements are unavailable.

## F. Alerts and automation
51. Owner push notifications.
52. Configurable alert severity.
53. Quiet hours.
54. Duplicate-event suppression.
55. Offline event queue.
56. Retry with bounded backoff.
57. Alert acknowledgement.
58. Escalation rules.
59. Automation approval gates.
60. Emergency stop for all sensor reporting.

## G. Jarvis and agent integration
61. Authenticated event delivery to GhostCorp backend.
62. Event schema shared with tool telemetry.
63. Agent-readable device status summaries.
64. Jarvis alert triage.
65. Human approval before sensitive actions.
66. Agent action audit trail.
67. Per-agent permission scopes.
68. Rate limits and spend limits for agent actions.
69. Agent health and heartbeat view.
70. Safe degraded mode when Jarvis is unavailable.

## H. Admin dashboard and website
71. Owner-only Spectre admin page.
72. Device inventory table.
73. Node topology view.
74. Sensor status overview.
75. App release management page.
76. APK artifact and checksum display.
77. Release visibility switch.
78. Release approval workflow.
79. Revocation and rollback controls.
80. Admin audit log.

## I. Reliability, security and observability
81. TLS-only backend communication.
82. Certificate validation.
83. No secrets embedded in APK.
84. Per-installation credential revocation.
85. API request rate limiting.
86. Payload schema validation.
87. Replay protection for event submissions.
88. Local encrypted preference storage.
89. Crash and performance diagnostics with opt-in.
90. Automated unit, integration and security tests.

## J. Experience, accessibility and ecosystem
91. First-run setup wizard.
92. Permission explanation before Android prompts.
93. Offline-first local dashboard.
94. Accessible text scaling and screen-reader labels.
95. Dark/light themes.
96. Multi-language foundation.
97. VR headquarters sensor visualization.
98. Exportable owner audit report.
99. Developer integration SDK and documented event API.
100. Plugin/extension registry with explicit owner approval.

## Further expansion rule

Each capability must be split into a reviewable issue with: owner, purpose, data collected, permission model, dependency, implementation, tests, acceptance criteria, failure mode, cost estimate, and status. Capabilities that depend on unavailable phone APIs or external hardware remain blocked rather than simulated. New capabilities may be added continuously, but no feature is marked operational until its acceptance tests run and its deployment is verified.
