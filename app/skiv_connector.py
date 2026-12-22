"""Read-only Skiv (formerly Muse.ai) library adapter for GhostCorp.

The API key is read only from the backend environment. This router never
uploads, edits, deletes, shares, or changes visibility of Skiv assets.
"""
from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query

SKIV_API_BASE = "https://api.skiv.com"


class SkivNotConfigured(Exception):
    pass


class SkivUnauthorized(Exception):
    pass


class SkivUnavailable(Exception):
    pass


class SkivClient:
    def __init__(self, api_key: str | None = None):
        self._api_key = api_key if api_key is not None else os.environ.get("SKIV_API_KEY", "")

    @property
    def configured(self) -> bool:
        return bool(self._api_key.strip())

    def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        if not self.configured:
            raise SkivNotConfigured
        try:
            response = httpx.get(
                SKIV_API_BASE + path,
                headers={"Key": self._api_key},
                params=params,
                timeout=8.0,
                follow_redirects=False,
            )
        except httpx.RequestError as exc:
            raise SkivUnavailable from exc
        if response.status_code == 401:
            raise SkivUnauthorized
        if response.status_code >= 400:
            raise SkivUnavailable
        try:
            return response.json()
        except ValueError as exc:
            raise SkivUnavailable from exc

    def videos(self, limit: int = 50) -> list[dict]:
        data = self._get("/api/files/videos")
        if not isinstance(data, list):
            raise SkivUnavailable
        items = []
        for raw in data[:limit]:
            if not isinstance(raw, dict):
                continue
            svid = str(raw.get("svid", ""))
            visibility = str(raw.get("visibility") or "unknown")
            items.append({
                "svid": svid,
                "watch_url": (
                    "https://skiv.com/v/" + quote(svid, safe="")
                    if svid and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", svid) and visibility != "hidden"
                    else None
                ),
                "title": str(raw.get("title") or raw.get("filename") or "Untitled"),
                "description": str(raw.get("description") or "")[:500],
                "visibility": visibility,
                "duration": raw.get("duration"),
                "width": raw.get("width"),
                "height": raw.get("height"),
                "size": raw.get("size"),
                "tcreated": raw.get("tcreated"),
                "media": str(raw.get("media") or "video"),
                "ingesting": bool(raw.get("ingesting", False)),
                "views": raw.get("views"),
            })
        return items

    def collections(self) -> list[dict]:
        data = self._get("/api/files/collections")
        if not isinstance(data, list):
            raise SkivUnavailable
        items = []
        for raw in data:
            if not isinstance(raw, dict):
                continue
            videos = raw.get("videos")
            items.append({
                "scid": str(raw.get("scid", "")),
                "name": str(raw.get("name") or "Untitled collection"),
                "path": str(raw.get("path") or ""),
                "visibility": str(raw.get("visibility") or "unknown"),
                "video_count": len(videos) if isinstance(videos, list) else 0,
            })
        return items

    def transcript(self, video_id: str) -> str:
        data = self._get("/api/files/i/speech/" + video_id)
        if not isinstance(data, list):
            raise SkivUnavailable
        parts = []
        for row in data[:50000]:
            if not isinstance(row, (list, tuple)) or len(row) < 3:
                continue
            word = row[2]
            if not isinstance(word, str) or not word:
                continue
            if word == "\n":
                if parts and not parts[-1].endswith("\n"):
                    parts.append("\n")
            else:
                if parts and not parts[-1].endswith((" ", "\n")):
                    parts.append(" ")
                parts.append(word)
        return "".join(parts)[:200000]

    def search(self, query: str) -> list[dict]:
        data = self._get("/api/search", {"q": query})
        if not isinstance(data, list):
            raise SkivUnavailable
        results = []
        for raw in data[:50]:
            if not isinstance(raw, (list, tuple)) or len(raw) < 2:
                continue
            video_id, times = raw[0], raw[1]
            if not isinstance(video_id, str) or not video_id:
                continue
            safe_times = []
            if isinstance(times, list):
                for value in times[:100]:
                    if isinstance(value, (int, float)) and 0 <= value <= 86400:
                        safe_times.append(float(value))
            results.append({"svid": video_id, "timestamps": safe_times})
        return results


def build_skiv_router(require_admin, client: SkivClient | None = None):
    router = APIRouter(prefix="/api/skiv", tags=["Skiv media vault"])
    skiv = client or SkivClient()

    def translate_error(exc: Exception) -> HTTPException:
        if isinstance(exc, SkivNotConfigured):
            return HTTPException(503, "Skiv is not connected: configure SKIV_API_KEY in the backend secret manager")
        if isinstance(exc, SkivUnauthorized):
            return HTTPException(502, "Skiv rejected the configured API key; check or rotate it in the backend secret manager")
        return HTTPException(502, "Skiv API is temporarily unavailable")

    @router.get("/status", dependencies=[Depends(require_admin)])
    def status():
        return {
            "provider": "skiv",
            "previous_name": "muse.ai",
            "configured": skiv.configured,
            "mode": "read_only",
            "capabilities": ["list_videos", "list_collections", "search_owned_videos", "read_transcript"] if skiv.configured else [],
            "writes_enabled": False,
        }

    @router.get("/videos", dependencies=[Depends(require_admin)])
    def videos(limit: int = Query(50, ge=1, le=100)):
        try:
            return {"items": skiv.videos(limit)}
        except (SkivNotConfigured, SkivUnauthorized, SkivUnavailable) as exc:
            raise translate_error(exc) from exc

    @router.get("/collections", dependencies=[Depends(require_admin)])
    def collections():
        try:
            return {"items": skiv.collections()}
        except (SkivNotConfigured, SkivUnauthorized, SkivUnavailable) as exc:
            raise translate_error(exc) from exc

    @router.get("/videos/{svid}/transcript", dependencies=[Depends(require_admin)])
    def transcript(svid: str):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", svid):
            raise HTTPException(422, "invalid Skiv video ID")
        try:
            return {"svid": svid, "transcript": skiv.transcript(svid)}
        except (SkivNotConfigured, SkivUnauthorized, SkivUnavailable) as exc:
            raise translate_error(exc) from exc

    @router.get("/search", dependencies=[Depends(require_admin)])
    def search(q: str = Query(min_length=2, max_length=200)):
        try:
            return {"query": q, "items": skiv.search(q)}
        except (SkivNotConfigured, SkivUnauthorized, SkivUnavailable) as exc:
            raise translate_error(exc) from exc

    return router
