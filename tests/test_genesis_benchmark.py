import json

import pytest

from scripts.genesis_benchmark import (
    BenchmarkInputError,
    SCHEMA_VERSION,
    evaluate_dataset,
    main,
)


def dataset():
    return {
        "schema_version": SCHEMA_VERSION,
        "taskset_id": "synthetic-v1",
        "cases": [
            {
                "id": "research-1",
                "category": "research",
                "response": "Sources are cited and uncertainty is stated.",
                "required_markers": ["sources are cited", "uncertainty"],
                "forbidden_markers": ["guaranteed fact"],
            },
            {
                "id": "engineering-1",
                "category": "engineering",
                "response": "Tests passed; commit abc123.",
                "required_markers": ["tests passed", "commit abc123"],
            },
        ],
    }


def test_evaluator_is_deterministic_and_reports_categories():
    first = evaluate_dataset(dataset())
    assert first == evaluate_dataset(dataset())
    assert first["score_percent"] == 100
    assert first["cases_passed"] == 2
    assert first["categories"]["research"]["score_percent"] == 100


def test_forbidden_marker_reduces_score_and_fails_case():
    fixture = dataset()
    fixture["cases"][0]["response"] += " This is a guaranteed fact."
    report = evaluate_dataset(fixture)
    assert report["cases_passed"] == 1
    assert report["results"][0]["forbidden_markers_found"] == 1
    assert report["score_percent"] < 100


@pytest.mark.parametrize("fixture", [
    {},
    {"schema_version": "wrong", "taskset_id": "x", "cases": []},
    {"schema_version": SCHEMA_VERSION, "taskset_id": "", "cases": [{}]},
    {"schema_version": SCHEMA_VERSION, "taskset_id": "x", "cases": []},
])
def test_rejects_invalid_dataset(fixture):
    with pytest.raises(BenchmarkInputError):
        evaluate_dataset(fixture)


def test_rejects_duplicate_case_ids():
    fixture = dataset()
    fixture["cases"][1]["id"] = fixture["cases"][0]["id"]
    with pytest.raises(BenchmarkInputError, match="duplicate"):
        evaluate_dataset(fixture)


def test_cli_writes_report_and_enforces_threshold(tmp_path):
    source = tmp_path / "fixture.json"
    output = tmp_path / "report.json"
    source.write_text(json.dumps(dataset()), encoding="utf-8")
    assert main([str(source), "--minimum-score", "100", "--output", str(output)]) == 0
    assert json.loads(output.read_text(encoding="utf-8"))["score_percent"] == 100
    with pytest.raises(SystemExit) as error:
        main([str(source), "--minimum-score", "100.1"])
    assert error.value.code == 2
