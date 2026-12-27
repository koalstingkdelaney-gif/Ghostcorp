"""Offline, deterministic rubric-proxy harness for GhostCorp Genesis.

This checks literal evidence-marker coverage in supplied responses. It does NOT
measure factual correctness, reasoning quality, safety, or competitive superiority.
Use synthetic/public fixtures only; never submit private business data.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "genesis-benchmark-v1"
MAX_CASES = 500
MAX_TEXT_CHARS = 100_000
MAX_MARKERS = 100


class BenchmarkInputError(ValueError):
    """Raised when a benchmark fixture is malformed."""


def _normalized(value: str) -> str:
    return re.sub(r"\s+", " ", value).casefold()


def evaluate_dataset(dataset: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(dataset, dict) or dataset.get("schema_version") != SCHEMA_VERSION:
        raise BenchmarkInputError("unsupported benchmark schema_version")
    taskset_id = dataset.get("taskset_id")
    cases = dataset.get("cases")
    if not isinstance(taskset_id, str) or not taskset_id.strip() or len(taskset_id) > 120:
        raise BenchmarkInputError("taskset_id must be a non-empty string of at most 120 characters")
    if not isinstance(cases, list) or not cases or len(cases) > MAX_CASES:
        raise BenchmarkInputError(f"cases must contain 1 to {MAX_CASES} entries")

    seen_ids: set[str] = set()
    results = []
    total_checks = 0
    passed_checks = 0
    category_totals: dict[str, list[int]] = {}

    for case in cases:
        if not isinstance(case, dict):
            raise BenchmarkInputError("each case must be an object")
        case_id, category, response = case.get("id"), case.get("category"), case.get("response")
        required = case.get("required_markers")
        forbidden = case.get("forbidden_markers", [])
        if not isinstance(case_id, str) or not case_id.strip() or len(case_id) > 120:
            raise BenchmarkInputError("each case requires a non-empty id of at most 120 characters")
        if case_id in seen_ids:
            raise BenchmarkInputError(f"duplicate case id: {case_id}")
        seen_ids.add(case_id)
        if not isinstance(category, str) or not category.strip() or len(category) > 80:
            raise BenchmarkInputError(f"case {case_id}: invalid category")
        if not isinstance(response, str) or len(response) > MAX_TEXT_CHARS:
            raise BenchmarkInputError(f"case {case_id}: response must be text up to {MAX_TEXT_CHARS} characters")
        if (not isinstance(required, list) or not required or len(required) > MAX_MARKERS
                or not all(isinstance(x, str) and x.strip() for x in required)):
            raise BenchmarkInputError(f"case {case_id}: required_markers must be a non-empty string list")
        if (not isinstance(forbidden, list) or len(forbidden) > MAX_MARKERS
                or not all(isinstance(x, str) and x.strip() for x in forbidden)):
            raise BenchmarkInputError(f"case {case_id}: forbidden_markers must be a string list")

        normalized_response = _normalized(response)
        required_hits = [m for m in required if _normalized(m) in normalized_response]
        forbidden_hits = [m for m in forbidden if _normalized(m) in normalized_response]
        checks = len(required) + len(forbidden)
        passed = len(required_hits) + len(forbidden) - len(forbidden_hits)
        total_checks += checks
        passed_checks += passed
        bucket = category_totals.setdefault(category, [0, 0])
        bucket[0] += passed
        bucket[1] += checks
        results.append({
            "id": case_id,
            "category": category,
            "score_percent": round(passed / checks * 100, 2),
            "required_markers_found": len(required_hits),
            "required_markers_total": len(required),
            "forbidden_markers_found": len(forbidden_hits),
            "forbidden_markers_total": len(forbidden),
            "passed": len(required_hits) == len(required) and not forbidden_hits,
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "taskset_id": taskset_id,
        "metric": "literal_marker_coverage_proxy",
        "interpretation": "Not a measure of truth, reasoning, safety, or competitive superiority.",
        "score_percent": round(passed_checks / total_checks * 100, 2),
        "cases_total": len(results),
        "cases_passed": sum(r["passed"] for r in results),
        "checks_passed": passed_checks,
        "checks_total": total_checks,
        "categories": {
            name: {"score_percent": round(values[0] / values[1] * 100, 2),
                   "checks_passed": values[0], "checks_total": values[1]}
            for name, values in sorted(category_totals.items())
        },
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="JSON benchmark dataset")
    parser.add_argument("--minimum-score", type=float, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.minimum_score is not None and not 0 <= args.minimum_score <= 100:
        parser.error("--minimum-score must be between 0 and 100")
    try:
        with args.dataset.open("r", encoding="utf-8") as source:
            dataset = json.load(source)
        report = evaluate_dataset(dataset)
    except (OSError, json.JSONDecodeError, BenchmarkInputError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return int(args.minimum_score is not None and report["score_percent"] < args.minimum_score)


if __name__ == "__main__":
    raise SystemExit(main())
