import json

import pytest

from scripts.build_ci_evidence import build_evidence, main


def valid_environment():
    return {
        "GITHUB_REPOSITORY": "koalstingkdelaney-gif/Ghostcorp",
        "GITHUB_SHA": "a" * 40,
        "GITHUB_REF": "refs/pull/122/merge",
        "GITHUB_WORKFLOW": "GhostCorp agency tests",
        "GITHUB_RUN_ID": "12345",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_SERVER_URL": "https://github.com",
        "TEST_RESULT": "success",
        "MESHTASTIC_RESULT": "success",
        "DEPENDENCY_AUDIT_RESULT": "success",
    }


def test_build_evidence_is_commit_linked_and_does_not_claim_deployment():
    evidence = build_evidence(valid_environment())

    assert evidence["commit_sha"] == "a" * 40
    assert evidence["run_url"].endswith("/actions/runs/12345")
    assert evidence["result"] == "success"
    assert set(evidence["jobs"].values()) == {"success"}
    assert evidence["deployment_status"] == "NOT_EVALUATED"


def test_build_evidence_rejects_missing_metadata():
    environment = valid_environment()
    del environment["GITHUB_RUN_ID"]

    with pytest.raises(ValueError, match="GITHUB_RUN_ID"):
        build_evidence(environment)


@pytest.mark.parametrize("bad_sha", ["abc", "g" * 40, ""])
def test_build_evidence_rejects_non_full_commit_sha(bad_sha):
    environment = valid_environment()
    environment["GITHUB_SHA"] = bad_sha

    with pytest.raises(ValueError, match="40-character"):
        build_evidence(environment)


def test_build_evidence_rejects_any_non_success_job():
    environment = valid_environment()
    environment["MESHTASTIC_RESULT"] = "failure"

    with pytest.raises(ValueError, match="meshtastic_contract"):
        build_evidence(environment)


def test_cli_writes_valid_json(tmp_path, monkeypatch):
    environment = valid_environment()
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    output = tmp_path / "build" / "ci-evidence.json"
    monkeypatch.setattr("sys.argv", ["build_ci_evidence", "--output", str(output)])

    assert main() == 0
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["repository"] == "koalstingkdelaney-gif/Ghostcorp"
    assert saved["deployment_status"] == "NOT_EVALUATED"
