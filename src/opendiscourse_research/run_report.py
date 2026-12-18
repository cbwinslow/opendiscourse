"""Plain-text and JSON report over the ingestion run ledger and run events."""

from __future__ import annotations

from typing import Any

from psycopg import Connection

from .repositories import run_report as sql
from .telemetry import redact


def build_report(
    conn: Connection, *, days: int = 7, stale_hours: int = 6, failure_limit: int = 15
) -> dict[str, Any]:
    """Collect dataset health, recent failures, stale runs and warning/error events."""
    window = {"days": days}
    failures = conn.execute(sql.RECENT_FAILURES, {**window, "limit": failure_limit}).fetchall()
    for row in failures:
        row["error_message"] = redact(row["error_message"] or "")[:400]
    return {
        "window_days": days,
        "datasets": conn.execute(sql.BY_DATASET, window).fetchall(),
        "recent_failures": failures,
        "stale_running": conn.execute(sql.STALE_RUNNING, {"hours": stale_hours}).fetchall(),
        "warning_events": conn.execute(sql.EVENT_COUNTS, window).fetchall(),
        "http_problems": conn.execute(sql.HTTP_PROBLEMS, window).fetchall(),
    }


def run_timeline(conn: Connection, run_id: str, limit: int = 200) -> list[dict[str, Any]]:
    """Events for one run in order (already redacted at write time)."""
    return conn.execute(sql.RUN_EVENTS, {"run_id": run_id, "limit": limit}).fetchall()


def render_text(report: dict[str, Any]) -> str:
    """Human-readable summary: datasets first, then what needs attention."""
    lines = [f"Ingestion report, last {report['window_days']} days", ""]
    lines.append(f"{'dataset':38} {'runs':>5} {'ok':>4} {'fail':>5} {'part':>5} {'avg s':>8}  last success")
    for d in report["datasets"]:
        last = d["last_success"].strftime("%Y-%m-%d %H:%M") if d["last_success"] else "never"
        lines.append(
            f"{d['dataset_id'][:38]:38} {d['runs']:>5} {d['succeeded']:>4} {d['failed']:>5} "
            f"{d['partial']:>5} {d['avg_seconds'] if d['avg_seconds'] is not None else '-':>8}  {last}"
        )
    if report["stale_running"]:
        lines += ["", "Runs still marked running (likely crashed):"]
        lines += [f"  {r['run_id']}  {r['dataset_id']}  since {r['started_at']:%Y-%m-%d %H:%M}" for r in report["stale_running"]]
    if report["recent_failures"]:
        lines += ["", "Recent failures:"]
        lines += [
            f"  {r['started_at']:%Y-%m-%d %H:%M}  {r['dataset_id']}  {r['run_id']}\n      {r['error_message']}"
            for r in report["recent_failures"]
        ]
    if report["http_problems"]:
        lines += ["", "HTTP problems (status >= 400 or slow):"]
        lines += [f"  {r['n']:>4}x  {r['status']}  {r['url']}  (max {r['max_seconds']}s)" for r in report["http_problems"]]
    if report["warning_events"]:
        lines += ["", "Warning/error events:"]
        lines += [f"  {r['n']:>4}x  {r['level']}  {r['event']}" for r in report["warning_events"]]
    return "\n".join(lines)
