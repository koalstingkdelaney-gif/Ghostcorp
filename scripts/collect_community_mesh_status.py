#!/usr/bin/env python3
"""Fetch one explicitly allowlisted public mesh status history."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.community_mesh_sources import fetch_allowlisted_status_page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-id", required=True, help="ID from config/community_mesh_sources.json")
    parser.add_argument("--output", help="optional JSON output path")
    args = parser.parse_args()
    result = fetch_allowlisted_status_page(args.source_id)
    payload = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)


if __name__ == "__main__":
    main()
