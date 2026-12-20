"""``research-db runs``: look back through recorded commands and their timed steps."""

from __future__ import annotations

import json
from typing import Any

import typer

from .db import connect

runs_app = typer.Typer(help="Command history: list, show, errors, slowest (needs the database).")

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
    kind: str | None = typer.Option(None, help="Step kind: run or http."),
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
