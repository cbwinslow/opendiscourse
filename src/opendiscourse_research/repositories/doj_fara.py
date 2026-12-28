"""PostgreSQL repository and COPY loader for DOJ FARA (``doj.fara``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

_TABLE_COLUMNS: dict[str, tuple[str, tuple[str, ...]]] = {
    "registrants": (
        "fact.doj_fara_registrant",
        (
            "snapshot_id",
            "row_number",
            "registration_number",
            "registration_date",
            "termination_date",
            "name",
            "business_name",
            "address_1",
            "address_2",
            "city",
            "state",
            "zip",
            "raw_record",
        ),
    ),
    "foreign_principals": (
        "fact.doj_fara_foreign_principal",
        (
            "snapshot_id",
            "row_number",
            "foreign_principal_termination_date",
            "foreign_principal",
            "foreign_principal_registration_date",
            "country_represented",
            "registration_number",
            "registrant_date",
            "registrant_name",
            "address_1",
            "address_2",
            "city",
            "state",
            "zip",
            "raw_record",
        ),
    ),
    "short_forms": (
        "fact.doj_fara_short_form",
        (
            "snapshot_id",
            "row_number",
            "short_form_termination_date",
            "short_form_date",
            "short_form_last_name",
            "short_form_first_name",
            "registration_number",
            "registration_date",
            "registrant_name",
            "address_1",
            "address_2",
            "city",
            "state",
            "zip",
            "raw_record",
        ),
    ),
    "documents": (
        "fact.doj_fara_document",
        (
            "snapshot_id",
            "row_number",
            "date_stamped",
            "registrant_name",
            "registration_number",
            "document_type",
            "short_form_name",
            "foreign_principal_name",
            "foreign_principal_country",
            "url",
            "raw_record",
        ),
    ),
}


def insert_snapshot(
    conn: Any,
    *,
    snapshot_id: UUID,
    source_run_id: UUID,
) -> None:
    """Create a new ``fact.doj_fara_snapshot`` header row."""
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO fact.doj_fara_snapshot (snapshot_id, source_run_id) VALUES (%s, %s)",
            (snapshot_id, source_run_id),
        )


def copy_table(conn: Any, key: str, rows: Iterable[tuple[Any, ...]]) -> int:
    """Bulk-load one FARA CSV table via PostgreSQL ``COPY``."""
    table, columns = _TABLE_COLUMNS[key]
    cols = ", ".join(columns)
    count = 0
    with conn.cursor() as cur, cur.copy(f"COPY {table} ({cols}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)
            count += 1
    return count


def update_snapshot_totals(
    conn: Any,
    *,
    snapshot_id: UUID,
    registrant_count: int,
    foreign_principal_count: int,
    short_form_count: int,
    document_count: int,
    shifted_row_count: int,
) -> None:
    """Finalize counts on ``fact.doj_fara_snapshot``."""
    total = registrant_count + foreign_principal_count + short_form_count + document_count
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE fact.doj_fara_snapshot
            SET registrant_count = %s,
                foreign_principal_count = %s,
                short_form_count = %s,
                document_count = %s,
                total_row_count = %s,
                shifted_row_count = %s
            WHERE snapshot_id = %s
            """,
            (
                registrant_count,
                foreign_principal_count,
                short_form_count,
                document_count,
                total,
                shifted_row_count,
                snapshot_id,
            ),
        )
