"""SQL and COPY helpers for CDC NCHS mortality & tract life expectancy (``cdc.mortality``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg

TABLE_SPECS: dict[str, tuple[str, tuple[str, ...]]] = {
    "leading_causes": (
        "fact.cdc_leading_cause_death",
        ("dataset_key", "row_number", "year", "icd113_cause_name", "cause_name", "state_name", "deaths", "age_adjusted_rate"),
    ),
    "weekly_deaths": (
        "fact.cdc_weekly_death",
        (
            "dataset_key", "row_number", "jurisdiction", "week_ending_date", "state_abbreviation",
            "mmwr_year", "mmwr_week", "cause_group", "number_of_deaths", "cause_subgroup",
            "time_period", "suppress", "note", "average_number_of_deaths",
            "diff_2015_2019_to_2020", "pct_diff_2015_2019_to_2020", "estimate_type",
        ),
    ),
    "life_expectancy_tract": (
        "fact.cdc_life_expectancy_tract",
        ("dataset_key", "row_number", "state_name", "county_name", "tract_geoid", "life_expectancy", "life_expectancy_range", "standard_error"),
    ),
}


def replace_dataset(
    conn: psycopg.Connection,
    *,
    dataset_key: str,
    socrata_id: str,
    source_url: str,
    artifact_id: Any,
    run_id: Any,
    rows: Iterable[tuple[Any, ...]],
) -> int:
    """Atomically replace one CDC mortality dataset using PostgreSQL ``COPY``."""
    table, cols = TABLE_SPECS[dataset_key]
    count = 0
    with conn.cursor() as cur:
        cur.execute("DELETE FROM fact.cdc_mortality_release WHERE dataset_key = %s", (dataset_key,))
        cur.execute(
            "INSERT INTO fact.cdc_mortality_release "
            "(dataset_key, socrata_id, source_url, row_count, source_artifact_id, source_run_id) "
            "VALUES (%s, %s, %s, 0, %s, %s)",
            (dataset_key, socrata_id, source_url, artifact_id, run_id),
        )
        with cur.copy(f"COPY {table} ({', '.join(cols)}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
                count += 1
        cur.execute(
            "UPDATE fact.cdc_mortality_release SET row_count = %s WHERE dataset_key = %s",
            (count, dataset_key),
        )
    return count
