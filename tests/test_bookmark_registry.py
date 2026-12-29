import sqlite3

import pytest

from app.bookmark_registry import BookmarkError, BookmarkRegistry, normalize_bookmark


def sample(**overrides):
    item = {
        "bookmark_id": "google-calendar-docs",
        "title": "Google Calendar API",
        "provider": "Google",
        "category": "api_docs",
        "url": "https://developers.google.com/calendar/api",
        "purpose": "Official Calendar API documentation",
        "source_url": "https://developers.google.com/calendar/api",
        "verified_at": "2026-12-29",
        "tags": ["calendar", "google"],
    }
    item.update(overrides)
    return item


def test_bookmark_normalization_requires_https_and_public_host():
    normalized = normalize_bookmark(sample())
    assert normalized["connection_state"] == "BOOKMARK_ONLY"
    assert normalized["url"] == "https://developers.google.com/calendar/api"
    for url in (
        "http://example.com", "file:///etc/passwd", "https://localhost/admin",
        "https://user:pass@example.com/", "https://example.com:8443/",
        "https://127.0.0.1/", "https://192.168.1.20/", "https://host.local/",
    ):
        with pytest.raises(BookmarkError):
            normalize_bookmark(sample(url=url))


def test_bookmark_rejects_unknown_category_and_secret_like_url():
    with pytest.raises(BookmarkError):
        normalize_bookmark(sample(category="oauth_token"))
    with pytest.raises(BookmarkError):
        normalize_bookmark(sample(url="https://example.com/\nAuthorization:bearer"))


def test_bookmark_registry_upserts_and_searches_without_connection_claim(tmp_path):
    db = sqlite3.connect(str(tmp_path / "bookmarks.db"), check_same_thread=False)
    db.row_factory = sqlite3.Row
    registry = BookmarkRegistry(db)
    first = registry.upsert(sample())
    second = registry.upsert(sample(title="Google Calendar API Reference", tags=["calendar"]))
    assert first["bookmark_id"] == second["bookmark_id"]
    assert second["title"] == "Google Calendar API Reference"
    assert second["connection_state"] == "BOOKMARK_ONLY"
    assert len(registry.search("calendar", provider="Google")) == 1
    assert registry.search(category="sign_in") == []
    assert registry.get("missing") is None


def test_bookmark_search_limit_is_bounded(tmp_path):
    db = sqlite3.connect(str(tmp_path / "bookmarks.db"), check_same_thread=False)
    db.row_factory = sqlite3.Row
    registry = BookmarkRegistry(db)
    with pytest.raises(BookmarkError):
        registry.search(limit=201)


def test_bookmark_registry_migrates_existing_connection_without_breaking_capabilities(tmp_path):
    from app.platform_registry import PlatformRegistry
    registry = PlatformRegistry(str(tmp_path / "platform.db"))
    bookmarks = BookmarkRegistry(registry.conn)
    result = bookmarks.upsert(sample(bookmark_id="github-marketplace",
        provider="GitHub", url="https://github.com/marketplace"))
    assert result["connection_state"] == "BOOKMARK_ONLY"
    assert len(registry.capabilities()) == 12



def test_bookmark_registry_uses_shared_store_lock_and_rejects_unsafe_provenance(tmp_path):
    from threading import RLock
    shared_lock = RLock()
    db = sqlite3.connect(str(tmp_path / "shared.db"), check_same_thread=False)
    db.row_factory = sqlite3.Row
    registry = BookmarkRegistry(db, lock=shared_lock)
    assert registry._lock is shared_lock
    for source_url in ("http://example.com/source", "https://user:pass@example.com/",
                       "https://example.com:99999/"):
        with pytest.raises(BookmarkError):
            registry.upsert(sample(source_url=source_url))


def test_bookmark_registry_delete_is_idempotent(tmp_path):
    db = sqlite3.connect(str(tmp_path / "delete.db"), check_same_thread=False)
    db.row_factory = sqlite3.Row
    registry = BookmarkRegistry(db)
    registry.upsert(sample())
    assert registry.delete("google-calendar-docs") is True
    assert registry.delete("google-calendar-docs") is False


def test_default_bookmarks_seed_idempotently_without_overwriting_owner_edits(tmp_path):
    db = sqlite3.connect(str(tmp_path / "defaults.db"), check_same_thread=False)
    db.row_factory = sqlite3.Row
    registry = BookmarkRegistry(db)
    first_count = registry.seed_defaults()
    second_count = registry.seed_defaults()
    assert first_count >= 20
    assert second_count == 0
    google = registry.get("google-account")
    assert google["connection_state"] == "BOOKMARK_ONLY"
    registry.upsert({
        "bookmark_id": "google-account", "title": "Owner label",
        "provider": "Google", "category": "sign_in",
        "url": "https://myaccount.google.com/",
        "purpose": "Owner-customized description",
    })
    assert registry.seed_defaults() == 0
    assert registry.get("google-account")["title"] == "Owner label"
