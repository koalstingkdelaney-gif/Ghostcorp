from app.scoring import score_lead


def test_security_services_are_supported_and_explained():
    for service in (
        "Cybersecurity Assessment",
        "AI Agent Security Review",
        "API Security Assessment",
        "Vulnerability Management",
        "Security Automation",
    ):
        score, reasons = score_lead({"service": service})
        assert score >= 25
        assert any(service in reason for reason in reasons)


def test_public_security_signal_adds_only_a_bounded_explained_score():
    score, reasons = score_lead({
        "service": "AI Agent Security Review",
        "public_signal_type": "security_job_posting",
    })
    assert score == 40
    assert any("public security hiring signal" in reason for reason in reasons)


def test_unknown_signal_does_not_increase_score():
    score, reasons = score_lead({
        "service": "API Security Assessment",
        "public_signal_type": "secret_internal_scan",
    })
    assert score == 30
    assert not any("signal" in reason for reason in reasons)


def test_email_is_not_misrepresented_as_verified_or_consent():
    score, reasons = score_lead({"email": "security@example.org"})
    assert score == 25
    assert any("verification and contact permission remain unconfirmed" in reason for reason in reasons)


def test_score_is_bounded_and_audit_findings_need_verification():
    score, reasons = score_lead({
        "service": "Cybersecurity Assessment",
        "email": "security@example.org",
        "source_url": "https://example.org/security",
        "city": "Connersville",
        "vertical": "technology",
        "public_signal_type": "public_security_notice",
        "audit_obj": {"findings": ["header", "tls", "forms", "links"]},
    })
    assert score == 100
    assert any("require human verification" in reason for reason in reasons)
