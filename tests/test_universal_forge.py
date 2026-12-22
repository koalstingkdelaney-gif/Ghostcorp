import json
import time

import pytest

from app.universal_forge import ForgeStore, evaluate_repository


def repo(**overrides):
    item = {
        "full_name": "sample/project", "html_url": "https://github.com/sample/project",
        "description": "sample", "default_branch": "main", "stargazers_count": 12,
        "license": {"spdx_id": "MIT"}, "archived": False, "disabled": False,
        "pushed_at": time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime()),
    }
    item.update(overrides)
    return item


def test_evaluator_marks_approved_license_but_is_not_a_security_scan():
    result = evaluate_repository(repo())
    assert result["license_status"] == "ALLOWLISTED_NEEDS_COMPATIBILITY_REVIEW"
    assert result["eligible_for_sandbox_review"] is True
    assert result["security_status"] == "METADATA_TRIAGE_ONLY"


def test_evaluator_blocks_archived_and_unknown_license():
    archived = evaluate_repository(repo(archived=True))
    unknown = evaluate_repository(repo(license={"spdx_id": "NOASSERTION"}))
    assert archived["eligible_for_sandbox_review"] is False
    assert "ARCHIVED_REPOSITORY" in archived["risk_flags"]
    assert unknown["eligible_for_sandbox_review"] is False


def test_capability_requires_discovered_repository(tmp_path):
    store = ForgeStore(str(tmp_path / "forge.db"))
    with pytest.raises(LookupError):
        store.add_capability("sample/project", "vector-search", "vector search")
    store.save_repository(repo(), evaluate_repository(repo()))
    store.add_capability("sample/project", "vector-search", "vector search")
    assert store.capabilities()[0]["capability"] == "vector-search"


def test_build_request_requires_allowlisted_repo_and_owner_approval(tmp_path):
    store = ForgeStore(str(tmp_path / "forge.db"))
    store.save_repository(repo(), evaluate_repository(repo()))
    with pytest.raises(ValueError, match="unsupported build profile"):\n        store.create_build("sample/project", "ruby")\n    build_id = store.create_build("sample/project", "python")
    build = store.builds()[0]
    assert build["id"] == build_id
    assert build["status"] == "AWAITING_OWNER_APPROVAL"
    assert build["result"] == {}


def test_build_rejects_unknown_profile_and_unlicensed_repo(tmp_path):
    store = ForgeStore(str(tmp_path / "forge.db"))
    store.save_repository(repo(license={"spdx_id": "NOASSERTION"}), evaluate_repository(repo(license={"spdx_id": "NOASSERTION"})))
    with pytest.raises(ValueError, match="not eligible"):
        store.create_build("sample/project", "python")
