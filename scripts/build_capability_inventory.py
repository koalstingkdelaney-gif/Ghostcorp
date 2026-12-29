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


def _route_evidence(main_path: Path) -> dict:
    """Extract literal app routes and static include_router registrations."""
    if not main_path.is_file():
        return {
            "status": "missing",
            "error_type": None,
            "routes": [],
            "router_registrations": [],
        }
    try:
        tree = ast.parse(main_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        return {
            "status": "parse_error",
            "error_type": type(exc).__name__,
            "routes": [],
            "router_registrations": [],
        }

    routes: set[tuple[str, str, str]] = set()
    router_registrations: set[tuple[str, str | None, int]] = set()
    methods = {"get", "post", "put", "patch", "delete", "options", "head"}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            target = decorator.func
            if not isinstance(target, ast.Attribute) or not isinstance(target.value, ast.Name):
                continue
            if target.value.id != "app" or target.attr.lower() not in methods:
                continue
            if not decorator.args or not isinstance(decorator.args[0], ast.Constant):
                continue
            route_path = decorator.args[0].value
            if isinstance(route_path, str) and route_path.startswith("/"):
                routes.add((target.attr.upper(), route_path, node.name))

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        target = node.func
        if not (
            isinstance(target, ast.Attribute)
            and target.attr == "include_router"
            and isinstance(target.value, ast.Name)
            and target.value.id == "app"
        ):
            continue
        router_expr = ast.unparse(node.args[0]) if node.args else "<missing>"
        prefix = None
        for keyword in node.keywords:
            if keyword.arg == "prefix" and isinstance(keyword.value, ast.Constant):
                if isinstance(keyword.value.value, str):
                    prefix = keyword.value.value
        router_registrations.add((router_expr, prefix, node.lineno))

    return {
        "status": "parsed",
        "error_type": None,
        "routes": [
            {"method": method, "path": route_path, "handler": handler}
            for method, route_path, handler in sorted(routes)
        ],
        "router_registrations": [
            {"router": router, "prefix": prefix, "line": line}
            for router, prefix, line in sorted(router_registrations)
        ],
    }


def build_inventory(root: Path) -> dict:
    """Build a deterministic inventory from files present in a repository."""
    root = root.resolve()
    app_dir = root / "app"
    tests_dir = root / "tests"
    modules = []

    if app_dir.is_dir():
        for source in sorted(app_dir.glob("*.py")):
            if source.name == "__init__.py" or not source.is_file():
                continue
            test_path = tests_dir / f"test_{source.stem}.py"
            try:
                source_hash = _sha256(source)
                source_status = "READABLE"
                source_error = None
            except OSError as exc:
                source_hash = None
                source_status = "READ_ERROR"
                source_error = type(exc).__name__
            modules.append({
                "module": source.stem,
                "source_path": source.relative_to(root).as_posix(),
                "source_sha256": source_hash,
                "source_status": source_status,
                "source_error_type": source_error,
                "matching_test_path": (
                    test_path.relative_to(root).as_posix() if test_path.is_file() else None
                ),
                "matching_test_file_present": test_path.is_file(),
                "verification_status": "NOT_EVALUATED",
                "deployment_status": "NOT_EVALUATED",
            })

    evidence = _route_evidence(app_dir / "main.py")
    return {
        "schema_version": 1,
        "repository": "GhostCorp",
        "inventory_kind": "static_repository_evidence",
        "scope": [
            "top-level Python modules under app/",
            "exact-name test-file presence under tests/",
            "literal app route decorators in app/main.py",
            "static app.include_router registrations in app/main.py",
        ],
        "limitations": [
            "A matching test file does not prove tests pass or cover the module.",
            "Route decorators are extracted only when their path is a literal string.",
            "Router registrations are reported separately; router endpoint contents are not expanded or counted.",
            "Dynamic registration and routes declared outside app/main.py are not expanded.",
            "This inventory does not inspect runtime configuration, deployments, secrets, provider state, or live health.",
            "No module is labelled deployed, live, or operational by this generator.",
        ],
        "module_count": len(modules),
        "modules": modules,
        "route_extraction_status": evidence["status"],
        "route_extraction_error_type": evidence["error_type"],
        "static_api_route_count": len(evidence["routes"]),
        "static_api_routes": evidence["routes"],
        "static_router_registration_count": len(evidence["router_registrations"]),
        "static_router_registrations": evidence["router_registrations"],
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
