import json
import pytest
from app.community_mesh_sources import load_source, _ListItems


def test_allowlist_returns_only_known_source(tmp_path):
    registry = tmp_path / "sources.json"
    registry.write_text(json.dumps({"sources": [
        {"id": "public-status", "source_url": "https://status.example.org/"}
    ]}), encoding="utf-8")
    assert load_source("public-status", registry)["source_url"] == "https://status.example.org/"
    with pytest.raises(ValueError, match="allowlist"):
        load_source("unlisted", registry)


def test_html_parser_extracts_list_items_and_skips_script_content():
    parser = _ListItems()
    parser.feed("<ul><li>2026-12-01 outage reported</li><li><script>secret()</script>Hub restored</li></ul>")
    assert parser.items == ["2026-12-01 outage reported", "Hub restored"]
