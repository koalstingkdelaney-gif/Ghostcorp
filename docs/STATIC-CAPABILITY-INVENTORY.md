# Static capability inventory generator

## Purpose

`scripts/build_capability_inventory.py` creates a deterministic JSON inventory from the checked-out repository. It is the first evidence-collection layer for the Foundation Operating Standard.

Run from the repository root:

```bash
python scripts/build_capability_inventory.py
python scripts/build_capability_inventory.py --output build/capability-inventory.json
```

The generator currently records:
- each top-level regular Python file in `app/` and its SHA-256 source hash (or an explicit read-error marker);
- whether an exact-name `tests/test_<module>.py` file exists;
- literal FastAPI-style `app.<method>("/path")` decorators found in `app/main.py`;
- static `app.include_router(...)` registrations, including the router expression, literal prefix when present, and source line.

## Truth and limitations

The generator deliberately sets both verification and deployment status to `NOT_EVALUATED`. A test filename is not evidence that tests pass or provide meaningful coverage.

Literal route decorators and router registrations are separate evidence sets. The generator does not expand router endpoint definitions into a complete route map, resolve dynamic router expressions, or inspect route declarations outside `app/main.py`. A route parse failure is represented by `route_extraction_status: "parse_error"` and its exception class, rather than being silently reported as a successful zero-route scan. Missing `main.py` is reported as `missing`.

It does not execute repository code, import application modules, access networks, modify application data, or infer operational status. The output is deterministic for the same source tree.

## Validation

The unit tests cover module hashing, exact test-file presence, non-inference of deployment, literal route and router-registration extraction, parse-failure reporting, skipping non-file module entries, deterministic output and CLI file writing. CI is responsible for executing these tests; do not describe them as passing until a run confirms it.

## Commit-linked CI evidence

After the `test`, `meshtastic-contract` and `dependency-audit` jobs all succeed, `scripts/build_ci_evidence.py` validates the required run metadata, full commit SHA, numeric run identifiers and successful job results before the workflow uploads a `ghostcorp-ci-evidence-<commit SHA>` artifact containing `ci-evidence.json`. Unit tests cover missing metadata, malformed commit SHAs, failed prerequisite jobs, commit linkage and CLI JSON output. The manifest records the exact repository, commit SHA, ref, workflow run ID and URL, run attempt, successful job results, and the checks included in that run. The artifact is retained for 30 days.

The evidence job is gated on all three required jobs succeeding. A failed or skipped prerequisite prevents publication. This is a run-specific CI record, not a permanent attestation: verify it against the corresponding GitHub Actions run and exact commit. It does not certify production deployment, runtime health, or security beyond the checks explicitly listed.

## Next increment

Add separately sourced CI evidence by commit SHA and deployment evidence from authenticated, read-only health probes. Keep those evidence sources distinct; never let a static scan promote a capability to CI-tested, deployed or operational.
