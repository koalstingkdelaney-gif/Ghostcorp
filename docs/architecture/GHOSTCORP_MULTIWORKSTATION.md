# GhostCorp Multi-Workstation Architecture

Status: architecture, diagnostics and draft-profile tooling only. Not a production multiseat engine.

## Goal
Create two independently usable local workstations on one Windows PC, prioritizing the primary gaming seat and avoiding Microsoft-account registration. This is an original implementation based on public, user-visible behavior; it does not copy ASTER source, binaries, drivers, or proprietary implementation details.

## Public behavior to reproduce
- Multiple workplaces, each with its own display and desktop.
- Physical keyboard/mouse and USB peripheral assignment per workplace.
- Per-workplace audio input/output assignment.
- Multi-GPU/display assignment.
- Startup, stop/restart, hotplug reconnection, and recovery.
- A clear hardware-to-workplace configuration UI.
- Independent profiles and security boundaries when separate OS identities are used.

References:
- https://www.astermultiseat.com/features
- https://dokwiki.ibiksoft.com/doku.php?id=en:v3:core:ugd:ugd_config
- https://dokwiki.ibiksoft.com/doku.php?id=en:v2:core:faq:faq_terminals

## Critical identity constraint
ASTER's own FAQ says concurrent workplaces using the same Windows account can share personalization/settings and caches, may prevent multiple browser instances, and can risk data loss. GhostCorp must not describe same-account operation as secure or fully isolated.

Supported product modes:
1. No-Microsoft-signup path: create a local Windows account only after explicit user approval. No email or Microsoft registration is required.
2. Same-account compatibility mode: opt-in, clearly labelled shared-session mode. Warn about profile/cache collisions; do not claim private files or isolated application state.
3. Strong isolation mode: separate Windows logon sessions/accounts with Windows ACL boundaries. VM isolation is an optional higher-overhead alternative with GPU passthrough constraints.

## Target hardware reported by owner
- AMD Ryzen 5 5600G, 6 cores / 12 threads, integrated Radeon.
- AMD Radeon RX 6600 XT discrete GPU.
- 32 GB RAM.
- HP Erica8 / baseboard product 89D8 (reported).
- Main display attached to RX 6600 XT.
- Second display attached to motherboard output and confirmed in Windows Advanced Display as connected to integrated Radeon.

This topology is promising for ordinary secondary-seat work. It does not guarantee every app uses only the selected adapter and does not create input/session isolation.

## Architecture
### 1. Host inventory and compatibility
Enumerate displays, adapters, physical HID devices, audio endpoints, RAM, CPU, Windows build, USB hub ancestry and PnP IDs. Read-only by default.

### 1a. Physical input identity probe
Use the Windows Raw Input API to observe which physical HID handle emits keyboard or mouse activity. The diagnostic records only the device name and event count; it does not record key contents or mouse coordinates, suppress input, or redirect events. Foreground capture is the default. An opt-in background mode uses `RIDEV_INPUTSINK` to observe events while another window is foreground, which supports testing while the primary gaming app is active. A compile-only CI mode checks the embedded C# form without requiring physical hardware. Neither mode claims per-seat input isolation. A production input broker remains a separate milestone and must use supported, reviewable Windows interfaces.

### 2. Seat orchestrator
Maintain explicit Seat 1 / Seat 2 assignments for display, GPU preference, keyboard, mouse, audio endpoints and optional USB hub. Validate assignments before activation. Support dry-run, preview, rollback, recovery hotkey and append-only audit log. Require elevation and explicit confirmation for device/session changes.

### 3. Input isolation adapter
True independent physical keyboard/mouse assignment may require a signed kernel-mode filter/virtual HID driver or a supported third-party multiseat engine. Driver work requires WDK, test signing in a disposable environment, HVCI/Memory Integrity compatibility, signing, crash recovery and security review. Never install an unsigned driver or use global hooks as a substitute for isolation. If no safe supported driver is available, integrate a licensed multiseat provider.

### 4. Session and profile isolation
Prefer separate local Windows accounts, created only after explicit approval, with standard-user permissions and per-user profile directories. No Microsoft account, email, phone or cloud registration is required. Never silently create or auto-login an account. Same-account mode remains experimental/shared and cannot claim data isolation. Do not modify or migrate the existing profile without consent and backup.

### 5. Graphics and gaming protection
Keep the primary game display physically attached to RX 6600 XT; keep secondary office display on Ryzen 5 5600G iGPU where firmware/driver supports it. Windows per-app GPU preferences are hints, not guarantees. Monitor CPU, GPU engines, dedicated/shared VRAM, RAM pressure, frame-time telemetry, temperatures and power. Never overclock or raise power limits. Throttle optional secondary background jobs only with user approval when frame-time/resource thresholds are breached. A CPU percentage cap does not guarantee FPS isolation.

### 6. Audio and USB
Assign independent audio endpoints where available. Prefer a dedicated USB hub per seat; map topology and warn before assignment. Detect reconnects and restore mappings. Never hide or lock storage without explicit confirmation.

### 7. Recovery and safety
Provide restore-point/backup instructions before driver/session changes. Provide recovery hotkey and safe-mode disable instructions. Do not enable auto-start until manual tests pass. Never change BIOS, Secure Boot, driver signing, Memory Integrity or boot settings automatically.

## Acceptance criteria
- Two users can independently move/type simultaneously without cross-input.
- Each seat sees its assigned display/workspace.
- Seat 2 launches applications while Seat 1 games.
- Audio routes correctly.
- Device reconnect restores correct assignments.
- Reboot and recovery are tested.
- Separate-account seats pass file/profile isolation tests; same-account mode is never called isolated.
- Repeatable game benchmark reports baseline vs dual-seat average FPS, 1% lows, frame-time percentiles, CPU/GPU, RAM/VRAM and temperatures.
- No zero-FPS-loss promise; publish measured deltas.

## Delivery status
- User-confirmed: separate display outputs work; second monitor is connected to integrated Radeon.
- Implemented on this branch: read-only hardware diagnostics; privacy-preserving Raw Input device activity probe with foreground capture and compile-only validation mode; JSON draft seat-profile generator; structural validator that detects duplicate monitor/keyboard/mouse assignments; Windows Forms graphical draft seat editor with device lists, GPU preference labels and duplicate-assignment checks; read-only CPU/RAM/GPU-engine telemetry export for baseline comparisons; hosted Windows CI syntax/profile and Raw Input compile checks.
- Not implemented: independent input driver, Windows session broker, actual device assignment engine, enforced GPU routing, production installer, activation/rollback.
- Verified on target PC: the 30-second foreground Raw Input probe compiled and ran on Windows 11 and observed all four mapped HID devices. Observed counts: Logitech mouse `VID_046D&PID_C077` 573; HP mouse `VID_03F0&PID_2941` 370; primary keyboard `VID_0D62&PID_D96E` 2; Logitech keyboard `VID_046D&PID_C318` 4. The JSON report was written to the owner's Desktop. This verifies device-event identification only.
- Not verified: the other PowerShell tools, GUI behavior on target Windows build, simultaneous independent seats, actual input routing/isolation, audio/USB routing, game performance, same-account safety.
