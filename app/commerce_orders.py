"""Idempotent commerce order state machine; provider verification stays external.

Only a trusted adapter/service layer should call mark_paid after verifying a
provider webhook or retrieving the payment directly from the provider.
This module never accepts card data or moves money.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from app.sqlite_locking import locked


class OrderError(ValueError):
    pass


class CommerceOrders:
    STATUSES = {"CREATED", "CHECKOUT_PENDING", "PAID", "FULFILLED", "REFUNDED", "DISPUTED"}

    def __init__(self, db_path: str):
        self._lock = threading.RLock()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS commerce_orders (
          order_id TEXT PRIMARY KEY,
          product_id TEXT NOT NULL,
          amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
          currency TEXT NOT NULL CHECK(currency = 'USD'),
          status TEXT NOT NULL,
          provider TEXT NOT NULL DEFAULT '',
          provider_payment_id TEXT NOT NULL DEFAULT '',
          verification_ref TEXT NOT NULL DEFAULT '',
          created_at INTEGER NOT NULL,
          updated_at INTEGER NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_commerce_provider_payment
          ON commerce_orders(provider, provider_payment_id)
          WHERE provider_payment_id <> '';
        """)
        self.conn.commit()

    @locked
    def create(self, order_id: str, product_id: str, amount_minor: int) -> dict:
        if not isinstance(order_id, str) or not 3 <= len(order_id) <= 120:
            raise OrderError("invalid order_id")
        if not isinstance(product_id, str) or not 1 <= len(product_id) <= 120:
            raise OrderError("invalid product_id")
        if not isinstance(amount_minor, int) or isinstance(amount_minor, bool) or amount_minor <= 0:
            raise OrderError("amount_minor must be a positive integer")
        now = int(time.time())
        try:
            self.conn.execute(
                """INSERT INTO commerce_orders
                   (order_id,product_id,amount_minor,currency,status,created_at,updated_at)
                   VALUES(?,?,?,'USD','CREATED',?,?)""",
                (order_id, product_id, amount_minor, now, now),
            )
            self.conn.commit()
        except sqlite3.IntegrityError as exc:
            raise OrderError("order_id already exists") from exc
        return self.get(order_id)

    @locked
    def get(self, order_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM commerce_orders WHERE order_id=?",
                                (order_id,)).fetchone()
        return dict(row) if row else None

    @locked
    def mark_checkout_pending(self, order_id: str, provider: str) -> dict:
        if not provider or provider.strip().lower() != provider:
            raise OrderError("provider must be a lowercase identifier")
        self._require(order_id, {"CREATED"})
        self.conn.execute(
            "UPDATE commerce_orders SET status='CHECKOUT_PENDING',provider=?,updated_at=? WHERE order_id=?",
            (provider, int(time.time()), order_id),
        )
        self.conn.commit()
        return self.get(order_id)

    @locked
    def mark_paid(self, order_id: str, *, provider: str, payment_id: str,
                  verification_ref: str, amount_minor: int, currency: str) -> dict:
        order = self._require(order_id, {"CHECKOUT_PENDING"})
        if provider != order["provider"]:
            raise OrderError("payment provider does not match checkout provider")
        if not payment_id or not verification_ref:
            raise OrderError("provider payment and verification references are required")
        if amount_minor != order["amount_minor"] or currency.upper() != order["currency"]:
            raise OrderError("verified payment amount or currency does not match order")
        self.conn.execute(
            """UPDATE commerce_orders SET status='PAID',provider_payment_id=?,
               verification_ref=?,updated_at=? WHERE order_id=?""",
            (payment_id, verification_ref, int(time.time()), order_id),
        )
        self.conn.commit()
        return self.get(order_id)

    @locked
    def mark_fulfilled(self, order_id: str) -> dict:
        self._require(order_id, {"PAID"})
        self.conn.execute(
            "UPDATE commerce_orders SET status='FULFILLED',updated_at=? WHERE order_id=?",
            (int(time.time()), order_id),
        )
        self.conn.commit()
        return self.get(order_id)

    @locked
    def mark_refunded(self, order_id: str, *, provider_refund_id: str) -> dict:
        self._require(order_id, {"PAID", "FULFILLED", "DISPUTED"})
        if not provider_refund_id:
            raise OrderError("provider refund reference is required")
        self.conn.execute(
            "UPDATE commerce_orders SET status='REFUNDED',updated_at=? WHERE order_id=?",
            (int(time.time()), order_id),
        )
        self.conn.commit()
        return self.get(order_id)

    @locked
    def mark_disputed(self, order_id: str) -> dict:
        self._require(order_id, {"PAID", "FULFILLED"})
        self.conn.execute(
            "UPDATE commerce_orders SET status='DISPUTED',updated_at=? WHERE order_id=?",
            (int(time.time()), order_id),
        )
        self.conn.commit()
        return self.get(order_id)

    def _require(self, order_id: str, statuses: set[str]) -> dict:
        order = self.get(order_id)
        if not order:
            raise LookupError("order not found")
        if order["status"] not in statuses:
            raise OrderError("invalid order state transition")
        return order
