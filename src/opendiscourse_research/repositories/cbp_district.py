"""SQL for CBP congressional-district estimates (``fact.cbp_district_estimate``)."""

from __future__ import annotations

from typing import Any

import psycopg

INSERT_SQL = """
INSERT INTO fact.cbp_district_estimate (
    reference_year, congress, geography_id, boundary_id, naics_code, naics_vintage, naics_description,
    establishments, employment, employment_noise_flag, q1_payroll_thousands, q1_payroll_noise_flag,
    annual_payroll_thousands, annual_payroll_noise_flag, source_artifact_id, source_ordinal
) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
ON CONFLICT (reference_year, geography_id, naics_code) DO NOTHING
"""


def insert_rows(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert rows; existing keys are left untouched. Returns rows actually inserted."""
    inserted = 0
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(INSERT_SQL, row)
            inserted += cur.rowcount
    return inserted


def count_rows(conn: psycopg.Connection, reference_year: int) -> int:
    """Stored rows for one reference year."""
    return int(conn.execute("SELECT count(*) AS n FROM fact.cbp_district_estimate WHERE reference_year = %s", (reference_year,)).fetchone()["n"])
