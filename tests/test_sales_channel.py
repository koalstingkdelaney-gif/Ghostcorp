import pytest

from app.sales_channel import (
    SalesChannelCapabilities,
    UnsupportedSalesChannelOperation,
    require_channel_capability,
    validate_listing_payload,
)


class Channel:
    def __init__(self, capabilities):
        self.capabilities = capabilities


def test_channel_operations_are_disabled_by_default():
    channel = Channel(SalesChannelCapabilities(channel="example"))
    with pytest.raises(UnsupportedSalesChannelOperation):
        require_channel_capability(channel, "create_listing")


def test_channel_must_explicitly_advertise_listing_creation():
    channel = Channel(SalesChannelCapabilities(
        channel="example", create_listing=True
    ))
    require_channel_capability(channel, "create_listing")


def test_listing_payload_is_normalized():
    result = validate_listing_payload(
        title="  Helpful Template  ",
        description="A useful product description with enough detail for a customer.",
        price_minor=1200,
        currency="usd",
    )
    assert result["title"] == "Helpful Template"
    assert result["currency"] == "USD"


@pytest.mark.parametrize("price", [0, -1, True, 1.5])
def test_listing_rejects_invalid_price(price):
    with pytest.raises(ValueError, match="price_minor"):
        validate_listing_payload(
            title="Helpful Template",
            description="A useful product description with enough detail for a customer.",
            price_minor=price,
            currency="USD",
        )


def test_listing_rejects_unsupported_currency():
    with pytest.raises(ValueError, match="only USD"):
        validate_listing_payload(
            title="Helpful Template",
            description="A useful product description with enough detail for a customer.",
            price_minor=1200,
            currency="EUR",
        )


def test_unknown_channel_capability_is_rejected():
    channel = Channel(SalesChannelCapabilities(channel="example"))
    with pytest.raises(ValueError, match="unknown sales-channel"):
        require_channel_capability(channel, "bank_transfer")
