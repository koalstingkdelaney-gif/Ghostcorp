"""Free-only OpenRouter adapter for GhostCorp's governed AI Hive.

Remote inference is disabled unless explicitly enabled and configured in the
deployment environment. This adapter accepts only OpenRouter model IDs ending
in ':free', permits public prompts only, and never executes model tool calls.
"""
from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx


MAX_MODELS_PER_RUN = 4
MAX_PROMPT_CHARS = 12_000
MAX_RESPONSE_BYTES = 1_000_000
FREE_MODEL_SUFFIX = ":free"


class OpenRouterPolicyError(ValueError):
    """A request violates GhostCorp's remote inference policy."""


class OpenRouterGateway:
    def __init__(self, *, enabled: bool | None = None, api_key: str | None = None,
                 timeout_seconds: int = 45, transport=None):
        self.enabled = (
            os.getenv("GHOSTCORP_OPENROUTER_ENABLED", "0").strip().lower()
            in {"1", "true", "yes", "on"}
        ) if enabled is None else bool(enabled)
        self.api_key = api_key if api_key is not None else os.getenv("OPENROUTER_API_KEY", "")
        self.timeout_seconds = max(5, min(int(timeout_seconds), 90))
        self.transport = transport

    def status(self) -> dict:
        configured = bool(self.api_key.strip())
        return {
            "provider": "openrouter",
            "enabled": self.enabled and configured,
            "configured": configured,
            "mode": "FREE_MODELS_ONLY",
            "credential_present": configured,
            "allowed_model_pattern": "*:free",
            "max_models_per_run": MAX_MODELS_PER_RUN,
            "privacy_classes": ["public"],
            "tool_execution": False,
            "paid_model_fallback": False,
            "paid_api_spend_usd": 0,
        }

    @staticmethod
    def _validate(prompt: str, model_ids: list[str], privacy_class: str) -> list[str]:
        if privacy_class != "public":
            raise OpenRouterPolicyError(
                "remote OpenRouter dispatch currently accepts public data only"
            )
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT_CHARS:
            raise OpenRouterPolicyError("prompt must be non-empty and within the size limit")
        if not isinstance(model_ids, list) or not 1 <= len(model_ids) <= MAX_MODELS_PER_RUN:
            raise OpenRouterPolicyError("select between 1 and 4 free model IDs")
        cleaned = []
        for model_id in model_ids:
            if (not isinstance(model_id, str) or len(model_id) > 180
                    or not model_id.strip() or not model_id.endswith(FREE_MODEL_SUFFIX)
                    or any(ord(c) < 33 or ord(c) == 127 for c in model_id)):
                raise OpenRouterPolicyError("only explicit OpenRouter :free model IDs are allowed")
            if model_id in cleaned:
                raise OpenRouterPolicyError("duplicate model IDs are not allowed")
            cleaned.append(model_id)
        return cleaned

    def _one(self, model_id: str, prompt: str) -> dict:
        started = time.monotonic()
        headers = {
            "Authorization": "Bearer " + self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "HTTP-Referer": os.getenv("GHOSTCORP_SITE_ORIGIN", "https://ghostcorpnet.com"),
            "X-OpenRouter-Title": "GhostCorp AI Hive",
        }
        body = {
            "model": model_id,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "max_tokens": 1200,
            "tools": [],
        }
        try:
            with httpx.Client(
                timeout=httpx.Timeout(self.timeout_seconds),
                follow_redirects=False,
                trust_env=False,
                transport=self.transport,
            ) as client:
                with client.stream(
                    "POST",
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=headers,
                    json=body,
                ) as response:
                    if response.status_code != 200:
                        # Never echo provider response bodies; they can contain
                        # request metadata or credential-adjacent diagnostics.
                        return {
                            "requested_model": model_id,
                            "status": "failed",
                            "error": "provider_request_failed",
                            "http_status": response.status_code,
                            "latency_ms": int((time.monotonic() - started) * 1000),
                        }
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        raw.extend(chunk)
                        if len(raw) > MAX_RESPONSE_BYTES:
                            return {
                                "requested_model": model_id,
                                "status": "failed",
                                "error": "provider_response_too_large",
                                "latency_ms": int((time.monotonic() - started) * 1000),
                            }
            import json
            payload = json.loads(raw)
            choices = payload.get("choices")
            message = choices[0].get("message") if isinstance(choices, list) and choices else None
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, str):
                raise ValueError("invalid model response")
            usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            return {
                "requested_model": model_id,
                "actual_model": str(payload.get("model") or model_id)[:180],
                "provider": "openrouter",
                "status": "completed",
                "content": content[:30000],
                "latency_ms": int((time.monotonic() - started) * 1000),
                "usage": {
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                    "total_tokens": usage.get("total_tokens"),
                },
                "tools_executed": False,
                "paid_api_spend_usd": 0,
            }
        except (httpx.HTTPError, ValueError, TypeError):
            return {
                "requested_model": model_id,
                "status": "failed",
                "error": "provider_transport_or_response_error",
                "latency_ms": int((time.monotonic() - started) * 1000),
            }

    def dispatch(self, *, prompt: str, model_ids: list[str],
                 privacy_class: str = "public") -> dict:
        if not self.enabled:
            raise OpenRouterPolicyError("OpenRouter inference is disabled")
        if not self.api_key.strip():
            raise OpenRouterPolicyError("OpenRouter API key is not configured")
        selected = self._validate(prompt, model_ids, privacy_class)
        results = [None] * len(selected)
        with ThreadPoolExecutor(max_workers=min(len(selected), MAX_MODELS_PER_RUN)) as pool:
            futures = {pool.submit(self._one, model_id, prompt): index
                       for index, model_id in enumerate(selected)}
            for future in as_completed(futures):
                results[futures[future]] = future.result()
        return {
            "status": "completed" if any(r and r["status"] == "completed" for r in results) else "failed",
            "provider": "openrouter",
            "dispatch_mode": "parallel",
            "privacy_class": privacy_class,
            "results": results,
            "result_count": len(results),
            "completed_count": sum(1 for r in results if r and r["status"] == "completed"),
            "failed_count": sum(1 for r in results if not r or r["status"] != "completed"),
            "paid_api_spend_usd": 0,
            "tools_executed": False,
        }
