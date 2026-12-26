# GhostCorp Windows Multiseat Companion

This folder is the Windows-side companion area for GhostCorp multiseat.

## Current scope

The safe milestones are read-only inventory, draft seat-profile authoring, and a Windows graphical draft setup UI. These tools do not install drivers, alter BIOS/registry, create accounts, reassign devices, or claim independent Windows sessions.

Target hardware reported: Ryzen 5 5600G integrated Radeon, RX 6600 XT, 32 GB RAM, HP Erica8 / 89D8 motherboard. Main monitor is on RX 6600 XT; second monitor is on motherboard output and confirmed as integrated Radeon.

## Why ASTER is a behavioral reference

GhostCorp is implementing original code around publicly documented concepts: seat/device assignment, multi-display and multi-GPU mapping, independent keyboard/mouse and audio paths, startup/recovery, and clear compatibility feedback. No proprietary ASTER code or drivers are copied.

See ../../docs/architecture/GHOSTCORP_MULTIWORKSTATION.md for architecture, constraints, safety rules and acceptance tests.

## Account choice

A local Windows account is not a Microsoft account and does not require email registration. It is the Windows-native route to separate profile directories and ACLs. GhostCorp must ask first and explain this. If the owner refuses any second Windows account, shared-account mode may be explored but must be labelled non-isolated and may have application/cache collisions.

## Run diagnostics

    powershell -ExecutionPolicy Bypass -File .\Get-GhostCorpSeatDiagnostics.ps1

The script is read-only and writes a timestamped report to the Desktop.

## Create a draft profile from PowerShell

    powershell -ExecutionPolicy Bypass -File .\New-GhostCorpSeatProfile.ps1

This inventories devices and writes a JSON draft. The draft is pre-seeded with the target-PC logical pairing: Seat 1 / Display 1 = `VID_0D62&PID_D96E` keyboard + `VID_03F0&PID_2941` HP mouse; Seat 2 / Display 2 = `VID_046D&PID_C318` Logitech keyboard + `VID_046D&PID_C077` Logitech mouse. `displayNumber` is only a display-order hint; select the actual `monitorInstanceId` from the inventory before activation. These are profile defaults, not live Windows assignments. Validate it with:

    powershell -ExecutionPolicy Bypass -File .\New-GhostCorpSeatProfile.ps1 -ValidateConfigPath .\my-seat-profile.json

## Graphical draft setup

Run from a Windows desktop PowerShell session:

    powershell -ExecutionPolicy Bypass -File .\Start-GhostCorpSeatSetup.ps1

The Windows Forms UI lists detected displays, keyboards, mice and Windows `AudioEndpoint` devices separately from `MEDIA` controller devices. It stores the seat's display order hint (1 or 2), selected monitor instance ID, and draft input/audio device IDs. It checks for duplicate monitor/keyboard/mouse assignments and saves a JSON profile. Display order is not a guaranteed physical-display mapping, audio selection does not route sound, and GPU preference labels are descriptive hints, not enforced GPU routing.

## Identify physical input devices with Raw Input

Run the privacy-preserving activity probe from an interactive Windows desktop:

    powershell -ExecutionPolicy Bypass -File .\\Test-GhostCorpRawInputDevices.ps1 -DurationSeconds 20

To test device activity while another app is foreground (for example, a game on the primary display), run: `powershell -ExecutionPolicy Bypass -File .\\Test-GhostCorpRawInputDevices.ps1 -DurationSeconds 30 -BackgroundCapture`.

During the capture window, keep the probe window in the foreground, type harmlessly on each keyboard, and move each mouse. The report records only the originating HID device name and an event count. It now adds GhostCorp logical seat labels using the target-PC hardware map: Seat 1 = `VID_0D62&PID_D96E` keyboard plus `VID_03F0&PID_2941` HP mouse; Seat 2 = `VID_046D&PID_C318` Logitech keyboard plus `VID_046D&PID_C077` Logitech mouse. The JSON includes per-device `seatId`/`seatLabel` and per-seat activity totals. This is application-level classification only: it does not route events into a different app, store typed characters or mouse coordinates, suppress input, reassign Windows devices, or isolate seats. On the owner's target PC, the probe successfully observed all four mapped devices: Logitech mouse `VID_046D&PID_C077` (573 events), HP mouse `VID_03F0&PID_2941` (370), primary keyboard `VID_0D62&PID_D96E` (2), and Logitech keyboard `VID_046D&PID_C318` (4). These counts are one 30-second capture, not a throughput benchmark.

For CI or a local compile check that does not open the capture window, run: `powershell -ExecutionPolicy Bypass -File .\\Test-GhostCorpRawInputDevices.ps1 -ValidateOnly`. This compiles the embedded C# Windows Raw Input form but does not test physical hardware. This is a diagnostic milestone only. Windows still sends input to the active interactive session; the probe does not create independent workstations.

## Read-only performance telemetry

Capture a resource snapshot during an idle baseline, then repeat during a dual-seat workload. Keep game settings and test scene identical. This collector does not change power plans, process priority, clocks, or device assignments.

    powershell -ExecutionPolicy Bypass -File .\\Measure-GhostCorpSeatPerformance.ps1 -DurationSeconds 300 -IntervalSeconds 2 -ProcessName YourGameProcess

It writes CSV and JSON reports to `Desktop\\GhostCorp-Benchmarks` by default. GPU engine counters are best-effort and may not be exposed by every driver. This is system telemetry, not an FPS benchmark; record average FPS, 1% lows and frame-time percentiles with a dedicated benchmark tool for both baseline and dual-seat runs.

## Run the complete safe test suite on the target PC

From the repository root in an interactive Windows PowerShell 5.1 session:

    powershell -ExecutionPolicy Bypass -File .\tools\windows-multiseat\Invoke-GhostCorpMultiseatTestSuite.ps1

The suite runs script/profile validation, compiles the Raw Input probe, captures read-only OS and hardware diagnostics, inventories present keyboards/mice/audio endpoints, media controllers and monitors, adds a detailed audio-endpoint/GPU-adapter/monitor JSON inventory, and runs a timed background Raw Input capture (exercise all four physical devices during that window). It writes a timestamped JSON summary and diagnostics to Desktop\GhostCorp-Multiseat-TestSuite. Add -IncludePerformance for a timed CPU/memory/GPU-engine telemetry sample; supply -ProcessName YourGameProcess to include that process. This is resource telemetry, not an FPS benchmark.

The suite still reports independent seat isolation, separate Windows sessions, input suppression/redirection, independent audio routing, and per-seat GPU assignment as BLOCKED because those capabilities are not implemented. The new audio/GPU diagnostic improves inventory only; it does not claim or apply routing. A PASS from inventory or Raw Input detection must never be interpreted as proof of multiseat isolation.

## Automated virtual validation

The repository includes `tests/windows-multiseat/Test-GhostCorpMultiseat.ps1` and `.github/workflows/multiseat-windows.yml`. The hosted Windows workflow parses the PowerShell scripts, tests valid and duplicate-device profile validation, and compiles the embedded C# Raw Input form using `-ValidateOnly`. It does not open the capture window or test physical keyboards/mice, input routing, multi-session behavior, drivers, audio routing, GPU scheduling, or game performance. This validates script syntax and profile rules only; it does not emulate Windows input routing, multi-session behavior, device drivers, audio routing, GPU scheduling, or game performance. Check the pull request's Actions checks for the actual run result.

Run the same checks locally from the repository root:

    powershell -ExecutionPolicy Bypass -File .\\tests\\windows-multiseat\\Test-GhostCorpMultiseat.ps1

## Current limitations

- The GUI and profile tools are draft/configuration tools only. Audio endpoint inventory is now distinguished from underlying media-controller PnP devices; no audio routing is applied.
- Keyboard/mouse reassignment, independent Windows sessions, USB/audio routing, signed drivers, activation/rollback and a production installer are not implemented.
- Same-account mode is explicitly non-isolated.
- The Raw Input probe has been executed successfully on the target PC and observed all four mapped HID devices. Other PowerShell tools and the graphical editor still require target-machine execution.
- Do not install unsigned drivers or change Secure Boot, Memory Integrity, BIOS, registry or power limits for this prototype.


### Updating and launching the probe

Run `Update-GhostCorpRawInputProbe.ps1` from the feature branch to remove the known obsolete temporary copy, download the current probe into `%LOCALAPPDATA%\GhostCorp\DualSeat`, validate that the expected command-line switches are present, and launch it. Add `-BackgroundCapture` to observe input while another window is foreground. The updater replaces only its own installed probe and the known old temp filename; it does not delete unrelated files.

The updater is user-invoked. It does not grant ChatGPT persistent or unattended access to the PC. I can update the GitHub source; the PC receives those changes the next time the user runs the updater. No remote shell, hidden service, or always-on access is installed.
