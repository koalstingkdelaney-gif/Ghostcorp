"""Read-only inventory of one configured GhostCorp SQLite database.

The inventory reports schema metadata and aggregate row counts only. It never
returns row contents, credentials, or the filesystem path. It opens existing
files in SQLite read-only mode and fails rather than creating a database.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any


class SQLiteInventoryError(RuntimeError):
    """Raised when a safe, complete read-only inventory cannot be produced."""


def _identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _pragma_rows(connection: sqlite3.Connection, pragma: str, name: str) -> list[dict[str, Any]]:
    # Identifiers are escaped as SQLite identifiers, never interpolated raw.
    cursor = connection.execute(f"PRAGMA {pragma}({_identifier(name)})")
    return [dict(row) for row in cursor.fetchall()]


def _status_summary(connection: sqlite3.Connection, table: str, column: str) -> dict[str, Any]:
    """Return bounded enum-like aggregates, never arbitrary status text."""
    quoted_table = _identifier(table)
    quoted_column = _identifier(column)
    rows = connection.execute(
        f"""SELECT typeof({quoted_column}) AS sqlite_type,
                   CAST({quoted_column} AS TEXT) AS raw_value,
                   COUNT(*) AS row_count
            FROM {quoted_table}
            GROUP BY typeof({quoted_column}), {quoted_column}
            ORDER BY sqlite_type, raw_value
            LIMIT 65"""
    ).fetchall()
    values = []
    for row in rows[:64]:
        raw = row["raw_value"]
        sqlite_type = row["sqlite_type"]
        item: dict[str, Any] = {
            "sqlite_type": sqlite_type,
            "row_count": int(row["row_count"]),
        }
        if sqlite_type == "null":
            item["value"] = None
        elif (
            sqlite_type == "text"
            and isinstance(raw, str)
            and re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", raw)
        ):
            item["value"] = raw
        else:
            raw_bytes = str(raw).encode("utf-8", errors="replace")
            item["value"] = "[REDACTED_NON_ENUM]"
            item["value_sha256"] = hashlib.sha256(raw_bytes).hexdigest()
            item["redacted"] = True
        values.append(item)
    return {
        "column": column,
        "distinct_value_count": len(rows),
        "values": values,
        "truncated": len(rows) > 64,
    }


def inventory_sqlite(db_path: str | os.PathLike[str]) -> dict[str, Any]:
    """Inventory schema/count metadata from an existing SQLite file only."""
    raw_path = os.fspath(db_path)
    if not raw_path or raw_path == ":memory:":
        raise SQLiteInventoryError("an existing file-backed SQLite database is required")

    candidate = Path(raw_path).expanduser()
    if candidate.is_symlink():
        raise SQLiteInventoryError("symbolic-link database paths are not accepted")
    if not candidate.is_file():
        raise SQLiteInventoryError("configured SQLite database does not exist as a regular file")

    try:
        resolved = candidate.resolve(strict=True)
        stat = resolved.stat()
        # Path.as_uri safely escapes spaces and URI-significant characters.
        uri = resolved.as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise SQLiteInventoryError("could not open the configured database read-only") from exc

    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        quick_check = connection.execute("PRAGMA quick_check(1)").fetchone()[0]
        if quick_check != "ok":
            raise SQLiteInventoryError("SQLite quick_check did not return ok")

        user_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        application_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
        objects = connection.execute(
            """SELECT type, name, sql FROM sqlite_master
               WHERE type IN ('table','view','index','trigger')
                 AND name NOT LIKE 'sqlite_%'
               ORDER BY type, name"""
        ).fetchall()

        schema_objects = []
        for item in objects:
            sql = item["sql"] or ""
            schema_objects.append({
                "type": item["type"],
                "name": item["name"],
                "definition_sha256": hashlib.sha256(sql.encode("utf-8")).hexdigest(),
            })

        tables = []
        for item in objects:
            if item["type"] != "table":
                continue
            table_name = item["name"]
            quoted = _identifier(table_name)
            columns = [
                {
                    "cid": int(col["cid"]),
                    "name": col["name"],
                    "type": col["type"] or "",
                    "not_null": bool(col["notnull"]),
                    "default_definition_sha256": (
                        hashlib.sha256(str(col["dflt_value"]).encode("utf-8")).hexdigest()
                        if col["dflt_value"] is not None else None
                    ),
                    "primary_key_position": int(col["pk"]),
                    "hidden": int(col["hidden"]) if "hidden" in col.keys() else 0,
                }
                for col in connection.execute(f"PRAGMA table_xinfo({quoted})").fetchall()
            ]
            indexes = []
            for index in _pragma_rows(connection, "index_list", table_name):
                index_name = index["name"]
                indexes.append({
                    "name": index_name,
                    "unique": bool(index["unique"]),
                    "origin": index["origin"],
                    "partial": bool(index["partial"]),
                    "columns": [
                        col["name"]
                        for col in _pragma_rows(connection, "index_info", index_name)
                    ],
                })
            foreign_keys = [
                {
                    "id": int(fk["id"]),
                    "sequence": int(fk["seq"]),
                    "table": fk["table"],
                    "from": fk["from"],
                    "to": fk["to"],
                    "on_update": fk["on_update"],
                    "on_delete": fk["on_delete"],
                    "match": fk["match"],
                }
                for fk in _pragma_rows(connection, "foreign_key_list", table_name)
            ]
            row_count = int(connection.execute(
                f"SELECT COUNT(*) FROM {quoted}"
            ).fetchone()[0])
            tables.append({
                "name": table_name,
                "row_count": row_count,
                "columns": columns,
                "indexes": sorted(indexes, key=lambda value: value["name"]),
                "foreign_keys": foreign_keys,
                "status_values": [
                    _status_summary(connection, table_name, col["name"])
                    for col in columns
                    if str(col["name"]).lower() in {"status", "mode"}
                ],
            })

        fingerprint_input = {
            "user_version": user_version,
            "application_id": application_id,
            "schema_objects": schema_objects,
            "tables": [
                {"name": table["name"], "row_count": table["row_count"]}
                for table in tables
            ],
        }
        canonical = json.dumps(
            fingerprint_input, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return {
            "status": "READ_ONLY_INVENTORY_COMPLETE",
            "read_only": True,
            "writes_performed": False,
            "path_redacted": True,
            "database_label": "configured_sqlite_database",
            "file_size_bytes": int(stat.st_size),
            "sqlite_quick_check": quick_check,
            "user_version": user_version,
            "application_id": application_id,
            "schema_object_count": len(schema_objects),
            "schema_objects": schema_objects,
            "tables": tables,
            "database_fingerprint_sha256": hashlib.sha256(canonical).hexdigest(),
            "fingerprint_scope": "schema, SQLite metadata, and aggregate table row counts; excludes row contents and filesystem path",
        }
    except sqlite3.Error as exc:
        raise SQLiteInventoryError("SQLite inventory query failed") from exc
    finally:
        try:
            connection.rollback()
        finally:
            connection.close()


def main() -> int:
    from .config import load_settings

    try:
        result = inventory_sqlite(load_settings().db_path)
    except SQLiteInventoryError as exc:
        print(json.dumps({"status": "INVENTORY_BLOCKED", "reason": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
