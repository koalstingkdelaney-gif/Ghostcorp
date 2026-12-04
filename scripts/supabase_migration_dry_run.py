#!/usr/bin/env python3
"""Print a synthetic-only, zero-write Supabase migration rehearsal manifest."""
import json

from app.supabase_manifest import build_synthetic_manifest


if __name__ == "__main__":
    print(json.dumps(build_synthetic_manifest(), indent=2, sort_keys=True))
