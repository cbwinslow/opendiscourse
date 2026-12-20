"""``research-db runs``: look back through recorded commands and their timed steps."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import typer

from .db import connect

runs_app = typer.Typer(
    help="Command history: list, show, errors, slowest, anomalies, status, alert, prune (needs the database)."
)

_COMMANDS = """
SELECT command_id, command, started_at, seconds, exit_code
FROM ingest.command_run
WHERE started_at >= now() - make_interval(days => %(days)s)
  AND (%(command)s::text IS NULL OR command = %(command)s)
ORDER BY started_at DESC
LIMIT %(limit)s
"""
_ERRORS = """
SELECT command_id, command, started_at, seconds, exit_code, left(error, 400) AS error
FROM ingest.command_run
WHERE exit_code <> 0 AND started_at >= now() - make_interval(days => %(days)s)
ORDER BY started_at DESC
LIMIT %(limit)s
"""
_SLOWEST = """
SELECT s.kind, s.name, s.seconds, s.status, c.command, c.command_id, s.started_at
FROM ingest.span s JOIN ingest.command_run c USING (command_id)
WHERE s.started_at >= now() - make_interval(days => %(days)s)
  AND (%(kind)s::text IS NULL OR s.kind = %(kind)s)
ORDER BY s.seconds DESC
LIMIT %(limit)s
"""
_ONE = "SELECT * FROM ingest.command_run WHERE command_id = %(id)s"
_SPANS = """
SELECT seq, parent_seq, kind, name, seconds, status, run_id, fields
FROM ingest.span WHERE command_id = %(id)s ORDER BY seq
"""


def _rows(sql: str, **params: Any) -> list[dict[str, Any]]:
    with connect() as conn:
        return conn.execute(sql, params).fetchall()


def _emit(rows: list[dict[str, Any]], as_json: bool, columns: list[str]) -> None:
    if as_json:
        typer.echo(json.dumps(rows, indent=2, default=str))
        return
    if not rows:
        typer.echo("Nothing recorded for that window.")
        return
    for row in rows:
        typer.echo("  ".join(str(row[c])[:60] if c != "error" else str(row[c]) for c in columns))


def render_tree(command: dict[str, Any], spans: list[dict[str, Any]]) -> str:
    """Indented call tree of one command: each step with its time and status."""
    lines = [
        f"{command['command']}  exit {command['exit_code']}  {command['seconds']}s  ({command['command_id']})"
    ]
    if command.get("error"):
        lines.append(f"  error: {str(command['error'])[-400:]}")
    depth: dict[int, int] = {}
    for item in spans:
        level = depth.get(item["parent_seq"], -1) + 1
        depth[item["seq"]] = level
        mark = "" if item["status"] == "ok" else "  [error]"
        lines.append(f"{'  ' * (level + 1)}{item['kind']}: {item['name']}  {item['seconds']}s{mark}")
    return "\n".join(lines)


@runs_app.command("list")
def list_runs(
    days: int = typer.Option(7, help="Look back this many days."),
    command: str | None = typer.Option(None, help="Only this command name, e.g. 'sync-votes'."),
    limit: int = typer.Option(30, min=1),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Recent commands, newest first."""
    _emit(_rows(_COMMANDS, days=days, command=command, limit=limit), as_json,
          ["started_at", "command", "seconds", "exit_code", "command_id"])


@runs_app.command("errors")
def errors(
    days: int = typer.Option(7), limit: int = typer.Option(20, min=1), as_json: bool = typer.Option(False, "--json")
) -> None:
    """Commands that exited with an error, with the failure text."""
    _emit(_rows(_ERRORS, days=days, limit=limit), as_json,
          ["started_at", "command", "exit_code", "command_id", "error"])


@runs_app.command("slowest")
def slowest(
    days: int = typer.Option(7),
    kind: str | None = typer.Option(None, help="Step kind: run, http or sql."),
    limit: int = typer.Option(15, min=1),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """The slowest timed steps across recent commands."""
    _emit(_rows(_SLOWEST, days=days, kind=kind, limit=limit), as_json,
          ["seconds", "kind", "name", "status", "command", "command_id"])


@runs_app.command("show")
def show(command_id: str, as_json: bool = typer.Option(False, "--json")) -> None:
    """One command with its call tree."""
    found = _rows(_ONE, id=command_id)
    if not found:
        typer.echo(f"No command {command_id}.")
        raise typer.Exit(1)
    spans = _rows(_SPANS, id=command_id)
    if as_json:
        typer.echo(json.dumps({"command": found[0], "spans": spans}, indent=2, default=str))
    else:
        typer.echo(render_tree(found[0], spans))


@runs_app.command("anomalies")
def anomalies(
    days: int = typer.Option(30, min=1, help="History window for baselines and stale checks."),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Flag commands, loads and datasets that look wrong against their own history."""
    from . import monitor

    with connect() as conn:
        report = monitor.build_anomalies(conn, days=days)
    typer.echo(json.dumps(report, indent=2, default=str) if as_json else monitor.render_anomalies_text(report))


@runs_app.command("alert")
def alert(
    days: int = typer.Option(30, min=1, help="History window for baselines and stale checks."),
    target: str | None = typer.Option(
        None, "--file", help="Alert JSON-lines file (default: logs/alerts.jsonl)."
    ),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Record new and resolved anomalies in an alert file and the telemetry log."""
    from . import alerts, monitor
    from .config import settings

    with connect() as conn:
        report = monitor.build_anomalies(conn, days=days)
    path = Path(target) if target else alerts.default_alert_file()
    result = alerts.run_alerts(report, path, webhook_url=settings.alert_webhook_url)
    delivery = result["delivery"]
    if as_json:
        typer.echo(json.dumps(result, indent=2, default=str))
    else:
        total_new, total_resolved = len(result["new"]), len(result["resolved"])
        typer.echo(f"{total_new} new, {total_resolved} resolved; alert file {result['file']}.")
        for item in result["new"]:
            typer.echo(f"  NEW [{item['kind']}] {item['detail']}")
        for item in result["resolved"]:
            typer.echo(f"  RESOLVED [{item['kind']}] {item['detail']}")
        if delivery["error"]:
            where = delivery["url_host"] or "configured webhook"
            typer.secho(f"Alert webhook delivery to {where} failed: {delivery['error']}", err=True, fg=typer.colors.RED)
        elif delivery["sent"]:
            typer.echo(f"Delivered {delivery['sent']} alert change(s) to {delivery['url_host'] or 'webhook'}.")
        if delivery.get("dropped"):
            typer.secho(
                f"Webhook queue capped at {alerts.MAX_PENDING}; dropped {delivery['dropped']} oldest change(s).",
                err=True,
                fg=typer.colors.YELLOW,
            )
        if result.get("warning"):
            typer.secho(result["warning"], err=True, fg=typer.colors.YELLOW)
        if result.get("error"):
            typer.secho(f"Alert file not updated: {result['error']}", err=True, fg=typer.colors.RED)
    if result.get("error") or delivery["error"]:
        raise typer.Exit(1)


@runs_app.command("status")
def status(
    days: int = typer.Option(30, min=1, help="History window for baselines and lists."),
    out: str = typer.Option("command-status.html", help="Destination HTML file."),
    force: bool = typer.Option(False, "--force", help="Replace an existing report file."),
) -> None:
    """Write a static HTML status page: anomalies, recent commands and dataset freshness."""
    from . import monitor

    with connect() as conn:
        report = monitor.build_status(conn, days=days)
    try:
        path = monitor.write_status_html(report, Path(out), force=force)
    except FileExistsError as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(f"Wrote {path} ({len(report['anomalies'])} anomalies, {len(report['datasets'])} datasets).")


@runs_app.command("prune")
def prune(
    keep_days: int = typer.Option(90, min=7, help="Keep command history newer than this many days."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show how many rows would be deleted."),
) -> None:
    """Delete command history older than a retention window (spans cascade; facts untouched)."""
    from . import monitor

    with connect() as conn:
        result = monitor.prune_commands(conn, keep_days=keep_days, dry_run=dry_run)
        conn.commit()
    if dry_run:
        typer.echo(
            f"Would delete {result['commands']} commands and {result['spans']} spans "
            f"older than {result['keep_days']} days."
        )
    else:
        typer.echo(
            f"Deleted {result['deleted_commands']} commands and {result['deleted_spans']} spans "
            f"older than {result['keep_days']} days."
        )
