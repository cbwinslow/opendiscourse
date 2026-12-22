"""SQL for LODES district aggregates (``fact.lodes_district_measure``, ``fact.lodes_district_flow``)."""

from __future__ import annotations

from typing import Any

import psycopg


def loaded_years(conn: psycopg.Connection, state_fips: str) -> set[int]:
    """Years already held for a state; a state-year is written in one transaction, so it is whole."""
    rows = conn.execute(
        "SELECT DISTINCT m.lodes_year FROM fact.lodes_district_measure m JOIN core.geography g USING (geography_id) "
        "WHERE left(g.geoid, 2) = %s",
        (state_fips,),
    ).fetchall()
    return {r["lodes_year"] for r in rows}


def insert_measures(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert measure rows; existing keys are untouched. Returns rows inserted."""
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO fact.lodes_district_measure (lodes_year, geography_id, boundary_id, side, measure, jobs, blocks, source_artifact_id) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (lodes_year, geography_id, side, measure) DO NOTHING",
            rows,
        )
        return max(cur.rowcount, 0)


def insert_flows(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert flow rows; existing keys are untouched. Returns rows inserted."""
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO fact.lodes_district_flow (lodes_year, home_geography_id, work_geography_id, measure, jobs, source_artifact_id) "
            "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (lodes_year, home_geography_id, work_geography_id, measure) DO NOTHING",
            rows,
        )
        return max(cur.rowcount, 0)
