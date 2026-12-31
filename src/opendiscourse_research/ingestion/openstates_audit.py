"""Read-only OpenStates FDW field-disposition & schema-drift gate (Story #100, CAP-2).

Compares the columns currently exposed by the ``openstates_source`` Foreign Data
Wrapper against ``inventory/fields/openstates.dump.yaml``. It sees only the tables
that were linked: 25 tables with rows went unnoticed until 2026-12-31. The rest of
the publisher's copy is described there too (:func:`load_unlinked_tables`), and
``openstates_restore.compare`` holds every table of a new month against the list.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

VALID_DISPOSITIONS = frozenset({"typed", "whole_record_only", "not_stored"})
DEFAULT_INVENTORY_PATH = (
    Path(__file__).resolve().parents[3] / "inventory" / "fields" / "openstates.dump.yaml"
)


def load_openstates_field_inventory(
    path: Path = DEFAULT_INVENTORY_PATH,
) -> dict[str, set[str]]:
    """Load and validate ``inventory/fields/openstates.dump.yaml`` -> ``{table: {columns}}``."""
    raw = yaml.safe_load(path.read_text())
    if not isinstance(raw, dict) or not isinstance(raw.get("tables"), dict):
        raise ValueError(f"{path} must define a 'tables' mapping")
    inventory: dict[str, set[str]] = {}
    for table_name, entries in raw["tables"].items():
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"{table_name} must list at least one column")
        cols: set[str] = set()
        for entry in entries:
            col = str(entry.get("column") or "").strip()
            status = str(entry.get("status") or "").strip()
            if not col:
                raise ValueError(f"{table_name} has an entry with no column name")
            if status not in VALID_DISPOSITIONS:
                raise ValueError(f"{table_name}.{col} has invalid status {status!r}")
            if col in cols:
                raise ValueError(f"duplicate column {table_name}.{col} in inventory")
            cols.add(col)
        inventory[str(table_name)] = cols
    return inventory


def load_unlinked_tables(path: Path = DEFAULT_INVENTORY_PATH) -> tuple[dict[str, set[str]], set[str]]:
    """Tables of the copy that the reader is not given: those loaded from the file or waiting for a loader, with their columns, and those that are empty."""
    raw = yaml.safe_load(path.read_text())
    waiting = {str(table): {str(column) for column in entry["columns"]} for table, entry in (raw.get("waiting_tables") or {}).items()}
    waiting |= {str(table): {str(entry["column"]) for entry in entries} for table, entries in (raw.get("kept_tables") or {}).items()}
    empty = {str(table) for table in raw.get("empty_tables") or []}
    if twice := (waiting.keys() & empty) | ((waiting.keys() | empty) & raw["tables"].keys()):
        raise ValueError(f"{path} lists {', '.join(sorted(twice))} more than once")
    return waiting, empty


def compare_fdw_columns(
    live_columns: dict[str, set[str]],
    inventory_columns: dict[str, set[str]],
) -> dict[str, Any]:
    """Compare live FDW table->columns against the reviewed field inventory."""
    unmapped_tables = sorted(set(live_columns) - set(inventory_columns))
    missing_tables = sorted(set(inventory_columns) - set(live_columns))
    unmapped_columns: list[str] = []
    missing_columns: list[str] = []
    for table in sorted(set(live_columns) & set(inventory_columns)):
        for col in sorted(live_columns[table] - inventory_columns[table]):
            unmapped_columns.append(f"{table}.{col}")
        for col in sorted(inventory_columns[table] - live_columns[table]):
            missing_columns.append(f"{table}.{col}")
    passed = not (unmapped_tables or unmapped_columns)
    return {
        "passed": passed,
        "live_tables": len(live_columns),
        "live_columns": sum(len(cols) for cols in live_columns.values()),
        "inventory_tables": len(inventory_columns),
        "inventory_columns": sum(len(cols) for cols in inventory_columns.values()),
        "unmapped_tables": unmapped_tables,
        "unmapped_columns": unmapped_columns,
        "missing_tables": missing_tables,
        "missing_columns": missing_columns,
    }


def check_openstates_fdw_drift(
    conn: Any,
    *,
    schema: str = "openstates_source",
    inventory_path: Path = DEFAULT_INVENTORY_PATH,
) -> dict[str, Any]:
    """Read-only drift check comparing live ``openstates_source`` columns to the reviewed inventory."""
    inventory = load_openstates_field_inventory(inventory_path)
    live: dict[str, set[str]] = {}
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = %(schema)s
            ORDER BY table_name, ordinal_position
            """,
            {"schema": schema},
        )
        for row in cur.fetchall():
            live.setdefault(row["table_name"], set()).add(row["column_name"])
    return compare_fdw_columns(live, inventory)
