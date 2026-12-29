"""Persistent, provenance-aware service bookmarks for Jarvis.

Bookmarks are public entry points only. They never represent an authenticated
provider connection and never store credentials or session material.
"""
from __future__ import annotations

import ipaddress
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
    if (host == "localhost" or host.endswith((".localhost", ".local", ".lan",
                                               ".internal", ".home.arpa"))
            or "." not in host):
        raise BookmarkError(f"{field} must identify a public host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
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


DEFAULT_BOOKMARKS = (
    ("google-account", "Google Account", "Google", "sign_in", "https://myaccount.google.com/",
     "Account security and sign-in settings", ["google", "identity"]),
    ("google-signin", "Google Sign-In", "Google", "sign_in", "https://accounts.google.com/",
     "Official Google authentication entry point", ["google", "identity"]),
    ("google-cloud-console", "Google Cloud Console", "Google", "dashboard", "https://console.cloud.google.com/",
     "Cloud projects, APIs and resource administration", ["google", "cloud"]),
    ("google-cloud-free", "Google Cloud Free Program", "Google", "quota_pricing", "https://cloud.google.com/free",
     "Published free-tier terms and quotas", ["google", "cloud", "pricing"]),
    ("google-developers", "Google for Developers", "Google", "developer_portal", "https://developers.google.com/",
     "Official developer documentation index", ["google", "developers"]),
    ("google-ai-studio", "Google AI Studio", "Google", "dashboard", "https://aistudio.google.com/",
     "Gemini model experimentation and API setup", ["google", "ai"]),
    ("google-ai-docs", "Google AI for Developers", "Google", "api_docs", "https://ai.google.dev/",
     "Gemini API documentation", ["google", "ai", "api"]),
    ("google-calendar-api", "Google Calendar API", "Google", "api_docs", "https://developers.google.com/calendar/api",
     "Calendar API documentation and integration reference", ["google", "calendar", "api"]),
    ("github", "GitHub", "GitHub", "sign_in", "https://github.com/",
     "Source control and repository account", ["github", "engineering"]),
    ("github-marketplace", "GitHub Marketplace", "GitHub", "marketplace", "https://github.com/marketplace",
     "Discover GitHub Apps and developer integrations", ["github", "apps"]),
    ("github-developer-settings", "GitHub Developer Settings", "GitHub", "dashboard", "https://github.com/settings/developers",
     "Manage OAuth apps and developer settings", ["github", "oauth"]),
    ("cloudflare-dashboard", "Cloudflare Dashboard", "Cloudflare", "dashboard", "https://dash.cloudflare.com/",
     "Cloudflare account and service administration", ["cloudflare", "infrastructure"]),
    ("cloudflare-docs", "Cloudflare Developers", "Cloudflare", "api_docs", "https://developers.cloudflare.com/",
     "Cloudflare API and product documentation", ["cloudflare", "api"]),
    ("vercel-dashboard", "Vercel Dashboard", "Vercel", "dashboard", "https://vercel.com/dashboard",
     "Vercel projects and deployments", ["vercel", "hosting"]),
    ("vercel-docs", "Vercel Documentation", "Vercel", "api_docs", "https://vercel.com/docs",
     "Vercel platform and API documentation", ["vercel", "api"]),
    ("supabase-dashboard", "Supabase Dashboard", "Supabase", "dashboard", "https://supabase.com/dashboard",
     "Supabase projects and database administration", ["supabase", "database"]),
    ("supabase-docs", "Supabase Documentation", "Supabase", "api_docs", "https://supabase.com/docs",
     "Supabase platform and API documentation", ["supabase", "api"]),
    ("render-dashboard", "Render Dashboard", "Render", "dashboard", "https://dashboard.render.com/",
     "Render service and deployment administration", ["render", "hosting"]),
    ("render-docs", "Render Documentation", "Render", "api_docs", "https://render.com/docs",
     "Render platform documentation", ["render", "api"]),
    ("huggingface", "Hugging Face", "Hugging Face", "repository", "https://huggingface.co/",
     "Model and dataset hub", ["models", "datasets"]),
    ("ollama", "Ollama", "Ollama", "reference", "https://ollama.com/",
     "Local model runtime and model library", ["models", "local-inference"]),
    ("openrouter", "OpenRouter", "OpenRouter", "dashboard", "https://openrouter.ai/",
     "Model routing provider and API entry point", ["models", "api"]),
    ("qdrant-docs", "Qdrant Documentation", "Qdrant", "api_docs", "https://qdrant.tech/documentation/",
     "Vector search and database documentation", ["memory", "vector"]),
    ("langfuse-docs", "Langfuse Documentation", "Langfuse", "api_docs", "https://langfuse.com/docs",
     "LLM tracing, evaluation and observability documentation", ["observability", "evaluation"]),
)


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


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
    def seed_defaults(self) -> int:
        """Insert curated public entry points without overwriting owner edits."""
        inserted = 0
        for bookmark_id, title, provider, category, url, purpose, tags in DEFAULT_BOOKMARKS:
            cur = self.conn.execute("""
                INSERT OR IGNORE INTO service_bookmarks
                (bookmark_id,title,provider,category,url,purpose,source_url,verified_at,
                 tags,connection_state,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """, (bookmark_id, title, provider, category, url, purpose, url, "",
                  __import__("json").dumps(tags), "BOOKMARK_ONLY", _now_iso(), _now_iso()))
            inserted += cur.rowcount
        self.conn.commit()
        return inserted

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
