"""Owner-controlled Muse web-chat worker using local Playwright Chromium.

No remote browser vendor is used. The owner signs in once to a persistent local
browser profile. DOM selectors are explicit configuration because the Muse UI
may change and must not be guessed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

try:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright
except ImportError:  # allows pure validation tests without Playwright installed
    PlaywrightTimeoutError = TimeoutError
    sync_playwright = None


DEFAULT_PROFILE = Path.home() / ".ghostcorp" / "muse-browser-profile"
MAX_PROMPT_CHARS = 12_000
MAX_RESULT_CHARS = 100_000


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def is_allowed_muse_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower().rstrip(".")
        return parsed.scheme == "https" and (host == "muse.ai" or host.endswith(".muse.ai"))
    except (TypeError, ValueError):
        return False


def validate_prompt(prompt: object) -> str:
    if not isinstance(prompt, str):
        raise ValueError("task prompt must be a string")
    prompt = prompt.strip()
    if not 1 <= len(prompt) <= MAX_PROMPT_CHARS:
        raise ValueError(f"task prompt must contain 1 to {MAX_PROMPT_CHARS} characters")
    if "\x00" in prompt:
        raise ValueError("task prompt contains a null byte")
    return prompt


def load_task(path: Path) -> tuple[str, str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("task file must contain a JSON object")
    task_id = str(payload.get("task_id", "")).strip()
    if not task_id or len(task_id) > 100 or not re.fullmatch(r"[A-Za-z0-9_.:-]+", task_id):
        raise ValueError("task_id must be 1-100 safe identifier characters")
    return task_id, validate_prompt(payload.get("prompt"))


def required_selector(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is required; configure it for the current Muse chat UI")
    if len(value) > 500:
        raise RuntimeError(f"{name} is too long")
    return value


def run_login(profile_dir: Path, chat_url: str) -> None:
    if sync_playwright is None:
        raise RuntimeError("Install browser_worker/requirements.txt first")
    if not is_allowed_muse_url(chat_url):
        raise ValueError("Muse URL must use HTTPS on muse.ai or a subdomain")
    profile_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir), headless=False
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(chat_url, wait_until="domcontentloaded")
        print("Sign in directly in this browser window. Do not share credentials.")
        input("When signed in, press Enter here to close and save the local session...")
        context.close()


def run_task(profile_dir: Path, chat_url: str, task_id: str, prompt: str,
             output_path: Path, timeout_seconds: int) -> dict:
    if sync_playwright is None:
        raise RuntimeError("Install browser_worker/requirements.txt first")
    if not is_allowed_muse_url(chat_url):
        raise ValueError("Muse URL must use HTTPS on muse.ai or a subdomain")

    input_selector = required_selector("MUSE_CHAT_INPUT_SELECTOR")
    send_selector = required_selector("MUSE_SEND_BUTTON_SELECTOR")
    response_selector = required_selector("MUSE_RESPONSE_SELECTOR")
    profile_dir.mkdir(parents=True, exist_ok=True)
    started = utc_now()

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir), headless=True
        )
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(chat_url, wait_until="domcontentloaded", timeout=45_000)
            if not is_allowed_muse_url(page.url):
                raise RuntimeError("Navigation left the Muse domain; refusing to interact")
            composer = page.locator(input_selector).last
            composer.wait_for(state="visible", timeout=30_000)
            before_count = page.locator(response_selector).count()
            composer.fill(prompt)
            page.locator(send_selector).last.click()
            deadline = time.monotonic() + timeout_seconds
            answer = ""
            while time.monotonic() < deadline:
                if not is_allowed_muse_url(page.url):
                    raise RuntimeError("Muse navigation changed domains; stopping")
                responses = page.locator(response_selector)
                count = responses.count()
                if count > before_count:
                    candidate = responses.last.inner_text(timeout=2_000).strip()
                    if candidate and candidate != prompt:
                        answer = candidate[:MAX_RESULT_CHARS]
                        # Require a stable response over two polls to avoid capturing
                        # an incomplete streaming answer.
                        time.sleep(1.5)
                        stable = responses.last.inner_text(timeout=2_000).strip()
                        if stable == candidate:
                            break
                time.sleep(1)
            if not answer:
                raise TimeoutError("No completed assistant response detected before timeout")
            result = {
                "task_id": task_id,
                "status": "completed",
                "started_at": started,
                "completed_at": utc_now(),
                "url": page.url,
                "response": answer,
                "execution": "local_playwright",
                "remote_browser_vendor": None,
            }
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
            return result
        finally:
            context.close()


def watch_queue(queue_dir: Path, results_dir: Path, profile_dir: Path,
                chat_url: str, timeout_seconds: int, poll_seconds: int) -> None:
    """Continuously process JSON tasks dropped into queue_dir, one at a time."""
    queue_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    processed_dir = queue_dir / "processed"
    failed_dir = queue_dir / "failed"
    processed_dir.mkdir(exist_ok=True)
    failed_dir.mkdir(exist_ok=True)
    print(f"Watching {queue_dir} for Muse task JSON files. Press Ctrl+C to stop.")
    while True:
        pending = sorted(queue_dir.glob("*.json"))
        for task_path in pending:
            claimed_path = task_path.with_suffix(".working")
            try:
                # Atomic rename prevents two local worker processes from taking
                # the same task at the same time.
                task_path.rename(claimed_path)
                task_id, prompt = load_task(claimed_path)
                output_path = results_dir / f"{task_id}.result.json"
                if output_path.exists():
                    raise ValueError("result already exists for this task_id; refusing duplicate send")
                result = run_task(profile_dir, chat_url, task_id, prompt,
                                  output_path, timeout_seconds)
                claimed_path.rename(processed_dir / f"{claimed_path.stem}.json")
                print(json.dumps({"task_id": task_id, "status": result["status"]}))
            except Exception as exc:
                error = {
                    "source_file": task_path.name,
                    "status": "failed",
                    "error": str(exc)[:500],
                    "failed_at": utc_now(),
                }
                error_path = results_dir / f"{task_path.stem}.error.json"
                error_path.write_text(json.dumps(error, indent=2), encoding="utf-8")
                if claimed_path.exists():
                    claimed_path.rename(failed_dir / f"{claimed_path.stem}.json")
                print(json.dumps({"task_file": task_path.name, "status": "failed",
                                  "error": str(exc)[:200]}), file=sys.stderr)
        time.sleep(poll_seconds)


def main() -> int:
    parser = argparse.ArgumentParser(description="GhostCorp local Muse chat worker")
    parser.add_argument("--login", action="store_true", help="open a visible browser for owner sign-in")
    parser.add_argument("--task-file", type=Path)
    parser.add_argument("--output", type=Path, default=Path("muse-result.json"))
    parser.add_argument("--watch-dir", type=Path, help="continuously process JSON tasks from this directory")
    parser.add_argument("--results-dir", type=Path, default=Path("muse-results"))
    parser.add_argument("--poll-seconds", type=int, default=5)
    parser.add_argument("--chat-url", default=os.environ.get("MUSE_CHAT_URL", "https://muse.ai/"))
    parser.add_argument("--profile", type=Path, default=Path(os.environ.get("GHOSTCORP_MUSE_PROFILE", str(DEFAULT_PROFILE))))
    parser.add_argument("--timeout", type=int, default=int(os.environ.get("MUSE_RESPONSE_TIMEOUT_SECONDS", "180")))
    args = parser.parse_args()
    try:
        if args.login:
            run_login(args.profile, args.chat_url)
            return 0
        if not 10 <= args.timeout <= 900:
            raise ValueError("timeout must be between 10 and 900 seconds")
        if args.watch_dir:
            if not 1 <= args.poll_seconds <= 300:
                raise ValueError("poll interval must be between 1 and 300 seconds")
            watch_queue(args.watch_dir, args.results_dir, args.profile, args.chat_url,
                        args.timeout, args.poll_seconds)
            return 0
        if not args.task_file:
            parser.error("--task-file is required unless --login or --watch-dir is used")
        task_id, prompt = load_task(args.task_file)
        result = run_task(args.profile, args.chat_url, task_id, prompt, args.output, args.timeout)
        print(json.dumps({"task_id": task_id, "status": result["status"], "output": str(args.output)}))
        return 0
    except KeyboardInterrupt:
        print("muse-worker: stopped", file=sys.stderr)
        return 130
    except (ValueError, RuntimeError, TimeoutError, PlaywrightTimeoutError) as exc:
        print(f"muse-worker: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
