"""SQL and COPY helpers for EPA enforcement cases (``epa.cases``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg

ENFORCEMENT_COLS = (
    "snapshot_id", "activity_id", "activity_name", "state_code", "region_code",
    "fiscal_year", "case_number", "case_name", "activity_type_code", "activity_type_desc",
    "activity_status_code", "activity_status_desc", "activity_status_date", "lead",
    "case_status_date", "doj_docket_nmbr", "enf_outcome_code", "enf_outcome_desc",
    "total_penalty_assessed_amt", "total_cost_recovery_amt", "total_comp_action_amt",
    "hq_division", "branch", "voluntary_self_disclosure_flag", "multimedia_flag",
    "enf_summary_text",
)

FACILITY_COLS = (
    "snapshot_id", "row_number", "activity_id", "case_number", "registry_id",
    "facility_name", "location_address", "city", "state_code", "zip",
    "primary_sic_code", "primary_naics_code",
)

PENALTY_COLS = (
    "snapshot_id", "row_number", "activity_id", "case_number", "fed_penalty",
    "st_lcl_penalty", "total_sep", "compliance_action_cost",
    "federal_cost_recovery_amt", "state_local_cost_recovery_amt", "penalty_collected_amt",
)

DEFENDANT_COLS = (
    "snapshot_id", "row_number", "activity_id", "case_number",
    "defendant_name", "named_in_complaint_flag", "named_in_settlement_flag",
)


def _copy_rows(cur: psycopg.Cursor, table: str, cols: tuple[str, ...], rows: Iterable[tuple[Any, ...]]) -> int:
    count = 0
    with cur.copy(f"COPY {table} ({', '.join(cols)}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)
            count += 1
    return count


def replace_snapshot(
    conn: psycopg.Connection,
    *,
    snapshot_id: Any,
    source_url: str,
    artifact_id: Any,
    run_id: Any,
    enforcements: Iterable[tuple[Any, ...]],
    facilities: Iterable[tuple[Any, ...]],
    penalties: Iterable[tuple[Any, ...]],
    defendants: Iterable[tuple[Any, ...]],
) -> dict[str, int]:
    """Atomically replace the current EPA enforcement cases snapshot via ``COPY``."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM fact.epa_case_snapshot")
        cur.execute(
            "INSERT INTO fact.epa_case_snapshot (snapshot_id, source_url, source_artifact_id, source_run_id) "
            "VALUES (%s, %s, %s, %s)",
            (snapshot_id, source_url, artifact_id, run_id),
        )
        counts = {
            "enforcements": _copy_rows(cur, "fact.epa_case_enforcement", ENFORCEMENT_COLS, enforcements),
            "facilities": _copy_rows(cur, "fact.epa_case_facility", FACILITY_COLS, facilities),
            "penalties": _copy_rows(cur, "fact.epa_case_penalty", PENALTY_COLS, penalties),
            "defendants": _copy_rows(cur, "fact.epa_case_defendant", DEFENDANT_COLS, defendants),
        }
        cur.execute(
            "UPDATE fact.epa_case_snapshot "
            "SET enforcement_count = %s, facility_count = %s, penalty_count = %s, defendant_count = %s "
            "WHERE snapshot_id = %s",
            (counts["enforcements"], counts["facilities"], counts["penalties"], counts["defendants"], snapshot_id),
        )
    return counts
