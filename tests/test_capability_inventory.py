import json

from scripts.build_capability_inventory import build_inventory, main


def test_inventory_records_module_hash_and_only_test_file_presence(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "tests").mkdir()
    source = tmp_path / "app" / "example.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / "tests" / "test_example.py").write_text(
        "def test_example(): pass\n", encoding="utf-8"
    )

    inventory = build_inventory(tmp_path)

    assert inventory["module_count"] == 1
    item = inventory["modules"][0]
    assert item["module"] == "example"
    assert item["matching_test_file_present"] is True
    assert item["matching_test_path"] == "tests/test_example.py"
    assert len(item["source_sha256"]) == 64
    assert item["source_status"] == "READABLE"
    assert item["verification_status"] == "NOT_EVALUATED"
    assert item["deployment_status"] == "NOT_EVALUATED"


def test_inventory_does_not_infer_tests_or_deployment(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "app" / "unmatched.py").write_text("VALUE = 2\n", encoding="utf-8")

    inventory = build_inventory(tmp_path)

    assert inventory["module_count"] == 1
    assert inventory["modules"][0]["matching_test_file_present"] is False
    assert inventory["modules"][0]["verification_status"] == "NOT_EVALUATED"
    assert inventory["modules"][0]["deployment_status"] == "NOT_EVALUATED"


def test_static_route_and_router_registration_evidence(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text(
        "from fastapi import FastAPI\n"
        "app = FastAPI()\n"
        "router = object()\n"
        "app.include_router(router, prefix='/v1')\n"
        "@app.get('/health')\n"
        "def health(): return {'ok': True}\n"
        "@app.post('/items/{item_id}')\n"
        "async def create_item(item_id: str): return item_id\n"
        "path = '/dynamic'\n"
        "@app.get(path)\n"
        "def dynamic(): return None\n",
        encoding="utf-8",
    )

    inventory = build_inventory(tmp_path)

    assert inventory["route_extraction_status"] == "parsed"
    assert inventory["static_api_route_count"] == 2
    assert inventory["static_api_routes"] == [
        {"method": "GET", "path": "/health", "handler": "health"},
        {"method": "POST", "path": "/items/{item_id}", "handler": "create_item"},
    ]
    assert inventory["static_router_registration_count"] == 1
    assert inventory["static_router_registrations"] == [
        {"router": "router", "prefix": "/v1", "line": 4}
    ]


def test_route_parse_failure_is_not_reported_as_empty_success(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("def broken(:\n", encoding="utf-8")

    inventory = build_inventory(tmp_path)

    assert inventory["route_extraction_status"] == "parse_error"
    assert inventory["route_extraction_error_type"] == "SyntaxError"
    assert inventory["static_api_route_count"] == 0


def test_non_file_python_entries_are_skipped(tmp_path):
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    (app_dir / "valid.py").write_text("VALUE = 1\n", encoding="utf-8")
    (app_dir / "not_a_module.py").mkdir()

    inventory = build_inventory(tmp_path)

    assert [item["module"] for item in inventory["modules"]] == ["valid"]


def test_inventory_output_is_deterministic(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "zeta.py").write_text("Z = 1\n", encoding="utf-8")
    (tmp_path / "app" / "alpha.py").write_text("A = 1\n", encoding="utf-8")

    first = build_inventory(tmp_path)
    second = build_inventory(tmp_path)

    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert [item["module"] for item in first["modules"]] == ["alpha", "zeta"]


def test_cli_writes_json_file(tmp_path, monkeypatch):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "example.py").write_text("VALUE = 1\n", encoding="utf-8")
    output = tmp_path / "build" / "inventory.json"
    monkeypatch.setattr(
        "sys.argv",
        ["build_capability_inventory", "--root", str(tmp_path), "--output", str(output)],
    )

    assert main() == 0
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["module_count"] == 1
