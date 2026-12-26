"""SQL and COPY helpers for EPA ECHO regulated environmental facilities (``epa.echo``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg

FACILITY_COLS = (
    "snapshot_id",
    "source_row_number",
    "registry_id",
    "fac_name",
    "fac_street",
    "fac_city",
    "fac_state",
    "fac_zip",
    "fac_county",
    "fac_fips_code",
    "fac_epa_region",
    "fac_indian_cntry_flg",
    "fac_federal_flg",
    "fac_federal_agency",
    "fac_lat",
    "fac_long",
    "fac_derived_stcty_fips",
    "fac_derived_zip",
    "fac_derived_cd113",
    "fac_derived_cb2010",
    "fac_derived_huc",
    "fac_derived_wbd",
    "fac_percent_minority",
    "fac_pop_den",
    "fac_major_flag",
    "fac_active_flag",
    "fac_compliance_status",
    "fac_snc_flg",
    "fac_inspection_count",
    "fac_date_last_inspection",
    "fac_informal_count",
    "fac_formal_action_count",
    "fac_penalty_count",
    "fac_total_penalties",
    "fac_date_last_penalty",
    "fac_last_penalty_amt",
    "fac_qtrs_with_nc",
    "fac_programs_with_snc",
    "air_flag",
    "npdes_flag",
    "sdwis_flag",
    "rcra_flag",
    "tri_flag",
    "tri_reporter",
    "ghg_flag",
    "caa_penalties",
    "cwa_penalties",
    "rcra_penalties",
    "fec_number_of_cases",
    "fec_total_penalties",
    "tri_releases_transfers",
    "tri_on_site_releases",
    "tri_off_site_transfers",
    "ghg_co2_releases",
    "fac_sic_codes",
    "fac_naics_codes",
    "dfr_url",
    "raw_record",
)


def replace_snapshot(
    conn: psycopg.Connection,
    *,
    snapshot_id: Any,
    source_url: str,
    member_name: str,
    artifact_id: Any,
    run_id: Any,
    rows: Iterable[tuple[Any, ...]],
) -> int:
    """Atomically replace the current EPA ECHO snapshot using PostgreSQL ``COPY``."""
    count = 0
    with conn.cursor() as cur:
        cur.execute("DELETE FROM fact.epa_echo_snapshot")
        cur.execute(
            "INSERT INTO fact.epa_echo_snapshot "
            "(snapshot_id, source_url, member_name, row_count, source_artifact_id, source_run_id) "
            "VALUES (%s, %s, %s, 0, %s, %s)",
            (snapshot_id, source_url, member_name, artifact_id, run_id),
        )
        with cur.copy(
            f"COPY fact.epa_echo_facility ({', '.join(FACILITY_COLS)}) FROM STDIN"
        ) as copy:
            for row in rows:
                copy.write_row(row)
                count += 1
        cur.execute(
            "UPDATE fact.epa_echo_snapshot SET row_count = %s WHERE snapshot_id = %s",
            (count, snapshot_id),
        )
    return count
