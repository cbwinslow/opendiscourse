"""PostgreSQL repository and COPY loader for EPA TRI Basic Plus (``epa.tri``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

_RECORD_COLUMNS = (
    "snapshot_id",
    "reporting_year",
    "file_type",
    "row_number",
    "form_type",
    "trifid",
    "document_control_number",
    "facility_name",
    "city",
    "county",
    "state",
    "zip_code",
    "latitude",
    "longitude",
    "primary_naics",
    "cas_number",
    "tri_chem_id",
    "chemical_name",
    "parent_company_name",
    "payload",
)


def insert_snapshot(
    conn: Any,
    *,
    snapshot_id: UUID,
    reporting_year: int,
    epa_version_date: str | None,
    source_url: str,
    source_artifact_id: UUID,
    source_run_id: UUID,
) -> None:
    """Insert a new ``fact.epa_tri_snapshot`` header row."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO fact.epa_tri_snapshot (
                snapshot_id, reporting_year, epa_version_date, source_url,
                source_artifact_id, source_run_id
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (snapshot_id, reporting_year, epa_version_date, source_url, source_artifact_id, source_run_id),
        )


def insert_file(
    conn: Any,
    *,
    snapshot_id: UUID,
    file_type: str,
    member_name: str,
    header_count: int,
    row_count: int,
    epa_stamp: str | None,
    headers: list[str],
    notes: str | None = None,
) -> None:
    """Record metadata and verbatim headers for one file type inside a TRI ZIP."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO fact.epa_tri_file (
                snapshot_id, file_type, member_name, header_count,
                row_count, epa_stamp, headers, notes
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (snapshot_id, file_type, member_name, header_count, row_count, epa_stamp, Jsonb(headers), notes),
        )


def copy_records(conn: Any, rows: Iterable[tuple[Any, ...]]) -> int:
    """Stream rows into ``fact.epa_tri_record`` using PostgreSQL ``COPY``."""
    cols = ", ".join(_RECORD_COLUMNS)
    count = 0
    with conn.cursor() as cur, cur.copy(f"COPY fact.epa_tri_record ({cols}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)
            count += 1
    return count


def update_snapshot_totals(
    conn: Any,
    *,
    snapshot_id: UUID,
    file_count: int,
    total_row_count: int,
    epa_version_date: str | None,
) -> None:
    """Finalize file and row counts on ``fact.epa_tri_snapshot``."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE fact.epa_tri_snapshot
            SET file_count = %s,
                total_row_count = %s,
                epa_version_date = COALESCE(%s, epa_version_date)
            WHERE snapshot_id = %s
            """,
            (file_count, total_row_count, epa_version_date, snapshot_id),
        )
