"""SQL for IRS SOI congressional-district values (``fact.irs_soi_district_value``)."""

from __future__ import annotations

from typing import Any

import psycopg

COLUMNS = (
    "tax_year, congress, state_fips, district_code, row_kind, agi_stub, variable, value, "
    "source_artifact_id, source_ordinal"
)


def insert_rows(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert rows; existing keys are left untouched. Returns rows actually inserted."""
    inserted = 0
    with conn.cursor() as cur:
        cur.executemany(
            f"INSERT INTO fact.irs_soi_district_value ({COLUMNS}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (tax_year, state_fips, district_code, agi_stub, variable) DO NOTHING",
            rows,
            returning=False,
        )
        inserted = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    return inserted


def count_rows(conn: psycopg.Connection, tax_year: int) -> int:
    """Stored rows for one tax year."""
    return int(conn.execute("SELECT count(*) AS n FROM fact.irs_soi_district_value WHERE tax_year = %s", (tax_year,)).fetchone()["n"])
