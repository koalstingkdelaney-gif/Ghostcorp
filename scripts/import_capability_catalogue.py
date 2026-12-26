"""Import the checked-in planned capability catalogue into the persistent registry.

All source entries remain PROPOSED. This script never marks a capability implemented.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from app.ai_intelligence import AIRegistry
from app.capability_registry import CapabilityInput, CapabilityRegistry

ENTRY = re.compile(r"^- \[ \] `(GC-[A-Z0-9_]+-\d{3,6})` — ([a-z0-9-]+): (.+?)\. \*\*PLANNED\*\*$")
HEADING = re.compile(r"^## .+ \(([^)]+)\)$")


def parse_catalogue(text: str):
    department = ""
    scope = ""
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading:
            department = heading.group(1).replace("-", "_").upper()
            scope = ""
            continue
        if line.startswith("Scope:"):
            scope = line.removeprefix("Scope:").strip().rstrip(".")
            continue
        match = ENTRY.match(line)
        if not match:
            continue
        external_id, operation, summary = match.groups()
        code = external_id.rsplit("-", 1)[0].removeprefix("GC-")
        if code != department or not scope:
            raise ValueError(f"catalogue context missing for {external_id}")
        domain = code.replace("_", " ").lower()
        keywords = list(dict.fromkeys(
            [operation.replace("-", " "), *domain.split(), *re.findall(r"[a-z0-9]+", scope.lower())]
        ))[:20]
        yield CapabilityInput(
            external_id=external_id,
            name=f"{operation.replace('-', ' ').title()} {domain}",
            summary=summary,
            department=domain,
            domain=domain,
            task_types=[operation],
            keywords=keywords,
            aliases=[],
            prerequisites=["review source requirements and authorization"],
            permissions=["read_only"],
            safety_class="sensitive" if any(term in domain for term in ("cybersecurity", "camera", "finance", "legal")) else "general",
            evidence=[{"source": "docs/EXPANSION-CATALOGUE.md", "source_id": external_id,
                       "declared_status": "PLANNED"}],
            version="0.1.0",
        )


def main():
    if len(sys.argv) != 2:
        print("usage: python -m scripts.import_capability_catalogue PATH_TO_EXPANSION_CATALOGUE")
        return 2
    source = Path(sys.argv[1])
    if not source.is_file():
        print("catalogue file not found")
        return 2
    from app.config import load_settings
    settings = load_settings()
    if settings.db_path == ":memory:":
        print("persistent SQLite database path required")
        return 2
    service = CapabilityRegistry(AIRegistry(settings.db_path))
    imported = skipped = 0
    records = list(parse_catalogue(source.read_text(encoding="utf-8")))
    for payload in records:
        with service.registry.connection() as conn:
            exists = conn.execute("SELECT 1 FROM gc_capabilities WHERE external_id=?", (payload.external_id,)).fetchone()
        if exists:
            skipped += 1
            continue
        service.create(payload, "catalogue_import")
        imported += 1
    print(f"catalogue entries={len(records)} imported={imported} already_present={skipped}; all imported entries remain PROPOSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
