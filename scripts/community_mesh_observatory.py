#!/usr/bin/env python3
"""Process a locally saved, public community-mesh RSS/Atom feed."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.community_mesh_observatory import parse_public_feed

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", required=True, type=Path, help="path to saved RSS/Atom XML")
    parser.add_argument("--source-url", required=True, help="canonical HTTPS URL of the public feed")
    parser.add_argument("--output", type=Path, help="write JSON to this path instead of stdout")
    args = parser.parse_args()
    records = parse_public_feed(args.feed.read_bytes(), source_url=args.source_url)
    payload = json.dumps({"count": len(records), "records": records}, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)

if __name__ == "__main__":
    main()