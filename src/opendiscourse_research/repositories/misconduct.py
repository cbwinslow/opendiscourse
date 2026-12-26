"""SQL for Congressional misconduct cases and dated consequences (``govtrack.misconduct``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

_CASE_COLS = (
    "misconduct_key",
    "govtrack_id",
    "person_id",
    "link_status",
    "published_name",
    "allegation",
    "summary_text",
    "tags_text",
    "tags",
    "is_resolved",
    "first_action_year",
    "last_action_year",
    "consequence_count",
    "source_artifact_id",
    "source_run_id",
    "raw_record",
)

_CONSEQUENCE_COLS = (
    "misconduct_key",
    "ordinal",
    "action_date",
    "action_year",
    "action_date_text",
    "body",
    "action",
    "detail_text",
    "link",
    "tags_text",
    "tags",
    "raw_record",
)


def govtrack_person_map(conn: psycopg.Connection) -> dict[int, Any]:
    """Return ``{govtrack_id: person_id}`` strictly from ``core.person_identifier``."""
    rows = conn.execute(
        "SELECT external_id, person_id FROM core.person_identifier "
        "WHERE namespace = 'govtrack' AND external_id ~ '^[0-9]+$'"
    ).fetchall()
    return {int(row["external_id"]): row["person_id"] for row in rows}


def replace_misconduct(
    conn: psycopg.Connection,
    cases: Iterable[dict[str, Any]],
    consequences: Iterable[dict[str, Any]],
    *,
    artifact_id: Any,
    run_id: Any,
) -> dict[str, int]:
    """Atomically replace all misconduct cases and consequences from the latest verified file."""
    case_list = list(cases)
    consequence_list = list(consequences)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM fact.member_misconduct")
        cur.executemany(
            f"INSERT INTO fact.member_misconduct ({', '.join(_CASE_COLS)}) "
            f"VALUES ({', '.join(['%s'] * len(_CASE_COLS))})",
            [
                [
                    artifact_id if col == "source_artifact_id"
                    else run_id if col == "source_run_id"
                    else Jsonb(row[col]) if col == "raw_record"
                    else row[col]
                    for col in _CASE_COLS
                ]
                for row in case_list
            ],
        )
        cur.executemany(
            f"INSERT INTO fact.member_misconduct_consequence ({', '.join(_CONSEQUENCE_COLS)}) "
            f"VALUES ({', '.join(['%s'] * len(_CONSEQUENCE_COLS))})",
            [
                [
                    Jsonb(row[col]) if col == "raw_record" else row[col]
                    for col in _CONSEQUENCE_COLS
                ]
                for row in consequence_list
            ],
        )
    linked = sum(1 for row in case_list if row["link_status"] == "linked")
    return {
        "cases": len(case_list),
        "consequences": len(consequence_list),
        "linked": linked,
        "unmatched": len(case_list) - linked,
    }
