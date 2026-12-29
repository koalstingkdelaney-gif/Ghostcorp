"""Create a validated, commit-linked manifest for a successful CI run."""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

_REQUIRED_ENV = (
    "GITHUB_REPOSITORY",
    "GITHUB_SHA",
    "GITHUB_REF",
    "GITHUB_WORKFLOW",
    "GITHUB_RUN_ID",
    "GITHUB_RUN_ATTEMPT",
    "GITHUB_SERVER_URL",
    "TEST_RESULT",
    "MESHTASTIC_RESULT",
    "DEPENDENCY_AUDIT_RESULT",
)
_JOB_ENV = {
    "test": "TEST_RESULT",
    "meshtastic_contract": "MESHTASTIC_RESULT",
    "dependency_audit": "DEPENDENCY_AUDIT_RESULT",
}
_SCOPE = [
    "Ruff undefined-name checks",
    "pytest suite",
    "backend container build",
    "persistent-volume container health smoke test",
    "mocked Meshtastic adapter contract tests",
    "pip-audit dependency advisory scan",
]


def build_evidence(environment: dict[str, str]) -> dict:
    """Build evidence only when every required job passed and metadata is valid."""
    missing = [key for key in _REQUIRED_ENV if key not in environment or environment[key] is None]
    if missing:
        raise ValueError(f"Missing required CI environment: {', '.join(missing)}")

    commit_sha = environment["GITHUB_SHA"]
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit_sha):
        raise ValueError("GITHUB_SHA must be a full 40-character commit SHA")

    for key in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"):
        if not environment[key].isdigit():
            raise ValueError(f"{key} must be numeric")

    jobs = {name: environment[key] for name, key in _JOB_ENV.items()}
    failed = [name for name, result in jobs.items() if result != "success"]
    if failed:
        raise ValueError(f"Cannot publish successful CI evidence; jobs not successful: {', '.join(failed)}")

    repository = environment["GITHUB_REPOSITORY"]
    server_url = environment["GITHUB_SERVER_URL"].rstrip("/")
    run_id = environment["GITHUB_RUN_ID"]
    return {
        "schema_version": 1,
        "evidence_type": "github_actions_ci",
        "repository": repository,
        "commit_sha": commit_sha.lower(),
        "ref": environment["GITHUB_REF"],
        "workflow": environment["GITHUB_WORKFLOW"],
        "run_id": run_id,
        "run_attempt": environment["GITHUB_RUN_ATTEMPT"],
        "run_url": f"{server_url}/{repository}/actions/runs/{run_id}",
        "result": "success",
        "jobs": jobs,
        "scope": list(_SCOPE),
        "deployment_status": "NOT_EVALUATED",
        "limitations": [
            "This manifest records one GitHub Actions run, not production deployment or live service health.",
            "A successful dependency audit means no known advisory was reported by the pinned audit tool at run time; it is not a security guarantee.",
            "The artifact must be retained and retrieved alongside its run metadata for independent verification.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/ci-evidence.json"))
    args = parser.parse_args()
    evidence = build_evidence(dict(os.environ))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
