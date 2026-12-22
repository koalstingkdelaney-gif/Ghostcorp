# GhostCorp Windows Multiseat Companion

This folder is the Windows-side companion area for GhostCorp multiseat.

## Current scope
The first safe milestone is read-only inventory. It does not install drivers, alter BIOS/registry, create accounts, reassign devices, or claim independent Windows sessions.

Target hardware reported: Ryzen 5 5600G integrated Radeon, RX 6600 XT, 32 GB RAM, HP Erica8 / 89D8 motherboard. Main monitor is on RX 6600 XT; second monitor is on motherboard output and confirmed as integrated Radeon.

## Why ASTER is a behavioral reference
GhostCorp is implementing original code around publicly documented concepts: seat/device assignment, multi-display and multi-GPU mapping, independent keyboard/mouse and audio paths, startup/recovery, and clear compatibility feedback. No proprietary ASTER code or drivers are copied.

See ../../docs/architecture/GHOSTCORP_MULTIWORKSTATION.md for architecture, constraints, safety rules and acceptance tests.

## Account choice
A local Windows account is not a Microsoft account and does not require email registration. It is the Windows-native route to separate profile directories and ACLs. GhostCorp must ask first and explain this. If the owner refuses any second Windows account, shared-account mode may be explored but must be labelled non-isolated and may have application/cache collisions.

## Run diagnostics
Open PowerShell in this folder and run:

    powershell -ExecutionPolicy Bypass -File .\Get-GhostCorpSeatDiagnostics.ps1

The script is read-only and writes a timestamped report to the Desktop. Review the report before attempting configuration changes.