from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "Capture and deduplicate",
    "Evidence and validation",
    "Architecture and integration review",
    "Security, privacy, legal, and consent review",
    "Economic and operational feasibility",
    "Explicit disposition",
    "Implementation and integration",
    "Verification and release",
    "Measure and improve",
    "Definition of fully integrated",
)
doc = (ROOT / "docs/IDEA-TO-PRODUCTION.md").read_text(encoding="utf-8")
contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
readme = (ROOT / "README.md").read_text(encoding="utf-8")
template = (ROOT / ".github/ISSUE_TEMPLATE/feature_idea.md").read_text(encoding="utf-8")

missing = [section for section in REQUIRED if section not in doc]
assert not missing, f"Governance standard missing sections: {missing}"
assert "docs/IDEA-TO-PRODUCTION.md" in contributing, "CONTRIBUTING must link the canonical standard"
assert "docs/IDEA-TO-PRODUCTION.md" in readme, "README must link the canonical standard"
for field in ("Evidence and assumptions", "affected hives", "Security, privacy, legal, and consent",
              "Economics and operations", "Acceptance tests", "Rollback/recovery plan", "Lifecycle status"):
    assert field.lower() in template.lower(), f"Idea template missing required field: {field}"
print("Idea-to-production governance checks passed.")
