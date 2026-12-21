"""Fail-closed contract for future hosted-checkout and payout providers.

This module defines an integration boundary only. It does not process payments,
hold funds, create checkout sessions, or initiate payouts.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class CommerceProviderError(RuntimeError):
    """Base error for provider adapter failures."""


class UnsupportedProviderOperation(CommerceProviderError):
    """Raised when an adapter does not explicitly advertise an operation."""


@dataclass(frozen=True)
class ProviderCapabilities:
    provider: str
    hosted_checkout: bool = False
    payment_lookup: bool = False
    signed_webhooks: bool = False
    refund_lookup: bool = False
    dispute_lookup: bool = False
    balance_lookup: bool = False
    payout_request: bool = False
    payout_status: bool = False

    def __post_init__(self) -> None:
        if not self.provider or self.provider.strip().lower() != self.provider:
            raise ValueError("provider must be a non-empty lowercase identifier")
        if self.payout_request and not (self.balance_lookup and self.payout_status):
            raise ValueError(
                "payout requests require balance lookup and payout status support"
            )


@dataclass(frozen=True)
class ProviderPayment:
    provider: str
    payment_id: str
    status: str
    amount_minor: int
    currency: str


@dataclass(frozen=True)
class ProviderPayout:
    provider: str
    payout_id: str
    status: str
    amount_minor: int
    currency: str
    destination_label: str = ""


class CommerceProvider(Protocol):
    """Provider adapter contract; implementations own secure API credentials."""

    @property
    def capabilities(self) -> ProviderCapabilities: ...

    def create_hosted_checkout(
        self, *, order_id: str, amount_minor: int, currency: str,
        idempotency_key: str,
    ) -> dict[str, Any]: ...

    def retrieve_payment(self, payment_id: str) -> ProviderPayment: ...

    def verify_webhook(self, *, headers: dict[str, str], body: bytes) -> dict[str, Any]: ...

    def lookup_available_balance(self, currency: str) -> int: ...

    def request_payout(
        self, *, amount_minor: int, currency: str, destination_id: str,
        idempotency_key: str,
    ) -> ProviderPayout: ...

    def retrieve_payout(self, payout_id: str) -> ProviderPayout: ...


def require_capability(
    provider: CommerceProvider, capability: str
) -> None:
    """Fail closed unless the adapter explicitly advertises a known capability."""
    known = {
        "hosted_checkout", "payment_lookup", "signed_webhooks",
        "refund_lookup", "dispute_lookup", "balance_lookup",
        "payout_request", "payout_status",
    }
    if capability not in known:
        raise ValueError("unknown provider capability")
    capabilities = provider.capabilities
    if not getattr(capabilities, capability, False):
        raise UnsupportedProviderOperation(
            f"{capabilities.provider} does not support {capability}"
        )
