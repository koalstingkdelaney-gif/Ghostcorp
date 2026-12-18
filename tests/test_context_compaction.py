import pytest

from app.context_compaction import CompactionError, compact_messages, estimate_tokens


def test_compaction_keeps_pinned_and_most_recent_in_original_order():
    messages = [
        {"role": "user", "content": "old context " * 8},
        {"role": "system", "content": "owner policy", "pinned": True, "priority": 10},
        {"role": "assistant", "content": "middle " * 8},
        {"role": "user", "content": "latest"},
    ]
    result = compact_messages(messages, max_tokens=12)
    assert result["messages"] == [
        {"role": "system", "content": "owner policy"},
        {"role": "user", "content": "latest"},
    ]
    assert result["omitted_message_count"] == 2
    assert result["source_records_modified"] is False
    assert result["summary_generated"] is False


def test_pinned_context_cannot_be_silently_dropped():
    with pytest.raises(CompactionError, match="pinned context"):
        compact_messages(
            [{"role": "system", "content": "must keep", "pinned": True}],
            max_tokens=1,
        )


def test_compaction_is_deterministic_and_reports_omitted_fingerprint():
    messages = [{"role": "user", "content": "one"}, {"role": "assistant", "content": "two"}]
    first = compact_messages(messages, max_tokens=3)
    second = compact_messages(messages, max_tokens=3)
    assert first == second
    assert len(first["omitted_content_sha256"]) == 64


@pytest.mark.parametrize("messages,budget", [
    ([{"role": "root", "content": "bad"}], 100),
    ([{"role": "user", "content": "x" * 40001}], 100),
    ([{"role": "user", "content": "ok", "pinned": "yes"}], 100),
    ([{"role": "user", "content": "ok"}], 0),
])
def test_invalid_inputs_fail_closed(messages, budget):
    with pytest.raises(CompactionError):
        compact_messages(messages, max_tokens=budget)


def test_token_estimate_uses_utf8_bytes():
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("éé") == 1
