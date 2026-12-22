"""SQL for CVAP estimates (``fact.cvap_estimate``)."""

from __future__ import annotations

from typing import Any

import psycopg


def boundaries(conn: psycopg.Connection, geography_type: str, vintage: int) -> dict[str, tuple[Any, Any]]:
    """Map GEOID to ``(geography_id, boundary_id)`` for one geography type and boundary vintage."""
    rows = conn.execute(
        """
        SELECT g.geoid, g.geography_id, b.boundary_id
        FROM core.geography g JOIN core.geography_boundary b ON b.geography_id = g.geography_id
        WHERE g.geography_type = %s AND b.boundary_vintage = %s
        """,
        (geography_type, vintage),
    ).fetchall()
    return {r["geoid"]: (r["geography_id"], r["boundary_id"]) for r in rows}


def geographies(conn: psycopg.Connection, geography_type: str) -> dict[str, Any]:
    """Map GEOID to ``geography_id`` for one geography type, whether or not it has a boundary."""
    rows = conn.execute("SELECT geoid, geography_id FROM core.geography WHERE geography_type = %s", (geography_type,)).fetchall()
    return {r["geoid"]: r["geography_id"] for r in rows}


INSERT_SQL = """
INSERT INTO fact.cvap_estimate (
    release_year, period_start, period_end, geography_id, boundary_id, line_number, line_title,
    total_estimate, total_moe, voting_age_estimate, voting_age_moe, citizen_estimate, citizen_moe,
    cvap_estimate, cvap_moe, source_artifact_id, source_member, source_ordinal
) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
ON CONFLICT (release_year, geography_id, line_number) DO NOTHING
"""


def insert_rows(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert rows; existing keys are left untouched. Returns rows actually inserted."""
    inserted = 0
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(INSERT_SQL, row)
            inserted += cur.rowcount
    return inserted


def count_rows(conn: psycopg.Connection, release_year: int) -> int:
    """Stored CVAP rows for one release."""
    return int(conn.execute("SELECT count(*) AS n FROM fact.cvap_estimate WHERE release_year = %s", (release_year,)).fetchone()["n"])
