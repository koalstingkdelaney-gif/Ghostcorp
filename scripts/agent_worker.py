"""Independent, least-privilege GhostCorp agent worker.

Run this on an always-on host alongside a local Ollama instance. The phone is
not involved. A machine token is supplied only through the worker host's
environment, never embedded in Spectre or committed to source control.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.model_gateway import LocalModelGateway, ModelPolicyError

LOG = logging.getLogger("ghostcorp.worker")
STOP = False


def _stop(_signum, _frame):
    global STOP
    STOP = True


class Worker:
    def __init__(self):
        self.api = os.environ["GHOSTCORP_API_URL"].rstrip("/")
        self.token = os.environ["GHOSTCORP_MACHINE_TOKEN"]
        if not self.api.startswith("https://") and not (
            self.api.startswith("http://127.0.0.1") or self.api.startswith("http://localhost")
        ):
            raise ValueError("GHOSTCORP_API_URL must use HTTPS except for loopback development")
        self.poll = max(2, min(int(os.getenv("GHOSTCORP_WORKER_POLL_SECONDS", "5")), 60))
        self.gateway = LocalModelGateway(
            enabled=True,
            endpoint=os.getenv("GHOSTCORP_OLLAMA_URL", "http://127.0.0.1:11434"),
            model=os.environ.get("GHOSTCORP_OLLAMA_MODEL", ""),
        )
        if not self.gateway.status()["enabled"]:
            raise ValueError("Set GHOSTCORP_OLLAMA_MODEL and ensure local Ollama is running")

    def request(self, path, method="GET", payload=None, authenticated=True):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if authenticated:
            headers["Authorization"] = "Bearer " + self.token
        req = Request(self.api + path, data=data, headers=headers, method=method)
        with urlopen(req, timeout=20) as response:
            raw = response.read(1_000_000)
        return json.loads(raw.decode("utf-8")) if raw else {}

    def start(self):
        self.request("/api/lifecycle/transition", "POST", {
            "target": "WORKING", "goal": "Independent governed task processing",
            "reason": "Worker process started with configured local model",
        })
        LOG.info("Worker authenticated and entered WORKING state")

    def process_one(self):
        task = self.request("/api/runtime/claim", "POST")
        if task.get("outcome") == "no_matching_task" or not task:
            return False
        task_id = task["task_id"]
        payload = task.get("payload") or {}
        try:
            result = self.gateway.generate(
                task_type=task["task_type"],
                privacy_class=payload.get("privacy_class", "internal"),
                prompt=payload.get("prompt", ""),
                max_output_tokens=payload.get("max_output_tokens", 512),
            )
            self.request(f"/api/runtime/tasks/{task_id}/complete", "POST", {
                "lease_token": task["lease_token"],
                "result": {
                    "status": "completed",
                    "provider": result["provider"],
                    "model": result["model"],
                    "content": result["content"],
                    "paid_api_spend_usd": 0,
                    "tools_executed": False,
                },
            })
            LOG.info("Completed task_id=%s task_type=%s", task_id, task["task_type"])
        except (ModelPolicyError, HTTPError, URLError, TimeoutError, ValueError):
            # Do not expose prompt contents or credentials in logs. The lease
            # expires and the durable queue applies its bounded retry policy.
            LOG.exception("Task processing failed; lease will expire task_id=%s", task_id)
            raise
        return True

    def run(self):
        self.start()
        delay = self.poll
        while not STOP:
            try:
                worked = self.process_one()
                self.request("/api/world/heartbeat", "POST", {
                    "zone": "operations", "activity": "processing" if worked else "idle",
                })
                delay = self.poll
                if not worked:
                    time.sleep(self.poll)
            except (HTTPError, URLError, TimeoutError, ValueError, KeyError):
                LOG.exception("Worker cycle failed; retrying")
                time.sleep(delay)
                delay = min(delay * 2, 60)


def main():
    logging.basicConfig(
        level=os.getenv("GHOSTCORP_WORKER_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    Worker().run()


if __name__ == "__main__":
    main()
