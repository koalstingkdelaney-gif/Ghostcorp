# Static capability inventory generator

## Purpose

`scripts/build_capability_inventory.py` creates a deterministic JSON inventory from the checked-out repository. It is the first evidence-collection layer for the Foundation Operating Standard.

Run from the repository root:

```bash
python scripts/build_capability_inventory.py
python scripts/build_capability_inventory.py --output build/capability-inventory.json
```

The generator currently records:
- each top-level Python module in `app/` and its SHA-256 source hash;
- whether an exact-name `tests/test_<module>.py` file exists;
- literal FastAPI-style `app.<method>("/path")` decorators found in `app/main.py`.

## Truth and limitations

The generator deliberately sets both verification and deployment status to `NOT_EVALUATED`. A test filename is not evidence that tests pass or provide meaningful coverage. Static route extraction may miss dynamically registered routes. The inventory does not inspect deployment state, secrets, live provider connections, runtime configuration, actual worker execution or health.

It does not execute repository code, import application modules, access networks, modify application data, or infer operational status. The output is deterministic for the same source tree.

## Validation

The unit tests cover module hashing, exact test-file presence, non-inference of deployment, literal route extraction, deterministic output and CLI file writing. CI is responsible for executing these tests; do not describe them as passing until a run confirms it.

## Next increment

Add separately sourced CI evidence by commit SHA and deployment evidence from authenticated, read-only health probes. Keep those evidence sources distinct; never let a static scan promote a capability to CI-tested, deployed or operational.
