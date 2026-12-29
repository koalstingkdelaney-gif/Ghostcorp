"""Generate a deterministic, static inventory of GhostCorp Python modules.

This is repository evidence only. It does not execute code, run tests, inspect
runtime state, or claim that a module is deployed or operational.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _api_routes(main_path: Path) -> list[dict[str, str]]:
    """Extract literal FastAPI-style app route decorators from app/main.py."""
    if not main_path.is_file():
        return []
    try:
        tree = ast.parse(main_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return []

    routes: set[tuple[str, str, str]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            target = decorator.func
            if not isinstance(target, ast.Attribute) or not isinstance(target.value, ast.Name):
                continue
            if target.value.id != "app" or target.attr.lower() not in {
                "get", "post", "put", "patch", "delete", "options", "head"
            }:
                continue
            if not decorator.args or not isinstance(decorator.args[0], ast.Constant):
                continue
            route_path = decorator.args[0].value
            if not isinstance(route_path, str) or not route_path.startswith("/"):
                continue
            routes.add((target.attr.upper(), route_path, node.name))

    return [
        {"method": method, "path": route_path, "handler": handler}
        for method, route_path, handler in sorted(routes)
    ]


def build_inventory(root: Path) -> dict:
    """Build a deterministic inventory from files present in a repository."""
    root = root.resolve()
    app_dir = root / "app"
    tests_dir = root / "tests"
    modules = []

    if app_dir.is_dir():
        for source in sorted(app_dir.glob("*.py")):
            if source.name == "__init__.py":
                continue
            test_path = tests_dir / f"test_{source.stem}.py"
            modules.append({
                "module": source.stem,
                "source_path": source.relative_to(root).as_posix(),
                "source_sha256": _sha256(source),
                "matching_test_path": (
                    test_path.relative_to(root).as_posix() if test_path.is_file() else None
                ),
                "matching_test_file_present": test_path.is_file(),
                "verification_status": "NOT_EVALUATED",
                "deployment_status": "NOT_EVALUATED",
            })

    routes = _api_routes(app_dir / "main.py")
    return {
        "schema_version": 1,
        "repository": "GhostCorp",
        "inventory_kind": "static_repository_evidence",
        "scope": [
            "top-level Python modules under app/",
            "exact-name test-file presence under tests/",
            "literal app route decorators in app/main.py",
        ],
        "limitations": [
            "A matching test file does not prove tests pass or cover the module.",
            "Route extraction is static and may omit dynamically registered routes.",
            "This inventory does not inspect runtime configuration, deployments, secrets, provider state, or live health.",
            "No module is labelled deployed, live, or operational by this generator.",
        ],
        "module_count": len(modules),
        "modules": modules,
        "static_api_route_count": len(routes),
        "static_api_routes": routes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, help="Write JSON to this path instead of stdout.")
    args = parser.parse_args()
    payload = json.dumps(build_inventory(args.root), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
