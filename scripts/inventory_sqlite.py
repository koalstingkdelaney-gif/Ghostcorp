#!/usr/bin/env python3
"""Read-only SQLite schema and row-count inventory for migration planning.

The tool reports metadata only. It never selects or emits application row
values, schema SQL/default expressions, database paths, or credentials.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

MAX_TABLES = 500


def _quote_identifier(value: str) -> str:
    """Quote a SQLite identifier obtained from sqlite_schema."""
    return '"' + value.replace('"', '""') + '"'


def inspect_database(alias: str, database_path: str, *, include_counts: bool = True) -> dict:
    """Inspect one existing SQLite file using a read-only, query-only connection."""
    if not alias or len(alias) > 64 or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_." for ch in alias
    ):
        raise ValueError("database alias must be 1-64 simple identifier characters")

    path = Path(database_path)
    if path.is_symlink():
        raise ValueError("database path must not be a symbolic link")
    if not path.is_file():
        raise FileNotFoundError("database file does not exist")

    uri = path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("PRAGMA trusted_schema = OFF")
        version = connection.execute("PRAGMA schema_version").fetchone()[0]
        user_version = connection.execute("PRAGMA user_version").fetchone()[0]
        application_id = connection.execute("PRAGMA application_id").fetchone()[0]

        objects = connection.execute(
            "SELECT type, name FROM sqlite_schema "
            "WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' "
            "ORDER BY type, name"
        ).fetchall()
        if len(objects) > MAX_TABLES:
            raise ValueError("database contains more than the supported 500 schema objects")

        inventory = []
        for item in objects:
            name = item["name"]
            kind = item["type"]
            quoted = _quote_identifier(name)
            columns = connection.execute(f"PRAGMA table_xinfo({quoted})").fetchall()
            entry = {
                "name": name,
                "type": kind,
                "columns": [
                    {
                        "name": column["name"],
                        "declared_type": column["type"] or "",
                        "not_null": bool(column["notnull"]),
                        "primary_key_position": int(column["pk"]),
                        "hidden": int(column["hidden"]),
                    }
                    for column in columns
                ],
            }
            if kind == "table":
                foreign_keys = connection.execute(
                    f"PRAGMA foreign_key_list({quoted})"
                ).fetchall()
                entry["foreign_keys"] = [
                    {
                        "referenced_table": fk["table"],
                        "from_column": fk["from"],
                        "to_column": fk["to"],
                        "on_update": fk["on_update"],
                        "on_delete": fk["on_delete"],
                    }
                    for fk in foreign_keys
                ]
                if include_counts:
                    entry["row_count"] = connection.execute(
                        f"SELECT COUNT(*) FROM {quoted}"
                    ).fetchone()[0]
            inventory.append(entry)

        return {
            "alias": alias,
            "read_only": True,
            "row_values_exported": False,
            "sqlite_version": sqlite3.sqlite_version,
            "schema_version": version,
            "user_version": user_version,
            "application_id": application_id,
            "object_count": len(inventory),
            "objects": inventory,
        }
    finally:
        connection.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inventory SQLite schema metadata and optional row counts without exporting records."
    )
    parser.add_argument(
        "--database",
        action="append",
        required=True,
        metavar="ALIAS=PATH",
        help="database file to inspect; repeat for each configured SQLite store",
    )
    parser.add_argument(
        "--skip-counts",
        action="store_true",
        help="report schema metadata only without scanning table rows",
    )
    args = parser.parse_args(argv)

    seen_aliases = set()
    results = []
    try:
        for specification in args.database:
            if "=" not in specification:
                raise ValueError("--database must use ALIAS=PATH")
            alias, path = specification.split("=", 1)
            if alias in seen_aliases:
                raise ValueError("database aliases must be unique")
            seen_aliases.add(alias)
            results.append(
                inspect_database(alias, path, include_counts=not args.skip_counts)
            )
    except (OSError, sqlite3.Error, ValueError) as exc:
        # Do not echo the supplied path or any SQLite/provider error detail.
        print(json.dumps({"ok": False, "error": type(exc).__name__}), file=sys.stderr)
        return 2

    print(json.dumps({"ok": True, "databases": results}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
