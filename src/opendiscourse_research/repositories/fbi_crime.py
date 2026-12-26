"""SQL helpers for FBI Crime Data Explorer agencies and monthly state crime data."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

_AGENCY_COLS = (
    "ori",
    "state_abbr",
    "state_name",
    "agency_name",
    "agency_type_name",
    "counties",
    "is_nibrs",
    "nibrs_start_date",
    "latitude",
    "longitude",
    "source_artifact_id",
    "source_run_id",
    "raw_record",
)

_MONTHLY_COLS = (
    "state_abbr",
    "offense",
    "period_month",
    "offense_rate",
    "clearance_rate",
    "offense_count",
    "clearance_count",
    "population",
    "participated_population",
    "coverage_pct",
)


def upsert_agencies(
    conn: psycopg.Connection,
    agencies: Iterable[dict[str, Any]],
    *,
    state_abbr: str,
    artifact_id: Any,
    run_id: Any,
) -> int:
    """Replace all agency rows for one state atomically."""
    rows = list(agencies)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM fact.fbi_crime_agency WHERE state_abbr = %s", (state_abbr,))
        if rows:
            cur.executemany(
                f"INSERT INTO fact.fbi_crime_agency ({', '.join(_AGENCY_COLS)}) "
                f"VALUES ({', '.join(['%s'] * len(_AGENCY_COLS))}) "
                "ON CONFLICT (ori) DO UPDATE SET "
                "state_abbr = EXCLUDED.state_abbr, "
                "state_name = EXCLUDED.state_name, "
                "agency_name = EXCLUDED.agency_name, "
                "agency_type_name = EXCLUDED.agency_type_name, "
                "counties = EXCLUDED.counties, "
                "is_nibrs = EXCLUDED.is_nibrs, "
                "nibrs_start_date = EXCLUDED.nibrs_start_date, "
                "latitude = EXCLUDED.latitude, "
                "longitude = EXCLUDED.longitude, "
                "source_artifact_id = EXCLUDED.source_artifact_id, "
                "source_run_id = EXCLUDED.source_run_id, "
                "raw_record = EXCLUDED.raw_record",
                [
                    [
                        artifact_id if col == "source_artifact_id"
                        else run_id if col == "source_run_id"
                        else Jsonb(item[col]) if col == "raw_record"
                        else item[col]
                        for col in _AGENCY_COLS
                    ]
                    for item in rows
                ],
            )
    return len(rows)


def replace_series(
    conn: psycopg.Connection,
    *,
    state_abbr: str,
    offense: str,
    from_month: str,
    to_month: str,
    max_data_date: str | None,
    last_refresh_date: str | None,
    artifact_id: Any,
    run_id: Any,
    monthly_rows: Iterable[tuple[Any, ...]],
) -> int:
    """Replace one state × offense monthly crime series atomically."""
    rows = list(monthly_rows)
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM fact.fbi_crime_series_file WHERE state_abbr = %s AND offense = %s",
            (state_abbr, offense),
        )
        cur.execute(
            "INSERT INTO fact.fbi_crime_series_file "
            "(state_abbr, offense, from_month, to_month, max_data_date, last_refresh_date, row_count, source_artifact_id, source_run_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (state_abbr, offense, from_month, to_month, max_data_date, last_refresh_date, len(rows), artifact_id, run_id),
        )
        if rows:
            with cur.copy(
                f"COPY fact.fbi_crime_monthly ({', '.join(_MONTHLY_COLS)}) FROM STDIN"
            ) as copy:
                for row in rows:
                    copy.write_row(row)
    return len(rows)
