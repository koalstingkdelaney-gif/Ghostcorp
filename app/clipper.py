"""Provider-neutral planning primitives for GhostCorp's short-form clipper.

This module does not download media, execute FFmpeg, call paid APIs, or publish.
It ranks transcript-backed candidate windows and emits a bounded render plan for
an explicitly configured media worker.
"""
from __future__ import annotations

import math
import re
import textwrap
from dataclasses import dataclass
from typing import Iterable

_WORD = re.compile(r"[\w']+", re.UNICODE)
_HOOK_TERMS = {
    "secret", "mistake", "truth", "why", "how", "never", "best", "worst",
    "changed", "learned", "surprising", "actually", "because", "result",
}
_NUMBER = re.compile(r"\b\d+(?:\.\d+)?%?\b")


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str
    speaker: str = ""

    def validate(self) -> None:
        if (not math.isfinite(self.start) or not math.isfinite(self.end)
                or self.start < 0 or self.end <= self.start):
            raise ValueError("segment timestamps must be finite, positive and increasing")
        if self.end - self.start > 120:
            raise ValueError("a transcript segment cannot exceed 120 seconds")
        if len(self.text) > 4000:
            raise ValueError("segment text is too long")


@dataclass(frozen=True)
class Candidate:
    start: float
    end: float
    score: float
    transcript: str
    reasons: tuple[str, ...]


def _score(text: str, duration: float) -> tuple[float, tuple[str, ...]]:
    words = _WORD.findall(text.lower())
    if not words:
        return 0.0, ("empty transcript",)
    reasons: list[str] = []
    score = 0.0
    if "?" in text:
        score += 1.5
        reasons.append("question or curiosity hook")
    hits = sorted(set(words) & _HOOK_TERMS)
    if hits:
        score += min(2.0, 0.5 * len(hits))
        reasons.append("hook language: " + ", ".join(hits[:4]))
    if _NUMBER.search(text):
        score += 1.0
        reasons.append("specific number or result")
    if any(x in text.lower() for x in ("but ", "however", "instead", "until")):
        score += 0.75
        reasons.append("contrast or turn")
    density = len(words) / max(duration, 1.0)
    if 1.2 <= density <= 3.5:
        score += 1.0
        reasons.append("speech density in a usable range")
    if text.rstrip().endswith((".", "!", "?", '"', "'")):
        score += 0.5
        reasons.append("complete thought")
    if len(words) < 18:
        score -= 1.0
        reasons.append("very short context")
    return round(score, 3), tuple(reasons)


def rank_candidates(
    segments: Iterable[Segment],
    *,
    min_seconds: int = 20,
    max_seconds: int = 60,
    max_candidates: int = 20,
) -> list[Candidate]:
    """Build deterministic transcript windows and rank them for editorial review."""
    if not 10 <= min_seconds <= max_seconds <= 180:
        raise ValueError("duration bounds must satisfy 10 <= min <= max <= 180")
    if not 1 <= max_candidates <= 100:
        raise ValueError("max_candidates must be between 1 and 100")
    items = sorted(segments, key=lambda s: (s.start, s.end))
    for item in items:
        item.validate()
    if any(items[i].start < items[i - 1].start for i in range(1, len(items))):
        raise ValueError("segments must be chronologically ordered")

    candidates: list[Candidate] = []
    for left in range(len(items)):
        text_parts: list[str] = []
        start = items[left].start
        for right in range(left, len(items)):
            end = items[right].end
            if end - start > max_seconds:
                break
            text_parts.append(items[right].text.strip())
            duration = end - start
            if duration < min_seconds:
                continue
            text = " ".join(part for part in text_parts if part)
            score, reasons = _score(text, duration)
            candidates.append(Candidate(start, end, score, text, reasons))

    # Prefer higher scores, then shorter clips, then earlier source positions.
    candidates.sort(key=lambda c: (-c.score, c.end - c.start, c.start))
    selected: list[Candidate] = []
    for candidate in candidates:
        if all(candidate.end <= old.start or candidate.start >= old.end for old in selected):
            selected.append(candidate)
        if len(selected) >= max_candidates:
            break
    return sorted(selected, key=lambda c: c.start)


def render_plan(candidate: Candidate, *, title: str, platforms: Iterable[str]) -> dict:
    """Return a safe, explicit render plan; publishing is never part of this plan."""
    allowed = {"youtube_shorts", "tiktok", "instagram_reels"}
    requested = list(dict.fromkeys(platforms))
    if not requested or any(platform not in allowed for platform in requested):
        raise ValueError("platforms must be selected from the supported short-form set")
    clean_title = " ".join(title.split())[:120]
    if not clean_title:
        raise ValueError("title is required")
    return {
        "title": clean_title,
        "source_start": candidate.start,
        "source_end": candidate.end,
        "duration_seconds": round(candidate.end - candidate.start, 3),
        "aspect_ratio": "9:16",
        "resolution": {"width": 1080, "height": 1920},
        "captions": {"enabled": True, "burn_in": False, "style": "review_required"},
        "audio_normalization": "target_lufs_minus_14",
        "platforms": requested,
        "candidate_score": candidate.score,
        "score_reasons": list(candidate.reasons),
        "requires_human_review": True,
        "auto_publish": False,
    }


def _srt_timestamp(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{millis:03d}"


def segments_to_srt(segments: Iterable[Segment], *, line_width: int = 42) -> str:
    """Convert timestamped transcript segments into deterministic SubRip text.

    This formats an existing transcript only; it does not perform speech
    recognition or claim that transcript wording has been verified.
    """
    if not 20 <= line_width <= 80:
        raise ValueError("line_width must be between 20 and 80")
    items = list(segments)
    for item in items:
        item.validate()
        if not item.text.strip():
            raise ValueError("caption segments must contain text")
    if any(items[i].start < items[i - 1].start for i in range(1, len(items))):
        raise ValueError("caption segments must be chronologically ordered")

    cues = []
    for index, item in enumerate(items, start=1):
        text = " ".join(item.text.split())
        if item.speaker.strip():
            text = f"{item.speaker.strip()}: {text}"
        lines = textwrap.wrap(text, width=line_width, break_long_words=True,
                              break_on_hyphens=False, replace_whitespace=True)
        cues.append(
            f"{index}\n{_srt_timestamp(item.start)} --> {_srt_timestamp(item.end)}"
            f"\n" + "\n".join(lines)
        )
    return "\n\n".join(cues) + ("\n" if cues else "")
