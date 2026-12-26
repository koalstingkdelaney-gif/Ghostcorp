"""Append-only double-entry ledger. This records facts and never moves money."""
from __future__ import annotations
import hashlib
import json
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Iterable

from app.sqlite_locking import locked

class LedgerError(ValueError):
    pass

_ACCOUNT = re.compile(r"^[a-z][a-z0-9_.-]{1,79}$")

class CommerceLedger:
    def __init__(self, db_path: str):
        self._lock = threading.RLock()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS ledger_transactions (
          transaction_id TEXT PRIMARY KEY, source_ref TEXT NOT NULL UNIQUE,
          description TEXT NOT NULL, payload_sha256 TEXT NOT NULL, created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ledger_entries (
          entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
          transaction_id TEXT NOT NULL REFERENCES ledger_transactions(transaction_id),
          account TEXT NOT NULL, direction TEXT NOT NULL CHECK(direction IN ('DEBIT','CREDIT')),
          amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
          currency TEXT NOT NULL CHECK(currency = 'USD')
        );
        CREATE INDEX IF NOT EXISTS idx_ledger_entries_account ON ledger_entries(account,currency);
        """)
        self.conn.commit()

    @locked
    def post(self, *, source_ref: str, description: str, entries: Iterable[dict]) -> dict:
        if not isinstance(source_ref,str) or not 1 <= len(source_ref) <= 200:
            raise LedgerError("invalid source_ref")
        if not isinstance(description,str) or not 1 <= len(description.strip()) <= 500:
            raise LedgerError("invalid description")
        normalized = []
        for entry in entries:
            if not isinstance(entry,dict):
                raise LedgerError("each ledger entry must be an object")
            account, direction = entry.get("account"), entry.get("direction")
            amount, currency = entry.get("amount_minor"), entry.get("currency","USD")
            if not isinstance(account,str) or not _ACCOUNT.fullmatch(account):
                raise LedgerError("invalid account identifier")
            if direction not in {"DEBIT","CREDIT"}:
                raise LedgerError("direction must be DEBIT or CREDIT")
            if not isinstance(amount,int) or isinstance(amount,bool) or amount <= 0:
                raise LedgerError("amount_minor must be a positive integer")
            if currency != "USD":
                raise LedgerError("only USD ledger entries are supported")
            normalized.append({"account":account,"direction":direction,
                               "amount_minor":amount,"currency":currency})
        if len(normalized) < 2:
            raise LedgerError("a journal transaction requires at least two entries")
        debits = sum(e["amount_minor"] for e in normalized if e["direction"]=="DEBIT")
        credits = sum(e["amount_minor"] for e in normalized if e["direction"]=="CREDIT")
        if debits <= 0 or debits != credits:
            raise LedgerError("debits and credits must balance")
        canonical = json.dumps(normalized,sort_keys=True,separators=(",",":"))
        digest = hashlib.sha256((description.strip()+"|"+canonical).encode()).hexdigest()
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            old = self.conn.execute(
                "SELECT transaction_id,payload_sha256 FROM ledger_transactions WHERE source_ref=?",
                (source_ref,)).fetchone()
            if old:
                if old["payload_sha256"] != digest:
                    raise LedgerError("source_ref already exists with different accounting data")
                self.conn.commit()
                return self.get(old["transaction_id"])
            transaction_id = str(uuid.uuid4())
            self.conn.execute(
                """INSERT INTO ledger_transactions
                   (transaction_id,source_ref,description,payload_sha256,created_at)
                   VALUES(?,?,?,?,?)""",
                (transaction_id,source_ref,description.strip(),digest,int(time.time())))
            self.conn.executemany(
                """INSERT INTO ledger_entries
                   (transaction_id,account,direction,amount_minor,currency)
                   VALUES(?,?,?,?,?)""",
                [(transaction_id,e["account"],e["direction"],e["amount_minor"],e["currency"])
                 for e in normalized])
            self.conn.commit()
            return self.get(transaction_id)
        except Exception:
            self.conn.rollback()
            raise

    @locked
    def get(self, transaction_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM ledger_transactions WHERE transaction_id=?",
            (transaction_id,)).fetchone()
        if not row:
            return None
        entries = self.conn.execute(
            """SELECT account,direction,amount_minor,currency FROM ledger_entries
               WHERE transaction_id=? ORDER BY entry_id""",(transaction_id,)).fetchall()
        return {"transaction":dict(row),"entries":[dict(e) for e in entries]}

    @locked
    def account_balance_minor(self, account: str) -> int:
        rows = self.conn.execute(
            """SELECT direction,COALESCE(SUM(amount_minor),0) AS total
               FROM ledger_entries WHERE account=? AND currency='USD' GROUP BY direction""",
            (account,)).fetchall()
        totals = {r["direction"]:r["total"] for r in rows}
        return int(totals.get("DEBIT",0)-totals.get("CREDIT",0))
