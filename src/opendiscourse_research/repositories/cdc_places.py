"""SQL and COPY helpers for CDC PLACES local health outcomes (``cdc.places``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg

_MEASURE_COLS = (
    "measure_id",
    "data_value_type_id",
    "category_id",
    "category",
    "measure",
    "data_value_unit",
    "data_value_type",
    "short_question_text",
    "datasource",
)

_ESTIMATE_COLS = (
    "release_year",
    "geography_level",
    "location_id",
    "measure_id",
    "data_value_type_id",
    "data_year",
    "state_abbr",
    "state_desc",
    "county_name",
    "county_fips",
    "location_name",
    "data_value",
    "low_confidence_limit",
    "high_confidence_limit",
    "total_population",
    "total_pop_18_plus",
    "footnote_symbol",
    "footnote",
    "geolocation",
)


def replace_level(
    conn: psycopg.Connection,
    *,
    release_year: int,
    geography_level: str,
    socrata_id: str,
    source_url: str,
    artifact_id: Any,
    run_id: Any,
    measures: Iterable[tuple[Any, ...]],
    estimate_rows: Iterable[tuple[Any, ...]],
) -> int:
    """Atomically replace one CDC PLACES release year × geography level using COPY."""
    measure_list = list(measures)
    count = 0
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM fact.cdc_places_release "
            "WHERE release_year = %s AND geography_level = %s",
            (release_year, geography_level),
        )
        cur.execute(
            "INSERT INTO fact.cdc_places_release "
            "(release_year, geography_level, socrata_id, source_url, row_count, source_artifact_id, source_run_id) "
            "VALUES (%s, %s, %s, %s, 0, %s, %s)",
            (release_year, geography_level, socrata_id, source_url, artifact_id, run_id),
        )
        if measure_list:
            cur.executemany(
                f"INSERT INTO fact.cdc_places_measure ({', '.join(_MEASURE_COLS)}) "
                f"VALUES ({', '.join(['%s'] * len(_MEASURE_COLS))}) "
                "ON CONFLICT (measure_id, data_value_type_id) DO UPDATE SET "
                "category_id = EXCLUDED.category_id, "
                "category = EXCLUDED.category, "
                "measure = EXCLUDED.measure, "
                "data_value_unit = EXCLUDED.data_value_unit, "
                "data_value_type = EXCLUDED.data_value_type, "
                "short_question_text = EXCLUDED.short_question_text, "
                "datasource = EXCLUDED.datasource",
                measure_list,
            )
        with cur.copy(
            f"COPY fact.cdc_places_estimate ({', '.join(_ESTIMATE_COLS)}) FROM STDIN"
        ) as copy:
            for row in estimate_rows:
                copy.write_row(row)
                count += 1
        cur.execute(
            "UPDATE fact.cdc_places_release SET row_count = %s "
            "WHERE release_year = %s AND geography_level = %s",
            (count, release_year, geography_level),
        )
    return count
