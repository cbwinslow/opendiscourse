"""Apply the correction files of ``inventory/corrections`` to the database (ADR 0018).

``research-db apply-corrections`` joins the people whom a reviewer confirmed and stores both files as tables, so that
whoever receives a copy of the database sees them. Published rows are never changed. Safe to run again.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import psycopg
import yaml

from . import spans
from .repositories.people import merge_reviewed_people

FOLDER = Path(__file__).resolve().parents[2] / "inventory" / "corrections"

_TABLES = {
    "core.known_error": ("error_id", "dataset_id", "record", "published", "correct", "evidence", "note", "found_on", "reported"),
    "core.person_double": ("joined_id", "kept_id", "state", "name", "status", "outside_source", "source_was", "reason"),
}


def read_known_errors() -> list[dict[str, Any]]:
    """The errors of publishers that we know of, one row each."""
    errors = yaml.safe_load((FOLDER / "known_errors.yaml").read_text(encoding="utf-8"))["errors"]
    return [
        {
            "error_id": error["id"],
            "dataset_id": error["dataset"],
            "record": error["record"],
            "published": error["published"],
            "correct": error["correct"],
            "evidence": error["evidence"],
            "note": error.get("note"),
            "found_on": error["found"],
            "reported": error["reported"] or None,
        }
        for error in errors
    ]


def read_doubles() -> list[dict[str, Any]]:
    """People with two or more records, with empty cells as NULL."""
    with (FOLDER / "openstates_joined_people.csv").open(encoding="utf-8") as handle:
        return [{key: value or None for key, value in row.items()} for row in csv.DictReader(handle)]


@spans.traced("promote")
def apply_corrections(conn: psycopg.Connection) -> dict[str, Any]:
    """Join confirmed people, then replace both tables with the files. One transaction: all of it or nothing."""
    with conn.transaction():
        merges = merge_reviewed_people(conn)
        cur = conn.cursor()
        for table, rows in (("core.known_error", read_known_errors()), ("core.person_double", read_doubles())):
            columns = _TABLES[table]
            cur.execute(f"DELETE FROM {table}")
            cur.executemany(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(f'%({c})s' for c in columns)})", rows
            )
        stored = {table: cur.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"] for table in _TABLES}
    statuses = [merge["status"] for merge in merges]
    return {"people": {status: statuses.count(status) for status in sorted(set(statuses))}, "stored": stored, "merges": merges}
