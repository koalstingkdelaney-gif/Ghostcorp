import pytest

from app.commerce_provider import (
    ProviderCapabilities,
    UnsupportedProviderOperation,
    require_capability,
)


class Adapter:
    def __init__(self, capabilities):
        self.capabilities = capabilities


def test_capabilities_default_to_disabled():
    caps = ProviderCapabilities(provider="example")
    assert not caps.hosted_checkout
    assert not caps.payout_request
    assert not caps.payout_status


def test_payout_requires_balance_and_status_support():
    with pytest.raises(ValueError, match="payout requests require"):
        ProviderCapabilities(provider="example", payout_request=True)


def test_payout_is_available_only_when_explicitly_advertised():
    adapter = Adapter(ProviderCapabilities(
        provider="example",
        balance_lookup=True,
        payout_status=True,
        payout_request=True,
    ))
    require_capability(adapter, "payout_request")


def test_unsupported_operation_fails_closed():
    adapter = Adapter(ProviderCapabilities(provider="example"))
    with pytest.raises(UnsupportedProviderOperation):
        require_capability(adapter, "hosted_checkout")


def test_unknown_capability_is_rejected():
    adapter = Adapter(ProviderCapabilities(provider="example"))
    with pytest.raises(ValueError, match="unknown provider capability"):
        require_capability(adapter, "bank_login")
