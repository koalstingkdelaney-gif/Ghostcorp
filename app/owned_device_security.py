"""Conservative baseline assessment for explicitly owner-authorized device inventory.

This module analyzes user-supplied inventory metadata only. It does not scan,
exploit, access, modify, or execute commands on any device.
"""
from datetime import date, datetime

SUPPORTED_PLATFORMS = {"android", "linux", "windows", "macos", "router", "other"}


def assess_owned_device(asset):
    if not isinstance(asset, dict):
        raise ValueError("asset must be a JSON object")
    if asset.get("authorized_owner") is not True:
        raise ValueError("explicit owner authorization is required")
    asset_id = asset.get("asset_id")
    platform = str(asset.get("platform", "")).lower()
    if not isinstance(asset_id, str) or not asset_id.strip():
        raise ValueError("asset_id is required")
    if platform not in SUPPORTED_PLATFORMS:
        raise ValueError("unsupported platform")
    findings = []

    def finding(code, severity, title, remediation):
        findings.append({
            "code": code,
            "severity": severity,
            "title": title,
            "remediation": remediation,
            "evidence": "USER_SUPPLIED_INVENTORY",
        })

    if asset.get("screen_lock") is False:
        finding("DEVICE-001", "high", "Screen lock is disabled",
                "Enable a strong PIN or password and biometric unlock where appropriate.")
    if asset.get("encryption_enabled") is False:
        finding("DEVICE-002", "high", "Device storage encryption is disabled",
                "Enable full-device encryption using the platform's supported settings.")
    if asset.get("automatic_updates") is False:
        finding("DEVICE-003", "medium", "Automatic security updates are disabled",
                "Enable supported security updates and verify the current patch level.")
    patch_date = asset.get("security_patch_date")
    if patch_date:
        try:
            parsed = date.fromisoformat(patch_date)
        except (TypeError, ValueError):
            raise ValueError("security_patch_date must use YYYY-MM-DD")
        age_days = (date.today() - parsed).days
        if age_days > 180:
            finding("DEVICE-004", "high", "Security patch is over 180 days old",
                    "Install the latest security update supported by the device vendor.")
        elif age_days > 90:
            finding("DEVICE-004", "medium", "Security patch is over 90 days old",
                    "Check for and install a newer vendor security update.")
    if platform == "android":
        if asset.get("developer_options_enabled") is True:
            finding("ANDROID-001", "low", "Developer options are enabled",
                    "Disable them when not needed; keep USB debugging off outside an authorized lab.")
        if asset.get("usb_debugging_enabled") is True:
            finding("ANDROID-002", "medium", "USB debugging is enabled",
                    "Turn off USB debugging when not actively using a trusted development computer.")
        if asset.get("unknown_app_sources_allowed") is True:
            finding("ANDROID-003", "medium", "Unknown app installation is allowed",
                    "Disable install permission for browsers and file managers when not needed.")
    if asset.get("backups_verified") is False:
        finding("DEVICE-005", "medium", "A restorable backup is not verified",
                "Create an encrypted backup and perform a test restore.")
    return {
        "asset_id": asset_id,
        "platform": platform,
        "assessment_type": "PASSIVE_INVENTORY_BASELINE",
        "finding_count": len(findings),
        "findings": findings,
        "limitations": [
            "Assessment uses self-reported inventory fields only.",
            "No live device scan, exploit test, or configuration change was performed."
        ]
    }
