"""Read-only Ops & Telemetry backend for the Investigative Explorer (Phase 5).

Surfaces operational metadata already recorded by PostgreSQL:
- ``ingest.command_run``: CLI/job execution history, durations, exit codes, and errors.
- ``ingest.span``: nested timing spans (waterfall view and slowest operations).
- ``ingest.data_check``: recent failing or errored data quality checks.

All queries are strictly read-only and never expose secrets or mutate state.
"""

from __future__ import annotations

from typing import Any

import psycopg

from ..telemetry import redact, redact_fields
from .datasets import _json_safe
from .queries import ReadOnlyConnection


def _shown(row: dict[str, Any]) -> dict[str, Any]:
    """Make one recorded row safe to show: plain JSON values with keys and tokens masked."""
    return redact_fields({k: [redact(v) if isinstance(v, str) else v for v in x] if isinstance(x, list) else x for k, x in _json_safe(dict(row)).items()})


def get_ops_overview(
    conn: ReadOnlyConnection,
    *,
    limit: int = 40,
    errors_only: bool = False,
) -> dict[str, Any]:
    """Return 7-day telemetry summary, recent command runs, slow spans, and failing checks."""
    capped = max(1, min(limit, 200))
    warnings: list[str] = []
    summary: dict[str, Any] = {
        "commands_7d": 0,
        "failed_commands_7d": 0,
        "error_spans_7d": 0,
        "failing_checks": 0,
    }
    commands: list[dict[str, Any]] = []
    slow_spans: list[dict[str, Any]] = []
    failing_checks: list[dict[str, Any]] = []

    try:
        row = conn.execute(
            """
            SELECT
              count(*) AS commands_7d,
              count(*) FILTER (WHERE exit_code <> 0) AS failed_commands_7d
            FROM ingest.command_run
            WHERE started_at > now() - interval '7 days'
            """
        ).fetchone()
        if row:
            summary["commands_7d"] = int(row["commands_7d"] or 0)
            summary["failed_commands_7d"] = int(row["failed_commands_7d"] or 0)

        where = "WHERE exit_code <> 0" if errors_only else ""
        cmd_rows = conn.execute(
            f"""
            SELECT command_id, command, argv, started_at, finished_at, seconds, exit_code, error
            FROM ingest.command_run
            {where}
            ORDER BY started_at DESC
            LIMIT %s
            """,
            (capped,),
        ).fetchall()
        commands = [_shown(r) for r in cmd_rows]
    except psycopg.errors.UndefinedTable:
        if isinstance(conn, psycopg.Connection):
            conn.rollback()
        warnings.append("ingest.command_run table is not present in this database yet.")

    try:
        span_count = conn.execute(
            """
            SELECT count(*) AS error_spans_7d
            FROM ingest.span
            WHERE status = 'error' AND started_at > now() - interval '7 days'
            """
        ).fetchone()
        if span_count:
            summary["error_spans_7d"] = int(span_count["error_spans_7d"] or 0)

        span_rows = conn.execute(
            """
            SELECT span_id, command_id, kind, name, started_at, seconds, status
            FROM ingest.span
            WHERE started_at > now() - interval '7 days'
            ORDER BY seconds DESC
            LIMIT 20
            """
        ).fetchall()
        slow_spans = [_json_safe(dict(r)) for r in span_rows]
    except psycopg.errors.UndefinedTable:
        if isinstance(conn, psycopg.Connection):
            conn.rollback()
        warnings.append("ingest.span table is not present in this database yet.")

    try:
        check_rows = conn.execute(
            """
            WITH newest AS (
              SELECT DISTINCT ON (check_id) check_id, dataset_id, status, problem_count, checked_at
              FROM ingest.data_check
              ORDER BY check_id, checked_at DESC
            )
            SELECT check_id, dataset_id, status, problem_count, checked_at, count(*) OVER () AS failing
            FROM newest
            WHERE status IN ('fail', 'could_not_run')
            ORDER BY checked_at DESC
            LIMIT 25
            """
        ).fetchall()
        summary["failing_checks"] = int(check_rows[0]["failing"]) if check_rows else 0  # all of them, not only the 25 listed
        failing_checks = [_json_safe({k: v for k, v in r.items() if k != "failing"}) for r in check_rows]
    except psycopg.errors.UndefinedTable:
        if isinstance(conn, psycopg.Connection):
            conn.rollback()
        warnings.append("ingest.data_check table is not present in this database yet.")

    return {
        "summary": summary,
        "commands": commands,
        "slow_spans": slow_spans,
        "failing_checks": failing_checks,
        "warnings": warnings,
    }


def get_command_spans(conn: ReadOnlyConnection, command_id: str) -> dict[str, Any]:
    """Return the ordered span waterfall for one ``ingest.command_run``."""
    try:
        cmd = conn.execute(
            """
            SELECT command_id, command, argv, started_at, finished_at, seconds, exit_code, error
            FROM ingest.command_run
            WHERE command_id = %s
            """,
            (command_id,),
        ).fetchone()
    except psycopg.errors.UndefinedTable:
        if isinstance(conn, psycopg.Connection):
            conn.rollback()
        raise LookupError("ingest.command_run table is not present in this database.") from None

    if not cmd:
        raise LookupError(f"Command {command_id!r} was not found.")

    spans = conn.execute(
        """
        SELECT span_id, seq, parent_seq, kind, name, started_at, seconds, status, fields
        FROM ingest.span
        WHERE command_id = %s
        ORDER BY seq ASC
        """,
        (command_id,),
    ).fetchall()
    return {
        "command": _shown(cmd),
        "spans": [_shown(s) for s in spans],
    }
