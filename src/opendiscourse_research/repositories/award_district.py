"""SQL for USAspending district totals (``fact.award_district_total``)."""

from __future__ import annotations

from typing import Any

import psycopg

INSERT_SQL = """
INSERT INTO fact.award_district_total (
    fiscal_year, award_group, snapshot_date, geography_id, boundary_id, scope, spending_level,
    obligated_amount, outlay_amount, district_basis, source_artifact_id
) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
ON CONFLICT (fiscal_year, award_group, snapshot_date, geography_id, scope) DO NOTHING
"""


def insert_rows(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert rows; existing keys are untouched. Returns rows inserted."""
    with conn.cursor() as cur:
        cur.executemany(INSERT_SQL, rows)
        return max(cur.rowcount, 0)
