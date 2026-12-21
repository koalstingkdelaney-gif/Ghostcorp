#!/usr/bin/env python3
"""Assess a user-supplied inventory record for an owner-authorized device."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.owned_device_security import assess_owned_device


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path, help="local JSON asset record")
    parser.add_argument("--output", type=Path, help="optional JSON report path")
    args = parser.parse_args()
    asset = json.loads(args.inventory.read_text(encoding="utf-8"))
    report = assess_owned_device(asset)
    payload = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)


if __name__ == "__main__":
    main()
