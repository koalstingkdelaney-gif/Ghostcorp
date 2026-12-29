import pytest

from app.browser_policy import (
    BrowserPolicyError, authorize_browser_action, domain_matches,
    validate_browser_url,
)


@pytest.mark.parametrize("url", [
    "http://example.com", "file:///etc/passwd", "https://localhost/",
    "https://127.0.0.1/", "https://10.0.0.2/", "https://192.168.1.2/",
    "https://host.local/", "https://user:pass@example.com/",
    "https://example.com:444/", "https://example.com/\nheader",
])
def test_browser_policy_rejects_unsafe_navigation_targets(url):
    with pytest.raises(BrowserPolicyError):
        validate_browser_url(url)


def test_browser_policy_accepts_public_https_and_checks_exact_domain_boundaries():
    assert validate_browser_url("https://accounts.google.com/signin") == "https://accounts.google.com/signin"
    assert domain_matches("accounts.google.com", ["google.com"])
    assert domain_matches("google.com", ["google.com"])
    assert not domain_matches("google.com.attacker.example", ["google.com"])


def test_owner_handoff_blocks_agent_actions_but_allows_owner_verification():
    assert authorize_browser_action("enter_password", mode="OWNER_HANDOFF")["allowed"] is True
    assert authorize_browser_action("enter_mfa", mode="OWNER_HANDOFF")["allowed"] is True
    assert authorize_browser_action("click", mode="OWNER_HANDOFF")["allowed"] is False
    assert authorize_browser_action("read_page", mode="OWNER_HANDOFF")["allowed"] is False


def test_agent_control_allows_safe_actions_and_gates_consequential_actions():
    assert authorize_browser_action("observe", mode="AGENT_CONTROL")["allowed"] is True
    assert authorize_browser_action("navigate", mode="AGENT_CONTROL")["allowed"] is True
    payment = authorize_browser_action("payment", mode="AGENT_CONTROL")
    assert payment == {
        "allowed": False,
        "reason": "explicit owner approval is required for consequential actions",
        "approval_required": True,
    }
    assert authorize_browser_action("payment", mode="AGENT_CONTROL",
                                    owner_approved=True)["allowed"] is True


def test_closed_and_paused_sessions_fail_closed():
    assert not authorize_browser_action("click", mode="PAUSED")["allowed"]
    assert not authorize_browser_action("click", mode="CLOSED")["allowed"]
    assert not authorize_browser_action("run_shell", mode="AGENT_CONTROL")["allowed"]
