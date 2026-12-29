"""Persistent, provenance-aware service bookmarks for Jarvis.

Bookmarks are public entry points only. They never represent an authenticated
provider connection and never store credentials or session material.
"""
from __future__ import annotations

import re
import threading
from urllib.parse import urlsplit, urlunsplit

from app.sqlite_locking import locked

_ALLOWED_CATEGORIES = frozenset({
    "sign_in", "dashboard", "developer_portal", "api_docs", "quota_pricing",
    "status", "support", "marketplace", "repository", "reference",
})
_CONTROL = re.compile(r"[\x00-\x20\x7f]")


class BookmarkError(ValueError):
    """A bookmark does not meet the public-entry-point policy."""


def _canonical_public_https(value: str, field: str) -> str:
    if len(value) > 2048 or _CONTROL.search(value):
        raise BookmarkError(f"{field} is too long or contains unsupported characters")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise BookmarkError(f"{field} is malformed") from exc
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise BookmarkError(f"{field} must be an absolute HTTPS URL")
    if parsed.username or parsed.password or port not in (None, 443):
        raise BookmarkError(f"{field} must not contain credentials or a custom port")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost") or "." not in host:
        raise BookmarkError(f"{field} must identify a public host")
    return urlunsplit(("https", host, parsed.path or "/", parsed.query, ""))


def normalize_bookmark(item: dict) -> dict:
    if not isinstance(item, dict):
        raise BookmarkError("bookmark must be an object")
    title = str(item.get("title") or "").strip()
    provider = str(item.get("provider") or "").strip()
    category = str(item.get("category") or "reference").strip().lower()
    url = str(item.get("url") or "").strip()
    purpose = str(item.get("purpose") or "").strip()
    if not title or len(title) > 120:
        raise BookmarkError("title must contain 1 to 120 characters")
    if not provider or len(provider) > 80:
        raise BookmarkError("provider must contain 1 to 80 characters")
    if category not in _ALLOWED_CATEGORIES:
        raise BookmarkError("unsupported bookmark category")
    if not purpose or len(purpose) > 500:
        raise BookmarkError("purpose must contain 1 to 500 characters")
    canonical = _canonical_public_https(url, "bookmark URL")
    source_url = str(item.get("source_url") or canonical).strip()
    source_url = _canonical_public_https(source_url, "source_url")
    return {
        "bookmark_id": str(item.get("bookmark_id") or "").strip()[:80],
        "title": title,
        "provider": provider,
        "category": category,
        "url": canonical,
        "purpose": purpose,
        "source_url": source_url,
        "verified_at": str(item.get("verified_at") or "").strip()[:40],
        "tags": sorted({str(tag).strip().lower()[:40] for tag in item.get("tags", [])
                        if isinstance(tag, str) and tag.strip()})[:20],
        "connection_state": "BOOKMARK_ONLY",
    }


class BookmarkRegistry:
    def __init__(self, connection, lock=None):
        self.conn = connection
        # Reuse the owning store's lock when sharing its SQLite connection.
        self._lock = lock or threading.RLock()
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS service_bookmarks (
              bookmark_id TEXT PRIMARY KEY,
              title TEXT NOT NULL,
              provider TEXT NOT NULL,
              category TEXT NOT NULL,
              url TEXT NOT NULL,
              purpose TEXT NOT NULL,
              source_url TEXT NOT NULL,
              verified_at TEXT NOT NULL DEFAULT '',
              tags TEXT NOT NULL DEFAULT '[]',
              connection_state TEXT NOT NULL DEFAULT 'BOOKMARK_ONLY',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            )
        """)
        self.conn.commit()

    @locked
    def upsert(self, item: dict) -> dict:
        import json
        import secrets
        from datetime import datetime, timezone

        clean = normalize_bookmark(item)
        if not clean["bookmark_id"]:
            clean["bookmark_id"] = "bookmark_" + secrets.token_urlsafe(9)
        now = datetime.now(timezone.utc).isoformat()
        existing = self.conn.execute(
            "SELECT created_at FROM service_bookmarks WHERE bookmark_id=?",
            (clean["bookmark_id"],),
        ).fetchone()
        created = existing["created_at"] if existing else now
        self.conn.execute("""
            INSERT INTO service_bookmarks
            (bookmark_id,title,provider,category,url,purpose,source_url,verified_at,
             tags,connection_state,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(bookmark_id) DO UPDATE SET
              title=excluded.title, provider=excluded.provider,
              category=excluded.category, url=excluded.url,
              purpose=excluded.purpose, source_url=excluded.source_url,
              verified_at=excluded.verified_at, tags=excluded.tags,
              updated_at=excluded.updated_at
        """, (clean["bookmark_id"], clean["title"], clean["provider"],
              clean["category"], clean["url"], clean["purpose"], clean["source_url"],
              clean["verified_at"], json.dumps(clean["tags"]), "BOOKMARK_ONLY",
              created, now))
        self.conn.commit()
        return self.get(clean["bookmark_id"])

    @locked
    def get(self, bookmark_id: str) -> dict | None:
        import json
        row = self.conn.execute(
            "SELECT * FROM service_bookmarks WHERE bookmark_id=?", (bookmark_id,)
        ).fetchone()
        if not row:
            return None
        item = dict(row)
        try:
            tags = json.loads(item["tags"])
            item["tags"] = tags if isinstance(tags, list) else []
        except (TypeError, ValueError):
            item["tags"] = []
        return item

    @locked
    def delete(self, bookmark_id: str) -> bool:
        cur = self.conn.execute(
            "DELETE FROM service_bookmarks WHERE bookmark_id=?", (bookmark_id,)
        )
        self.conn.commit()
        return cur.rowcount == 1

    @locked
    def search(self, query: str = "", provider: str = "",
               category: str = "", limit: int = 100) -> list[dict]:
        import json
        if type(limit) is not int or not 1 <= limit <= 200:
            raise BookmarkError("limit must be between 1 and 200")
        clauses, params = [], []
        for field, value in (("provider", provider), ("category", category)):
            if value:
                clauses.append(f"LOWER({field})=LOWER(?)")
                params.append(value.strip())
        if query:
            clauses.append("(LOWER(title) LIKE ? OR LOWER(purpose) LIKE ? OR LOWER(url) LIKE ? OR LOWER(tags) LIKE ?)")
            needle = "%" + query.strip().lower()[:100] + "%"
            params.extend([needle] * 4)
        sql = "SELECT * FROM service_bookmarks"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY provider,title LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(sql, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["tags"] = json.loads(item["tags"])
            except (TypeError, ValueError):
                item["tags"] = []
            result.append(item)
        return result
