"""Read and maintain the ingest run ledger: what is loaded and stale-run cleanup."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

from sqlalchemy import BigInteger, Column, DateTime, Text, select, table
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID

from ..db import session

_QUERY_ROOT = Path(__file__).resolve().parents[3] / "sql" / "query" / "runs"


@cache
def _query(name: str) -> str:
    """Read a named, version-controlled runs query template (once per process)."""
    return (_QUERY_ROOT / f"{name}.sql").read_text()


def loaded_coverage_table():
    """Lightweight read-only handle on the ``ingest.loaded_coverage`` view."""
    return table(
        "loaded_coverage",
        Column("dataset_id", Text),
        Column("target", Text),
        Column("coverage_key", Text),
        Column("run_id", PostgreSQLUUID(as_uuid=True)),
        Column("status", Text),
        Column("rows_inserted", BigInteger),
        Column("rows_updated", BigInteger),
        Column("rows_skipped", BigInteger),
        Column("code_version", Text),
        Column("finished_at", DateTime(timezone=True)),
        Column("recorded_at", DateTime(timezone=True)),
        schema="ingest",
    )


def loaded_coverage(dataset_id: str | None = None) -> list[dict[str, Any]]:
    """Newest successful (or partial) record per dataset, target and coverage key."""
    view = loaded_coverage_table()
    statement = select(view).order_by(view.c.dataset_id, view.c.target, view.c.coverage_key)
    if dataset_id is not None:
        statement = statement.where(view.c.dataset_id == dataset_id)
    with session() as active_session:
        return [dict(row) for row in active_session.execute(statement).mappings()]


def expire_stale_runs(
    conn: Any,
    *,
    older_than_hours: int = 24,
    dataset_id: str | None = None,
    reason: str = "marked failed: stale running ledger entry with no active process (R11)",
) -> dict[str, Any]:
    """Mark dead ``running`` rows older than ``older_than_hours`` as failed; never deletes rows."""
    if older_than_hours < 1:
        raise ValueError("older_than_hours must be at least 1")
    with conn.cursor() as cur:
        cur.execute(
            _query("expire_stale_runs"),
            {
                "older_than_hours": older_than_hours,
                "dataset_id": dataset_id,
                "reason": reason,
            },
        )
        rows = cur.fetchall()
    return {
        "expired_count": len(rows),
        "older_than_hours": older_than_hours,
        "dataset_id": dataset_id,
        "runs": [
            {
                "run_id": str(row["run_id"]),
                "dataset_id": row["dataset_id"],
                "started_at": row["started_at"].isoformat(),
            }
            for row in rows
        ],
    }
