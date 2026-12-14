"""Free-first local model gateway with explicit privacy and task policy.

No cloud provider, paid API, remote endpoint, or model is enabled by default.
The first adapter is deliberately limited to a loopback Ollama-compatible API.
This module never receives secrets from task payloads and never executes tools.
"""
from __future__ import annotations

import json
import os
from urllib.parse import urlsplit
import httpx


ALLOWED_TASKS = {"research_summary", "classify", "code_review", "draft_internal"}
PRIVACY_CLASSES = {"public", "internal", "restricted", "financial"}
MAX_PROMPT_CHARS = 20000


class ModelPolicyError(ValueError):
    """A model request violates the local execution policy."""


def _local_endpoint(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
        if (parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or parsed.path not in ("", "/")
                or (port is not None and not 1 <= port <= 65535)
                or any(ord(c) < 33 or ord(c) == 127 for c in value)):
            raise ValueError()
        # Do not resolve localhost via DNS or a configured hosts-file override.
        host = "127.0.0.1" if parsed.hostname == "localhost" else parsed.hostname
        host = "[::1]" if host == "::1" else host
        return "http://" + host + (f":{port}" if port is not None else "")
    except (ValueError, TypeError) as exc:
        raise ModelPolicyError("only a loopback HTTP origin is permitted") from exc


class LocalModelGateway:
    def __init__(self, enabled: bool | None = None, endpoint: str | None = None,
                 model: str | None = None, timeout_seconds: int = 60, transport=None):
        self.enabled = (os.getenv("GHOSTCORP_LOCAL_MODEL_ENABLED", "0").lower()
                        in {"1", "true", "yes", "on"}) if enabled is None else bool(enabled)
        self.endpoint = _local_endpoint(
            endpoint or os.getenv("GHOSTCORP_OLLAMA_URL", "http://127.0.0.1:11434")
        )
        self.model = (model or os.getenv("GHOSTCORP_OLLAMA_MODEL", "")).strip()
        self.timeout_seconds = max(5, min(int(timeout_seconds), 120))
        self.transport = transport

    def status(self) -> dict:
        return {
            "mode": "LOCAL_OLLAMA",
            "enabled": self.enabled and bool(self.model),
            "configured": bool(self.model),
            "endpoint_scope": "loopback_only",
            "model": self.model if self.model else None,
            "paid_api_spend_usd": 0,
            "cloud_fallback": False,
            "tool_execution": False,
        }

    def generate(self, task_type: str, privacy_class: str, prompt: str,
                 max_output_tokens: int = 512) -> dict:
        if not isinstance(task_type, str) or task_type not in ALLOWED_TASKS:
            raise ModelPolicyError("task type is not approved for model execution")
        if not isinstance(privacy_class, str) or privacy_class not in PRIVACY_CLASSES:
            raise ModelPolicyError("unknown privacy classification")
        if privacy_class in {"restricted", "financial"}:
            raise ModelPolicyError("restricted and financial data are not eligible for model submission")
        if not self.enabled or not self.model:
            raise ModelPolicyError("local model gateway is disabled or not configured")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT_CHARS:
            raise ModelPolicyError("prompt must be non-empty and within the configured size limit")
        try:
            if isinstance(max_output_tokens, bool):
                raise ValueError()
            token_limit = max(32, min(int(max_output_tokens), 2048))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ModelPolicyError("invalid output token limit") from exc
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {"num_predict": token_limit},
        }).encode("utf-8")
        try:
            with httpx.Client(timeout=httpx.Timeout(self.timeout_seconds), follow_redirects=False,
                              trust_env=False, transport=self.transport) as client:
                with client.stream("POST", self.endpoint + "/api/chat", content=body,
                                   headers={"Content-Type": "application/json", "Accept-Encoding": "identity"}) as response:
                    if response.status_code != 200:
                        raise RuntimeError("local model service unavailable")
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        raw.extend(chunk)
                        if len(raw) > 2_000_000:
                            raise RuntimeError("local model response too large")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise RuntimeError("local model returned an invalid response")
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError("local model service request or response failed") from exc
        message = result.get("message") or {}
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise RuntimeError("local model returned an invalid response")
        return {
            "status": "completed",
            "provider": "local_ollama",
            "model": self.model,
            "content": content[:50000],
            "paid_api_spend_usd": 0,
            "tools_executed": False,
        }
