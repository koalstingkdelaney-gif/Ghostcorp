"""Local FFmpeg render adapter for owner-authorized source files.

No network URLs, shell interpolation, or automatic publishing are supported.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

from .clipper import Candidate

_SAFE_STEM = re.compile(r"[^A-Za-z0-9._-]+")


class RenderError(RuntimeError):
    """A source or render operation failed a validation or tool check."""


def _safe_output_path(output_dir: str | Path, title: str) -> Path:
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    stem = _SAFE_STEM.sub("-", title.strip()).strip(".-_")[:80] or "clip"
    target = (root / f"{stem}.mp4").resolve()
    if target.parent != root:
        raise RenderError("output path escaped the configured directory")
    if target.exists():
        raise RenderError("output already exists; choose a new title")
    return target


def probe_media(source: str | Path, *, timeout: int = 20) -> dict:
    """Read local media metadata with ffprobe; never accepts a URL."""
    path = Path(source).expanduser()
    if not path.is_file() or path.is_symlink():
        raise RenderError("source must be an existing regular local file")
    executable = shutil.which("ffprobe")
    if not executable:
        raise RenderError("ffprobe is not installed")
    try:
        result = subprocess.run(
            [executable, "-v", "error", "-show_entries",
             "format=duration,size:stream=codec_type,codec_name,width,height",
             "-of", "json", str(path.resolve())],
            capture_output=True, text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RenderError("media probe timed out") from exc
    if result.returncode != 0:
        raise RenderError("ffprobe could not read the source media")
    try:
        metadata = json.loads(result.stdout)
        duration = float(metadata["format"]["duration"])
        size = int(metadata["format"]["size"])
        streams = metadata.get("streams", [])
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise RenderError("ffprobe returned incomplete media metadata") from exc
    if (not math.isfinite(duration) or duration <= 0 or size <= 0
            or not any(s.get("codec_type") == "video" for s in streams)):
        raise RenderError("source must contain a non-empty video stream")
    return {"duration_seconds": duration, "size_bytes": size, "streams": streams}


def build_ffmpeg_command(
    source: str | Path,
    output: str | Path,
    candidate: Candidate,
    *,
    ffmpeg: str = "ffmpeg",
) -> list[str]:
    """Build a shell-free, vertical MP4 render command for a validated clip."""
    src = Path(source).expanduser()
    dst = Path(output).expanduser()
    if not src.is_file() or src.is_symlink():
        raise RenderError("source must be an existing regular local file")
    if (not math.isfinite(candidate.start) or not math.isfinite(candidate.end)
            or candidate.start < 0 or candidate.end <= candidate.start):
        raise RenderError("clip time range is invalid")
    if candidate.end - candidate.start > 180:
        raise RenderError("clip exceeds the 180-second render limit")
    if dst.suffix.lower() != ".mp4":
        raise RenderError("output must use the .mp4 extension")
    if dst.exists() or dst.is_symlink():
        raise RenderError("output already exists or is a symlink")
    return [
        ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-n",
        "-i", str(src.resolve()), "-ss", f"{candidate.start:.3f}",
        "-t", f"{candidate.end - candidate.start:.3f}",
        "-map", "0:v:0", "-map", "0:a?",
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(dst),
    ]


def verify_rendered_media(output: str | Path, expected_duration: float) -> dict:
    """Reject a successful FFmpeg exit if the resulting MP4 is not fit for use."""
    metadata = probe_media(output)
    video = next((s for s in metadata["streams"] if s.get("codec_type") == "video"), None)
    if not video or video.get("codec_name") != "h264":
        raise RenderError("rendered file does not contain H.264 video")
    if video.get("width") != 1080 or video.get("height") != 1920:
        raise RenderError("rendered file is not 1080x1920")
    duration = metadata["duration_seconds"]
    if not math.isfinite(expected_duration) or abs(duration - expected_duration) > 1.0:
        raise RenderError("rendered duration does not match the requested clip")
    return metadata


def render_clip(
    source: str | Path,
    output_dir: str | Path,
    title: str,
    candidate: Candidate,
    *,
    timeout: int = 900,
) -> dict:
    """Render one local source window and return a verified output summary."""
    if not shutil.which("ffmpeg"):
        raise RenderError("ffmpeg is not installed")
    metadata = probe_media(source)
    if candidate.end > metadata["duration_seconds"]:
        raise RenderError("clip end exceeds source duration")
    target = _safe_output_path(output_dir, title)
    command = build_ffmpeg_command(source, target, candidate)
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        target.unlink(missing_ok=True)
        raise RenderError("render timed out") from exc
    if result.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        raise RenderError("FFmpeg render failed")
    try:
        rendered = verify_rendered_media(target, candidate.end - candidate.start)
    except RenderError:
        target.unlink(missing_ok=True)
        raise
    return {
        "output_path": str(target),
        "size_bytes": target.stat().st_size,
        "duration_seconds": rendered["duration_seconds"],
        "width": 1080,
        "height": 1920,
        "video_codec": "h264",
        "source_start": candidate.start,
        "source_end": candidate.end,
        "requires_human_review": True,
        "auto_publish": False,
    }
