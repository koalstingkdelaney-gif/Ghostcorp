"""Provider-neutral sales-channel listing contract.

Listing operations are deliberately separate from payment processing. Adapters
must implement their own authorization, rate limits, idempotency and audit log.
This contract does not publish anything by itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class SalesChannelError(RuntimeError):
    """Base error for sales-channel adapter failures."""


class UnsupportedSalesChannelOperation(SalesChannelError):
    """Raised when a channel does not explicitly support an operation."""


@dataclass(frozen=True)
class SalesChannelCapabilities:
    channel: str
    create_listing: bool = False
    update_listing: bool = False
    pause_listing: bool = False
    listing_status: bool = False

    def __post_init__(self) -> None:
        if not self.channel or self.channel.strip().lower() != self.channel:
            raise ValueError("channel must be a non-empty lowercase identifier")


@dataclass(frozen=True)
class ListingResult:
    channel: str
    listing_id: str
    status: str
    url: str = ""


class SalesChannel(Protocol):
    @property
    def capabilities(self) -> SalesChannelCapabilities: ...

    def create_listing(
        self, *, product_id: str, title: str, description: str,
        price_minor: int, currency: str, idempotency_key: str,
    ) -> ListingResult: ...

    def update_listing(
        self, *, listing_id: str, title: str, description: str,
        price_minor: int, currency: str, idempotency_key: str,
    ) -> ListingResult: ...

    def pause_listing(self, listing_id: str) -> ListingResult: ...

    def retrieve_listing(self, listing_id: str) -> ListingResult: ...


def require_channel_capability(channel: SalesChannel, capability: str) -> None:
    known = {"create_listing", "update_listing", "pause_listing", "listing_status"}
    if capability not in known:
        raise ValueError("unknown sales-channel capability")
    if not getattr(channel.capabilities, capability, False):
        raise UnsupportedSalesChannelOperation(
            f"{channel.capabilities.channel} does not support {capability}"
        )


def validate_listing_payload(
    *, title: str, description: str, price_minor: int, currency: str,
) -> dict[str, Any]:
    title = title.strip()
    description = description.strip()
    currency = currency.upper()
    if not 4 <= len(title) <= 120:
        raise ValueError("title must be 4-120 characters")
    if not 40 <= len(description) <= 5000:
        raise ValueError("description must be 40-5000 characters")
    if not isinstance(price_minor, int) or isinstance(price_minor, bool) or price_minor <= 0:
        raise ValueError("price_minor must be a positive integer")
    if currency != "USD":
        raise ValueError("only USD listings are currently supported")
    return {"title": title, "description": description,
            "price_minor": price_minor, "currency": currency}
