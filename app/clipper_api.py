"""Owner-gated FastAPI integration for GhostCorp's local clipper primitives.

The API plans clips from supplied timestamped transcripts and renders only
relative paths inside an explicitly configured private source directory.
It does not ingest remote URLs, transcribe, queue background work, or publish.
"""
from __future__ import annotations

import math
import re
import shutil
import stat
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .clipper import Candidate, Segment, rank_candidates, render_plan, segments_to_srt
from .clipper_render import RenderError, probe_media, render_clip


class ClipSegmentIn(BaseModel):
    start: float = Field(ge=0, le=86_400)
    end: float = Field(gt=0, le=86_400)
    text: str = Field(min_length=1, max_length=4000)
    speaker: str = Field(default="", max_length=120)


class ClipPlanIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    segments: list[ClipSegmentIn] = Field(min_length=1, max_length=500)
    platforms: list[str] = Field(min_length=1, max_length=3)
    min_seconds: int = Field(default=20, ge=10, le=180)
    max_seconds: int = Field(default=60, ge=10, le=180)
    max_candidates: int = Field(default=10, ge=1, le=20)


class ClipRenderIn(BaseModel):
    source_name: str = Field(min_length=1, max_length=240)
    title: str = Field(min_length=1, max_length=120)
    start: float = Field(ge=0, le=86_400)
    end: float = Field(gt=0, le=86_400)


def _resolve_source(root: Path | None, source_name: str) -> Path:
    if root is None:
        raise HTTPException(503, "clipper source directory is not configured")
    if (not source_name or "\x00" in source_name or "\\" in source_name
            or source_name.startswith("/") or re.match(r"^[A-Za-z]:", source_name)):
        raise HTTPException(422, "source_name must be a relative path")
    parts = source_name.split("/")
    if any(part in {"", ".", ".."} or part.startswith(".") for part in parts):
        raise HTTPException(422, "source_name contains an unsafe path component")
    try:
        root_info = root.lstat()
    except OSError as exc:
        raise HTTPException(503, "clipper source directory is unavailable") from exc
    if (not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode)
            or stat.S_IMODE(root_info.st_mode) & 0o077):
        raise HTTPException(503, "clipper source directory must be a private real directory")
    current = root
    try:
        for index, part in enumerate(parts):
            current = current / part
            info = current.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise HTTPException(422, "source path must not contain symlinks")
            if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
                raise HTTPException(422, "source path parent must be a directory")
        resolved = current.resolve(strict=True)
    except FileNotFoundError as exc:
        raise HTTPException(404, "source media was not found") from exc
    except OSError as exc:
        raise HTTPException(422, "source path could not be opened safely") from exc
    if not stat.S_ISREG(info.st_mode) or not resolved.is_relative_to(root.resolve()):
        raise HTTPException(422, "source must be a regular file inside the clipper source directory")
    if info.st_nlink != 1:
        raise HTTPException(422, "source media must not be hard-linked")
    return resolved


def build_clipper_router(
    owner_gate: Callable,
    pause_gate: Callable,
    source_root: str | Path | None,
    output_root: str | Path | None,
) -> APIRouter:
    router = APIRouter(prefix="/api/clipper", tags=["Automated clipper"],
                       dependencies=[Depends(owner_gate)])
    source_dir = Path(source_root).expanduser().absolute() if source_root else None
    output_dir = Path(output_root).expanduser().absolute() if output_root else None

    @router.get("/status")
    def clipper_status():
        def private_directory(path):
            try:
                info = path.lstat()
                return (stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                        and not (stat.S_IMODE(info.st_mode) & 0o077))
            except OSError:
                return False

        source_ready = bool(source_dir and private_directory(source_dir))
        output_ready = bool(output_dir and private_directory(output_dir))
        return {
            "service": "GhostCorp automated clipper",
            "planner": "READY",
            "caption_formatter": "READY",
            "local_renderer": "READY" if shutil.which("ffmpeg") and shutil.which("ffprobe") else "BLOCKED_TOOLING",
            "source_directory": "READY" if source_ready else "NOT_CONFIGURED",
            "output_directory": "READY" if output_ready else "NOT_CONFIGURED",
            "transcription": "NOT_IMPLEMENTED",
            "background_worker": "NOT_CONFIGURED",
            "publishing": "DISABLED",
            "human_review_required": True,
            "paid_provider_enabled": False,
        }

    @router.post("/plan")
    def clipper_plan(payload: ClipPlanIn):
        pause_gate()
        try:
            segments = [Segment(**item.model_dump()) for item in payload.segments]
            candidates = rank_candidates(
                segments, min_seconds=payload.min_seconds,
                max_seconds=payload.max_seconds, max_candidates=payload.max_candidates,
            )
            plans = [
                {
                    "candidate": {
                        "start": item.start, "end": item.end, "score": item.score,
                        "transcript": item.transcript, "reasons": list(item.reasons),
                    },
                    "render_plan": render_plan(item, title=payload.title,
                                               platforms=payload.platforms),
                }
                for item in candidates
            ]
            return {
                "items": plans,
                "captions_srt": segments_to_srt(segments),
                "candidate_count": len(plans),
                "transcription_performed": False,
                "requires_human_review": True,
                "auto_publish": False,
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/render")
    def clipper_render(payload: ClipRenderIn):
        pause_gate()
        if output_dir is None:
            raise HTTPException(503, "clipper output directory is not configured")
        try:
            output_info = output_dir.lstat()
        except OSError as exc:
            raise HTTPException(503, "clipper output directory is unavailable") from exc
        if (not stat.S_ISDIR(output_info.st_mode) or stat.S_ISLNK(output_info.st_mode)
                or stat.S_IMODE(output_info.st_mode) & 0o077):
            raise HTTPException(503, "clipper output directory must be a private real directory")
        source = _resolve_source(source_dir, payload.source_name)
        try:
            if not math.isfinite(payload.start) or not math.isfinite(payload.end) or payload.end <= payload.start:
                raise RenderError("clip time range is invalid")
            metadata = probe_media(source)
            if metadata["size_bytes"] > 2_147_483_648:
                raise RenderError("source media exceeds the 2 GiB intake limit")
            candidate = Candidate(
                payload.start, payload.end, 0.0, "", ("owner-selected time range",)
            )
            if payload.end > metadata["duration_seconds"]:
                raise RenderError("clip end exceeds source duration")
            result = render_clip(source, output_dir, payload.title, candidate)
            result["source_name"] = payload.source_name
            return result
        except RenderError as exc:
            raise HTTPException(422, str(exc)) from exc

    return router
