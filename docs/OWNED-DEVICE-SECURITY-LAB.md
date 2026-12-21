# GhostCorp Owned-Device Security Lab

**Status:** passive inventory assessment foundation implemented; no live device scanning, exploitation, APK integration, or device modification is implemented.

## Purpose

Give the owner a lawful security workspace for devices they own or are explicitly authorized to assess. The product should help inventory assets, define test scope, identify weaknesses, explain safe validation steps, track remediation, and verify that fixes worked.

## Current executable component

- `app/owned_device_security.py` evaluates user-supplied inventory metadata.
- `tests/test_owned_device_security.py` checks authorization gating and baseline findings.
- It can flag missing screen lock, encryption, updates, stale Android security patches, enabled USB debugging, unknown-app installation permission, and unverified backups.
- Findings are labeled `USER_SUPPLIED_INVENTORY`; they are not represented as live scan results.

## Required workflow before active testing

1. Add a device with owner/authorized-operator attestation and a unique asset ID.
2. Record make, model, OS version, patch date, and the exact device or lab network in scope.
3. Choose a test profile: passive inventory, configuration review, or operator-approved active test.
4. Show the exact actions and expected impact before any active test.
5. Require an explicit per-run confirmation for active tests.
6. Rate-limit tests, log every action, stop on scope mismatch, and provide a kill switch.
7. Store findings and remediation steps; retest only the same authorized asset.
8. Never place device passwords, private keys, tokens, or customer data in logs or reports.

## Allowed product direction

- Android security posture checks and app-permission review.
- Review of exported configuration files and user-provided logs.
- TLS and certificate checks against explicitly registered GhostCorp-owned services.
- Router hardening checklist and review of owner-exported configuration.
- Safe lab exercises using intentionally vulnerable local virtual machines or test apps.
- Guided use of standard platform developer tools on a device physically controlled by the owner.
- Remediation guidance, evidence snapshots, and regression checks.

## Out of scope

No stealth installation, persistence, credential theft, bypassing device locks, spyware, covert microphone/camera access, exfiltration, destructive payloads, unauthorized wireless interception, or testing third-party devices. No scan of a network just because it is reachable; the exact target and permission must be recorded first.

## APK integration contract

The Spectre app should expose an Owner Security Lab section with:
- Asset inventory and authorization status.
- Scope and test-profile summary.
- Findings grouped by severity with evidence provenance.
- Remediation instructions and retest history.
- A visible stop control and audit log for every active operation.

Do not mark the feature as integrated into the APK until Android UI, backend authorization, device permission handling, and end-to-end tests are implemented and verified.

## Run the current passive assessor

Create a local JSON inventory record (do not include passwords, tokens, private keys, or personal files), then run:

```bash
python scripts/assess_owned_device.py --inventory ./my-device-inventory.json --output ./security-findings.json
```

The input must include `authorized_owner: true`, a unique `asset_id`, and a supported `platform`. Optional fields include `screen_lock`, `encryption_enabled`, `automatic_updates`, `security_patch_date`, `developer_options_enabled`, `usb_debugging_enabled`, `unknown_app_sources_allowed`, and `backups_verified`. This is a baseline checklist based on supplied facts, not a live penetration test.
