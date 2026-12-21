import pytest

from app.commerce_orders import CommerceOrders, OrderError


def test_order_requires_checkout_and_verified_matching_payment():
    orders = CommerceOrders(":memory:")
    orders.create("order-001", "product-001", 2500)
    with pytest.raises(OrderError, match="invalid order state"):
        orders.mark_paid(
            "order-001", provider="example", payment_id="pay-001",
            verification_ref="evt-001", amount_minor=2500, currency="USD",
        )
    orders.mark_checkout_pending("order-001", "example")
    with pytest.raises(OrderError, match="does not match"):
        orders.mark_paid(
            "order-001", provider="other", payment_id="pay-001",
            verification_ref="evt-001", amount_minor=2500, currency="USD",
        )
    with pytest.raises(OrderError, match="amount or currency"):
        orders.mark_paid(
            "order-001", provider="example", payment_id="pay-001",
            verification_ref="evt-001", amount_minor=2499, currency="USD",
        )
    paid = orders.mark_paid(
        "order-001", provider="example", payment_id="pay-001",
        verification_ref="verified-event-001", amount_minor=2500, currency="USD",
    )
    assert paid["status"] == "PAID"
    assert paid["verification_ref"] == "verified-event-001"


def test_order_fulfillment_and_refund_are_state_limited():
    orders = CommerceOrders(":memory:")
    orders.create("order-002", "product-002", 900)
    orders.mark_checkout_pending("order-002", "example")
    orders.mark_paid(
        "order-002", provider="example", payment_id="pay-002",
        verification_ref="verified-event-002", amount_minor=900, currency="USD",
    )
    assert orders.mark_fulfilled("order-002")["status"] == "FULFILLED"
    assert orders.mark_refunded(
        "order-002", provider_refund_id="refund-002"
    )["status"] == "REFUNDED"
    with pytest.raises(OrderError, match="invalid order state"):
        orders.mark_fulfilled("order-002")


def test_duplicate_order_id_is_rejected():
    orders = CommerceOrders(":memory:")
    orders.create("order-003", "product-003", 500)
    with pytest.raises(OrderError, match="already exists"):
        orders.create("order-003", "product-003", 500)
