import json

import pytest

from browser_worker.muse_worker import is_allowed_muse_url, load_task, validate_prompt


@pytest.mark.parametrize("url", [
    "https://muse.ai/",
    "https://app.muse.ai/chat",
    "https://www.muse.ai/",
])
def test_allows_https_muse_hosts(url):
    assert is_allowed_muse_url(url)


@pytest.mark.parametrize("url", [
    "http://muse.ai/",
    "https://muse.ai.evil.example/",
    "https://evil-muse.ai/",
    "https://example.com/",
    "javascript:alert(1)",
])
def test_rejects_non_muse_or_insecure_hosts(url):
    assert not is_allowed_muse_url(url)


def test_validates_and_loads_bounded_task(tmp_path):
    task = tmp_path / "task.json"
    task.write_text(json.dumps({
        "task_id": "muse-task-01",
        "prompt": "Research public documentation and summarize the findings."
    }))
    assert load_task(task) == (
        "muse-task-01",
        "Research public documentation and summarize the findings."
    )


def test_rejects_missing_or_unsafe_task_id(tmp_path):
    task = tmp_path / "task.json"
    task.write_text(json.dumps({"task_id": "../secret", "prompt": "A valid prompt."}))
    with pytest.raises(ValueError):
        load_task(task)


def test_rejects_oversized_prompt():
    with pytest.raises(ValueError):
        validate_prompt("x" * 12_001)


def test_rejects_non_string_prompt():
    with pytest.raises(ValueError):
        validate_prompt({"run": "arbitrary command"})
