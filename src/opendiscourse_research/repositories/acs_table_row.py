"""SQL for packed ACS table rows (``fact.acs_table_row``)."""

from __future__ import annotations

from typing import Any

import psycopg


def district_boundaries(conn: psycopg.Connection, vintage: int) -> dict[str, tuple[Any, Any]]:
    """Map congressional-district GEOID to ``(geography_id, boundary_id)`` for one boundary vintage."""
    rows = conn.execute(
        """
        SELECT g.geoid, g.geography_id, b.boundary_id
        FROM core.geography g
        JOIN core.geography_boundary b ON b.geography_id = g.geography_id
        WHERE g.geography_type = 'congressional_district' AND b.boundary_vintage = %s
        """,
        (vintage,),
    ).fetchall()
    return {r["geoid"] if isinstance(r, dict) else r[0]: (
        r["geography_id"] if isinstance(r, dict) else r[1],
        r["boundary_id"] if isinstance(r, dict) else r[2],
    ) for r in rows}


def catalog_estimate_fields(conn: psycopg.Connection, release_year: int) -> dict[str, list[str]]:
    """Estimate field ids per table in packing order (sorted by field id), for one release."""
    rows = conn.execute(
        """
        SELECT metadata->>'table_id' AS table_id, field_id
        FROM catalog.dataset_field
        WHERE dataset_id = 'census.acs_5_bulk' AND valid_from = make_date(%s, 1, 1)
          AND field_id ~ '^[A-Z0-9]+_E[0-9]+$'
        ORDER BY 1, field_id
        """,
        (release_year,),
    ).fetchall()
    out: dict[str, list[str]] = {}
    for row in rows:
        table_id, field_id = (row["table_id"], row["field_id"]) if isinstance(row, dict) else (row[0], row[1])
        out.setdefault(table_id, []).append(field_id)
    return out


INSERT_SQL = """
INSERT INTO fact.acs_table_row (
    release_year, period_start, period_end, survey_window_years, geography_id, boundary_id,
    table_id, field_count, field_order_sha256, estimates, margins_of_error,
    source_artifact_id, source_ordinal
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (release_year, geography_id, table_id) DO NOTHING
"""


def insert_rows(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert packed rows; existing keys are left untouched. Returns rows actually inserted."""
    inserted = 0
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(INSERT_SQL, row)
            inserted += cur.rowcount
    return inserted


def count_rows(conn: psycopg.Connection, release_year: int) -> int:
    """Stored packed rows for one release."""
    row = conn.execute("SELECT count(*) AS n FROM fact.acs_table_row WHERE release_year = %s", (release_year,)).fetchone()
    return int(row["n"] if isinstance(row, dict) else row[0])


def catalog_labels(conn: psycopg.Connection, release_year: int) -> dict[str, str]:
    """Field id to catalog label for one ACS release."""
    rows = conn.execute(
        "SELECT field_id, label FROM catalog.dataset_field "
        "WHERE dataset_id = 'census.acs_5_bulk' AND valid_from = make_date(%s, 1, 1)",
        (release_year,),
    ).fetchall()
    return {r["field_id"]: r["label"] or "" for r in rows}


def district_facts(conn: psycopg.Connection, release_year: int, geoid: str) -> dict[str, tuple[float | None, float | None]]:
    """Every packed estimate and margin for one district, keyed by estimate field id."""
    rows = conn.execute(
        """
        SELECT v.estimate_field_id, v.estimate, v.margin_of_error
        FROM fact.acs_table_row_field v JOIN core.geography g USING (geography_id)
        WHERE v.release_year = %s AND g.geography_type = 'congressional_district' AND g.geoid = %s
        """,
        (release_year, geoid),
    ).fetchall()
    return {r["estimate_field_id"]: (r["estimate"], r["margin_of_error"]) for r in rows}
