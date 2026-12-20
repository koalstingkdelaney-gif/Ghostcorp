"""Transparent lead scoring for GhostCorp customer pipeline.

Scores are prioritization hints, not claims that a prospect is vulnerable or
has consented to contact. Every point carries a human-readable reason.
"""

SERVICE_FIT = {
    "AI Website": ("website", 25),
    "AI Front Desk": ("front_desk", 25),
    "Property Video Walkthroughs": ("video", 20),
    "Playbook": ("playbook", 15),
    "Break-Test": ("breaktest", 15),
    "Cybersecurity Assessment": ("cybersecurity_assessment", 30),
    "AI Agent Security Review": ("ai_agent_security", 30),
    "API Security Assessment": ("api_security", 30),
    "Vulnerability Management": ("vulnerability_management", 25),
    "Security Automation": ("security_automation", 25),
}

SECURITY_SIGNALS = {
    "security_job_posting": ("public security hiring signal supplied by source (+10)", 10),
    "public_security_notice": ("public security notice supplied by source (+10)", 10),
    "technology_expansion": ("public technology expansion signal supplied by source (+5)", 5),
}

def score_lead(lead: dict) -> tuple[int, list[str]]:
    """Score fit from supplied facts; never infer a vulnerability or consent."""
    score = 0
    reasons: list[str] = []
    service = lead.get("service", "")
    if service in SERVICE_FIT:
        pts = SERVICE_FIT[service][1]
        score += pts
        reasons.append(f"matched service '{service}' (+{pts})")
    if lead.get("email"):
        score += 25
        reasons.append("business contact email supplied (+25); verification and contact permission remain unconfirmed")
    if lead.get("source_url"):
        score += 15
        reasons.append("source URL recorded for provenance (+15)")
    if lead.get("city"):
        score += 10
        reasons.append(f"known business location '{lead['city']}' (+10)")
    vertical = (lead.get("vertical") or "").lower()
    if vertical and vertical != "online":
        score += 10
        reasons.append(f"business vertical recorded: '{vertical}' (+10)")
    elif vertical == "online":
        score += 5
        reasons.append("online business (+5)")
    signal = (lead.get("public_signal_type") or "").strip()
    if signal in SECURITY_SIGNALS:
        description, pts = SECURITY_SIGNALS[signal]
        score += pts
        reasons.append(description)
    audit = lead.get("audit_obj") or {}
    findings = audit.get("findings", []) if isinstance(audit, dict) else []
    if findings:
        pts = min(15, 5 * len(findings))
        score += pts
        reasons.append(f"website audit recorded {len(findings)} finding(s) (+{pts}); findings require human verification")
    return min(score, 100), reasons
