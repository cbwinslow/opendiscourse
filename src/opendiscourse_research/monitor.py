"""Command-center anomalies, status report and history retention.

Reads the command ledger (``ingest.command_run`` / ``ingest.span``), the ingestion
run ledger (``ingest.run`` / ``ingest.run_target``), dataset refresh cadences and the
command log, then reports what looks wrong: a command much slower than its own recent
baseline, a command failing repeatedly, a load whose parsed row count left its usual
range, a dataset past its refresh cadence, a run left ``running``, or a command that
started and never finished. Every flag names the evidence it was computed from; none of
it changes facts or deletes evidence.
"""

from __future__ import annotations

import ctypes
import html
import os
import statistics
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from psycopg import Connection

from .build import load_manifest
from .command_tracker import current_command_id, read_events
from .refresh_sources import command_history, dataset_history, overdue_steps

# Maximum days since a dataset's last success before it counts as stale, by catalog
# refresh_cadence text. Cadences not listed here are reported as "not assessed" so an
# unknown wording never turns into a false alarm.
CADENCE_MAX_DAYS: dict[str, int] = {
    # Scheduled cadences.
    "continuous": 7,
    "daily": 3,
    "daily_when_in_session": 30,
    "daily_during_sessions": 30,
    "daily_and_filing_schedule": 30,
    "filing_schedule": 30,
    "intraday_or_daily": 7,
    "business_daily": 7,
    "daily_or_collection_release": 10,
    "with_billstatus": 10,
    "weekly": 10,
    "monthly": 45,
    "daily_or_monthly": 45,
    "on_upstream_change": 45,
    "as_votes_occur": 45,
    "provider_defined": 45,
    "quarterly": 120,
    "quarterly_or_annual": 120,
    "provider release schedule": 120,
    "annual": 400,
    "yearly": 400,
    "annual_with_incremental_updates": 400,
    "per_election": 400,
    "per_cycle": 400,
    "decennial": 3700,
    "per redistricting cycle": 3700,
}
# Wordings with no refresh expectation, deliberately left unassessed. A one-time
# historical backfill is not late when it has not run again.
KNOWN_UNASSESSED_CADENCES: frozenset[str] = frozenset({"backfill", "historical_backfill"})

SLOW_FACTOR = 2.0
SLOW_FLOOR_SECONDS = 30.0
SLOW_MIN_PRIOR = 3
SLOW_BASELINE = 20
ROW_FACTOR = 2.0
ROW_MIN_PRIOR = 3
FAILURE_STREAK = 2
# These exit 2 when a publisher lags (say, an archive two bills behind its own list) or a record could not be linked.
# One such day is normal; a week of them means something is stuck. The build list says which commands do so.
PARTIAL_COMMANDS = frozenset({"refresh-congress", "refresh-openstates"} | {step.commands[0][0] for step in load_manifest() if step.gaps})
PARTIAL_STREAK = 7
STUCK_RUN_HOURS = 24
# A dataset whose loads are now recorded under another name; the newer date counts for both.
# OpenStates is not here: a load of an old monthly copy succeeds, but its bills stay as old as the copy.
SUCCESSORS = {"congress.legislation": "congress.govinfo_billstatus"}

_COMMANDS = """
SELECT command_id, command, started_at, seconds, exit_code, left(coalesce(error, ''), 400) AS error
FROM ingest.command_run
WHERE started_at >= now() - make_interval(days => %(days)s)
ORDER BY started_at
"""
_TARGETS = """
SELECT r.dataset_id, t.target, t.coverage_key, t.status, t.rows_parsed, t.rows_inserted,
       t.recorded_at, r.run_id
FROM ingest.run_target t
JOIN ingest.run r USING (run_id)
WHERE t.recorded_at >= now() - make_interval(days => %(days)s)
ORDER BY t.recorded_at
"""
_DATASETS = """
SELECT d.dataset_id, d.refresh_cadence,
       max(r.finished_at) FILTER (WHERE r.status IN ('succeeded', 'partial')) AS last_success
FROM catalog.dataset d
LEFT JOIN ingest.run r ON r.dataset_id = d.dataset_id
GROUP BY d.dataset_id, d.refresh_cadence
ORDER BY d.dataset_id
"""
_STUCK = """
SELECT run_id, dataset_id, started_at
FROM ingest.run
WHERE status = 'running' AND started_at < now() - make_interval(hours => %(hours)s)
ORDER BY started_at
"""
_RECENT_COMMANDS = """
SELECT command_id, command, started_at, seconds, exit_code
FROM ingest.command_run
WHERE started_at >= now() - make_interval(days => %(days)s)
ORDER BY started_at DESC
LIMIT %(limit)s
"""


def parse_cadence(cadence: str | None) -> int | None:
    """Maximum age in days before a dataset is stale, or ``None`` if the wording is unknown."""
    if not cadence:
        return None
    return CADENCE_MAX_DAYS.get(cadence.strip().lower())


def slow_runs(commands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Latest run of a command much slower than the median of its own recent successes."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in commands:
        grouped[row["command"]].append(row)
    found: list[dict[str, Any]] = []
    for command, rows in grouped.items():
        ordered = sorted(rows, key=lambda r: r["started_at"])
        latest = ordered[-1]
        prior = [float(r["seconds"]) for r in ordered[:-1] if r["exit_code"] == 0][-SLOW_BASELINE:]
        if len(prior) < SLOW_MIN_PRIOR:
            continue
        baseline = statistics.median(prior)
        seconds = float(latest["seconds"])
        if baseline > 0 and seconds >= SLOW_FLOOR_SECONDS and seconds > SLOW_FACTOR * baseline:
            found.append(
                {
                    "kind": "slow",
                    "name": command,
                    "command_id": latest["command_id"],
                    "seconds": seconds,
                    "baseline_seconds": round(baseline, 3),
                    "detail": f"{command} took {seconds:.1f}s, over {SLOW_FACTOR:g}x its usual {baseline:.1f}s",
                }
            )
    return sorted(found, key=lambda a: -a["seconds"])


def failure_streaks(commands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Commands whose most recent runs all failed (at least ``FAILURE_STREAK``).

    A partial refresh (``PARTIAL_COMMANDS``, exit 2) is not a failure by itself, but
    ``PARTIAL_STREAK`` runs without one clean success are reported too.
    """
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in commands:
        grouped[row["command"]].append(row)
    found: list[dict[str, Any]] = []
    for command, rows in grouped.items():
        ordered = sorted(rows, key=lambda r: r["started_at"], reverse=True)
        streak = partial = 0
        for row in ordered:
            if row["exit_code"] == 0:
                break
            streak += 1
            partial += row["exit_code"] == 2 and command in PARTIAL_COMMANDS
        if streak - partial >= FAILURE_STREAK or streak >= (PARTIAL_STREAK if partial else FAILURE_STREAK):
            last = ordered[0]
            found.append(
                {
                    "kind": "repeated_failure",
                    "name": command,
                    "streak": streak,
                    "command_id": last["command_id"],
                    "error": (last.get("error") or "")[:200],
                    "detail": f"{command} failed {streak} times in a row; last error: "
                    f"{(last.get('error') or '(none)')[:160]}",
                }
            )
    return sorted(found, key=lambda a: -a["streak"])


def row_band_anomalies(targets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Loads whose latest parsed (or inserted) rows fall far outside their own history."""
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in targets:
        grouped[(row["dataset_id"], row["target"], row["coverage_key"])].append(row)
    found: list[dict[str, Any]] = []
    for (dataset_id, target, coverage_key), rows in grouped.items():
        ordered = sorted(rows, key=lambda r: r["recorded_at"])
        latest = ordered[-1]
        if latest["status"] != "succeeded":
            continue
        succeeded = [r for r in ordered if r["status"] == "succeeded"]
        column = "rows_parsed" if any((r["rows_parsed"] or 0) > 0 for r in succeeded) else "rows_inserted"
        prior = [float(r[column] or 0) for r in succeeded[:-1]][-20:]
        if len(prior) < ROW_MIN_PRIOR:
            continue
        baseline = statistics.median(prior)
        if baseline <= 0:
            continue
        latest_rows = float(latest[column] or 0)
        # Only the high side is flagged. A smaller run is normal for an idempotent
        # rerun, an incremental update, or a rerun of a few tables of one release;
        # a run that suddenly reports far more rows than ever is the surprising case.
        if latest_rows > ROW_FACTOR * baseline:
            label = f"{dataset_id} {target}" + (f" [{coverage_key}]" if coverage_key else "")
            found.append(
                {
                    "kind": "row_band",
                    "name": label,
                    "run_id": str(latest["run_id"]),
                    "column": column,
                    "rows": latest_rows,
                    "baseline_rows": round(baseline, 1),
                    "detail": f"{label}: latest run has {latest_rows:.0f} {column} versus a usual {baseline:.0f}",
                }
            )
    return found


def follow_successors(datasets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Give a replaced dataset the last success of the one that replaced it, if that is newer."""
    last = {row["dataset_id"]: row["last_success"] for row in datasets}
    dates = {old: [when for when in (last.get(old), last.get(new)) if when] for old, new in SUCCESSORS.items()}
    return [{**row, "last_success": max(dates[row["dataset_id"]])} if dates.get(row["dataset_id"]) else row for row in datasets]


def stale_datasets(
    datasets: list[dict[str, Any]], now: datetime
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Datasets past the cadence their catalog row states; unknown wordings listed separately."""
    stale: list[dict[str, Any]] = []
    unassessed: list[dict[str, Any]] = []
    for row in datasets:
        last = row["last_success"]
        if last is None:
            continue
        age_days = (now - last).total_seconds() / 86400
        max_days = parse_cadence(row.get("refresh_cadence"))
        if max_days is None:
            unassessed.append(
                {
                    "dataset_id": row["dataset_id"],
                    "refresh_cadence": row.get("refresh_cadence"),
                    "last_success": last.isoformat(),
                    "age_days": round(age_days, 1),
                }
            )
        elif age_days > max_days:
            stale.append(
                {
                    "kind": "stale",
                    "name": row["dataset_id"],
                    "refresh_cadence": row.get("refresh_cadence"),
                    "last_success": last.isoformat(),
                    "age_days": round(age_days, 1),
                    "max_days": max_days,
                    "detail": f"{row['dataset_id']} last succeeded {age_days:.0f} days ago "
                    f"(cadence {row['refresh_cadence']}, allowed {max_days} days)",
                }
            )
    return stale, unassessed


def dataset_freshness(datasets: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """Per-dataset freshness rows for the status report."""
    out = []
    for row in datasets:
        last = row["last_success"]
        max_days = parse_cadence(row.get("refresh_cadence"))
        raw_age = (now - last).total_seconds() / 86400 if last else None
        if last is None:
            state = "never loaded"
        elif max_days is None:
            state = "cadence not assessed"
        elif raw_age > max_days:
            state = "stale"
        else:
            state = "fresh"
        out.append(
            {
                "dataset_id": row["dataset_id"],
                "refresh_cadence": row.get("refresh_cadence"),
                "last_success": last.isoformat() if last else None,
                "age_days": round(raw_age, 1) if raw_age is not None else None,
                "state": state,
            }
        )
    return out


def _windows_process_alive(pid: int) -> bool | None:
    """Windows liveness via OpenProcess/GetExitCodeProcess.

    ``os.kill(pid, 0)`` must never be used here: on Windows any signal other than
    Ctrl-C/Ctrl-Break terminates the target, so probing would kill the process.
    """
    kernel32 = ctypes.windll.kernel32
    process_query_limited_information = 0x1000
    still_active = 259
    error_access_denied = 5
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        return kernel32.GetLastError() == error_access_denied
    try:
        code = ctypes.c_ulong()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None
        return code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def process_alive(pid: int) -> bool | None:
    """Whether a process with this pid exists; ``None`` when the platform cannot say."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    if os.name == "nt":
        try:
            return _windows_process_alive(pid)
        except (OSError, AttributeError, ctypes.ArgumentError):
            return None
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None


def classify_unfinished(
    events: list[dict[str, Any]],
    *,
    alive: Any = process_alive,
    current_id: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Split started-without-finish commands into crashed, still running and liveness-unknown.

    A ``command_started`` without ``command_finished`` is only called crashed when the
    recorded pid no longer exists. A live pid means the command is still running (long
    loads run for days). Start events from before pids were recorded are listed as
    liveness-unknown, never as anomalies. ``mcp-run`` servers run until stopped, so they
    are skipped.
    """
    started: dict[str, dict[str, Any]] = {}
    finished: set[str] = set()
    for record in events:
        fields = record.get("fields", {})
        cid = fields.get("command_id")
        if not cid or cid == current_id:
            continue
        if record.get("event") == "command_started":
            started[cid] = record
        elif record.get("event") == "command_finished":
            finished.add(cid)
    crashed: list[dict[str, Any]] = []
    running: list[dict[str, Any]] = []
    unverified: list[dict[str, Any]] = []
    for cid, record in started.items():
        if cid in finished:
            continue
        fields = record.get("fields", {})
        command = fields.get("command", "")
        if command.startswith("mcp-run"):
            continue
        entry = {"command_id": cid, "command": command, "at": record.get("at")}
        pid = fields.get("pid")
        if not isinstance(pid, int):
            unverified.append(entry)
            continue
        state = alive(pid)
        if state is False:
            crashed.append(
                {
                    **entry,
                    "kind": "crashed_command",
                    "pid": pid,
                    "detail": f"{command} started {str(record.get('at'))[:19]} and its process "
                    f"(pid {pid}) is gone with no finish recorded ({cid})",
                }
            )
        elif state is True:
            running.append(entry)
        else:
            unverified.append(entry)
    return crashed, running, unverified


def failed_checks(conn: Connection) -> list[dict[str, Any]]:
    """The newest result of each data check, where it is not a pass."""
    rows = conn.execute(
        "SELECT * FROM (SELECT DISTINCT ON (check_id) check_id, dataset_id, severity, status, problem_count, problems, checked_at "
        "FROM ingest.data_check ORDER BY check_id, checked_at DESC) newest WHERE status NOT IN ('pass', 'not_loaded')"
    ).fetchall()
    return [
        {
            "kind": "data_check", "name": row["check_id"], "severity": row["severity"], "checked_at": row["checked_at"].isoformat(),
            "detail": f"{row['check_id']} ({row['dataset_id']}): "
            + (f"{row['problem_count']} problems, for example {row['problems'][0]}" if row["status"] == "fail" else "the check could not run"),
        }
        for row in rows
    ]


def build_anomalies(conn: Connection, *, days: int = 30, now: datetime | None = None) -> dict[str, Any]:
    """Collect every anomaly kind from the command, run and log ledgers."""
    now = now or datetime.now(UTC)
    window = {"days": days, "hours": STUCK_RUN_HOURS}
    commands = conn.execute(_COMMANDS, window).fetchall()
    targets = conn.execute(_TARGETS, window).fetchall()
    datasets = follow_successors(conn.execute(_DATASETS, window).fetchall())
    stuck = conn.execute(_STUCK, window).fetchall()
    stale, unassessed = stale_datasets(datasets, now)
    events = list(read_events(now - timedelta(days=days)))
    crashed, running, unverified = classify_unfinished(events, current_id=current_command_id())
    anomalies: list[dict[str, Any]] = []
    anomalies += failure_streaks(commands)
    anomalies += slow_runs(commands)
    anomalies += row_band_anomalies(targets)
    anomalies += stale
    anomalies += overdue_steps(load_manifest(), command_history(conn), dataset_history(conn), now=now)
    anomalies += [
        {
            "kind": "stuck_run",
            "name": row["dataset_id"],
            "run_id": str(row["run_id"]),
            "started_at": row["started_at"].isoformat(),
            "detail": f"{row['dataset_id']} run {row['run_id']} still marked running since "
            f"{row['started_at']:%Y-%m-%d %H:%M}",
        }
        for row in stuck
    ]
    anomalies += failed_checks(conn)
    for item in crashed:
        anomalies.append({"kind": "crashed_command", "name": item["command"], **item})
    return {
        "window_days": days,
        "generated_at": now.isoformat(),
        "anomalies": anomalies,
        "unassessed_cadence": unassessed,
        "running_commands": running,
        "unfinished_unverified": unverified,
    }


def render_anomalies_text(report: dict[str, Any]) -> str:
    """Plain-text anomaly list, one line per finding, with counts by kind."""
    lines = [f"Anomalies, last {report['window_days']} days  (checked {report['generated_at'][:19]}Z)"]
    anomalies = report["anomalies"]
    if not anomalies:
        lines.append("  None found.")
    counts: dict[str, int] = defaultdict(int)
    for item in anomalies:
        counts[item["kind"]] += 1
        lines.append(f"  [{item['kind']}] {item['detail']}")
    if counts:
        lines.append("  Totals: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    if report.get("running_commands"):
        lines.append(f"  {len(report['running_commands'])} commands are still running.")
    if report.get("unfinished_unverified"):
        lines.append(
            f"  {len(report['unfinished_unverified'])} commands started without a finish event "
            "and have no recorded process id (liveness unknown)."
        )
    if report["unassessed_cadence"]:
        lines.append(
            f"  {len(report['unassessed_cadence'])} loaded datasets have a cadence wording "
            "this check does not assess (see `runs status`)."
        )
    return "\n".join(lines)


def build_status(conn: Connection, *, days: int = 30, limit: int = 20) -> dict[str, Any]:
    """Everything the static status page shows: anomalies, recent commands, dataset freshness."""
    now = datetime.now(UTC)
    anomalies = build_anomalies(conn, days=days, now=now)
    datasets = follow_successors(conn.execute(_DATASETS).fetchall())
    return {
        **anomalies,
        "commands": conn.execute(_RECENT_COMMANDS, {"days": days, "limit": limit}).fetchall(),
        "datasets": dataset_freshness(datasets, now),
    }


def _esc(value: Any) -> str:
    """HTML-escape any cell; ``None`` becomes an em dash."""
    if value is None:
        return "&mdash;"
    return html.escape(str(value))


def render_status_html(status: dict[str, Any]) -> str:
    """Self-contained static HTML status page (inline CSS, no external assets or scripts)."""
    anomalies = status["anomalies"]
    commands = status["commands"]
    datasets = status["datasets"]
    stale = [d for d in datasets if d["state"] == "stale"]
    slow_fail = sum(1 for a in anomalies if a["kind"] in {"repeated_failure", "stuck_run", "crashed_command"})

    def table(headers: list[str], rows: list[list[Any]], empty: str) -> str:
        if not rows:
            return f'<p class="muted">{_esc(empty)}</p>'
        head = "".join(f"<th>{_esc(h)}</th>" for h in headers)
        body = "".join("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in row) + "</tr>" for row in rows)
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

    anomaly_rows = [
        [a["kind"], a.get("name", ""), a.get("detail", ""), a.get("command_id") or a.get("run_id") or ""]
        for a in anomalies
    ]
    command_rows = [
        [c["started_at"], c["command"], c["seconds"], c["exit_code"], c["command_id"]] for c in commands
    ]
    dataset_rows = [
        [d["dataset_id"], d["refresh_cadence"], d["last_success"], d["age_days"], d["state"]] for d in datasets
    ]
    running_rows = [
        [c["command"], c["at"], c["command_id"]] for c in status.get("running_commands", [])
    ]
    tiles = [
        ("Anomalies", len(anomalies)),
        ("Failing or stuck", slow_fail),
        ("Stale datasets", len(stale)),
        ("Commands shown", len(commands)),
        ("Still running", len(status.get("running_commands", []))),
    ]
    tile_html = "".join(
        f'<div class="tile"><div class="num">{_esc(n)}</div><div class="lbl">{_esc(lbl)}</div></div>'
        for lbl, n in tiles
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OpenDiscourse command center &mdash; status</title>
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; margin: 0; padding: 24px;
         background: #f7f7f5; color: #1d1d1b; line-height: 1.45; }}
  h1 {{ font-size: 1.5rem; margin: 0 0 4px; }}
  h2 {{ font-size: 1.1rem; margin: 28px 0 8px; }}
  .muted {{ color: #666; font-size: 0.9rem; }}
  .tiles {{ display: flex; flex-wrap: wrap; gap: 12px; margin: 18px 0; }}
  .tile {{ background: #fff; border: 1px solid #ddd; border-radius: 8px; padding: 12px 18px; min-width: 130px; }}
  .num {{ font-size: 1.6rem; font-weight: 600; }}
  .lbl {{ font-size: 0.8rem; color: #555; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; font-size: 0.88rem; }}
  th, td {{ text-align: left; padding: 6px 10px; border-bottom: 1px solid #e5e5e0; vertical-align: top; }}
  th {{ background: #ecece6; font-weight: 600; }}
  td {{ word-break: break-word; }}
</style>
</head>
<body>
<h1>OpenDiscourse command center</h1>
<p class="muted">Generated {_esc(status["generated_at"])} &middot; window {_esc(status["window_days"])} days &middot; read-only snapshot</p>
<div class="tiles">{tile_html}</div>
<h2>Anomalies</h2>
{table(["kind", "subject", "detail", "id"], anomaly_rows, "No anomalies found.")}
<h2>Running commands</h2>
{table(["command", "started", "command id"], running_rows, "No command is currently running.")}
<p class="muted">{_esc(len(status.get("unfinished_unverified", [])))} started commands have no finish event and no recorded process id (liveness unknown).</p>
<h2>Recent commands</h2>
{table(["started", "command", "seconds", "exit", "command id"], command_rows, "No commands recorded in this window.")}
<h2>Dataset freshness</h2>
{table(["dataset", "cadence", "last success", "age (days)", "state"], dataset_rows, "No datasets registered.")}
<p class="muted">Rows are diagnostic evidence only. Flags compare each thing against its own recent history; they do not change or judge data.</p>
</body>
</html>
"""


def write_status_html(status: dict[str, Any], output: Path, *, force: bool = False) -> Path:
    """Write the status page to ``output``; refuses to overwrite unless ``force`` is set."""
    if output.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing report: {output}")
    page = render_status_html(status)
    output.parent.mkdir(parents=True, exist_ok=True)
    if force:
        output.write_text(page, encoding="utf-8")
    else:
        with output.open("x", encoding="utf-8") as handle:  # exclusive create; races raise
            handle.write(page)
    return output


# The newest complete load of each command stays however old it is: `refresh-sources` and `build` read it to know what
# is loaded, and a load that is due once a year would otherwise look as if it had never run.
_PRUNABLE = """
    SELECT c.command_id FROM ingest.command_run c
    WHERE c.started_at < now() - make_interval(days => %(days)s)
      AND NOT (c.exit_code IN (0, 2) AND NOT EXISTS (
          SELECT 1 FROM ingest.command_run newer
          WHERE newer.argv = c.argv AND newer.exit_code IN (0, 2)
            AND (newer.finished_at, newer.command_id) > (c.finished_at, c.command_id)))
"""


def prune_commands(conn: Connection, *, keep_days: int = 90, dry_run: bool = False) -> dict[str, Any]:
    """Delete command history older than ``keep_days``, but never the newest complete run of a command; never touches facts."""
    if keep_days < 7:
        raise ValueError("keep_days must be at least 7")
    counts = conn.execute(
        f"""
        WITH old AS MATERIALIZED ({_PRUNABLE})
        SELECT (SELECT count(*) FROM old) AS commands,
               (SELECT count(*) FROM ingest.span s WHERE s.command_id IN (SELECT command_id FROM old)) AS spans
        """,
        {"days": keep_days},
    ).fetchone()
    result = {
        "keep_days": keep_days,
        "dry_run": dry_run,
        "commands": counts["commands"],
        "spans": counts["spans"],
        "deleted_commands": 0,
        "deleted_spans": 0,
    }
    if dry_run:
        return result
    # Delete the spans first so the exact count removed by this call is known even if
    # another prune runs at the same moment (the foreign key would cascade them anyway).
    removed_spans = conn.execute(
        f"""
        DELETE FROM ingest.span
        WHERE command_id IN ({_PRUNABLE})
        RETURNING span_id
        """,
        {"days": keep_days},
    ).fetchall()
    deleted = conn.execute(
        f"""
        DELETE FROM ingest.command_run
        WHERE command_id IN ({_PRUNABLE})
        RETURNING command_id
        """,
        {"days": keep_days},
    ).fetchall()
    result["deleted_commands"] = len(deleted)
    result["deleted_spans"] = len(removed_spans)
    return result
