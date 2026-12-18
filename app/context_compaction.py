"""Deterministic, privacy-preserving context compaction.

This creates a bounded view for a model request. It never edits or deletes the
source conversation or durable memory records, and it never calls a model.
Token counts are conservative estimates (four UTF-8 bytes per token).
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Iterable

ALLOWED_ROLES = {"system", "developer", "user", "assistant", "tool"}
MAX_MESSAGE_CHARS = 40_000
MAX_MESSAGES = 2_000


class CompactionError(ValueError):
    """Context cannot be compacted without violating a safety constraint."""


def estimate_tokens(text: str) -> int:
    """Return a conservative, deterministic token estimate."""
    return max(1, math.ceil(len(text.encode("utf-8")) / 4))


def compact_messages(
    messages: Iterable[dict],
    *,
    max_tokens: int,
    max_messages: int = MAX_MESSAGES,
) -> dict:
    """Select pinned and recent messages within a bounded request context.

    Each message requires role and content. Optional pinned=true messages are
    always retained; optional priority is an integer used only to order pinned
    messages. Original messages remain the caller's durable source of truth.
    """
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
        raise CompactionError("max_tokens must be a positive integer")
    if isinstance(max_messages, bool) or not isinstance(max_messages, int) or not 1 <= max_messages <= MAX_MESSAGES:
        raise CompactionError("max_messages must be between 1 and 2000")

    source = list(messages)
    if len(source) > MAX_MESSAGES:
        raise CompactionError("message count exceeds the compaction limit")

    normalized = []
    for index, item in enumerate(source):
        if not isinstance(item, dict):
            raise CompactionError("each message must be an object")
        role, content = item.get("role"), item.get("content")
        if role not in ALLOWED_ROLES or not isinstance(content, str):
            raise CompactionError("message role or content is invalid")
        if len(content) > MAX_MESSAGE_CHARS:
            raise CompactionError("message exceeds the per-message size limit")
        pinned = item.get("pinned", False)
        priority = item.get("priority", 0)
        if not isinstance(pinned, bool) or isinstance(priority, bool) or not isinstance(priority, int):
            raise CompactionError("pinned and priority metadata are invalid")
        normalized.append({
            "index": index,
            "message": {"role": role, "content": content},
            "pinned": pinned,
            "priority": priority,
            "tokens": estimate_tokens(content) + 4,
        })

    pinned = [entry for entry in normalized if entry["pinned"]]
    recent = [entry for entry in normalized if not entry["pinned"]]
    pinned.sort(key=lambda entry: (-entry["priority"], entry["index"]))
    recent.sort(key=lambda entry: entry["index"], reverse=True)

    selected = []
    used = 0
    for entry in pinned:
        if len(selected) >= max_messages or used + entry["tokens"] > max_tokens:
            raise CompactionError("pinned context exceeds the configured budget")
        selected.append(entry)
        used += entry["tokens"]

    for entry in recent:
        if len(selected) >= max_messages:
            break
        if used + entry["tokens"] <= max_tokens:
            selected.append(entry)
            used += entry["tokens"]

    selected.sort(key=lambda entry: entry["index"])
    selected_indexes = {entry["index"] for entry in selected}
    omitted = [entry for entry in normalized if entry["index"] not in selected_indexes]
    omitted_fingerprint = hashlib.sha256(
        json.dumps(
            [{"role": entry["message"]["role"], "content": entry["message"]["content"]}
             for entry in omitted],
            ensure_ascii=False, separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    return {
        "messages": [entry["message"] for entry in selected],
        "estimated_tokens": used,
        "budget_tokens": max_tokens,
        "source_message_count": len(normalized),
        "retained_message_count": len(selected),
        "omitted_message_count": len(omitted),
        "omitted_content_sha256": omitted_fingerprint,
        "source_records_modified": False,
        "summary_generated": False,
    }
