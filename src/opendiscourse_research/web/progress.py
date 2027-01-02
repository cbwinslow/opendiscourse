"""What is loaded, what is loading and what the data checks say, for the loading page of the website.

Read from what the database records by itself: ``ingest.run`` (each load of a source), ``ingest.command_run`` (each finished
command) and ``ingest.data_check``. The build list is not used: it only knows loads that were started with its exact commands.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg

from ..data_checks import KNOWN, MANIFEST, Check, load_checks, load_known
from .queries import ReadOnlyConnection, serialize_rows

LOADING = ("load-%", "sync-%", "download-%", "backfill-%", "refresh-%", "link-%", "build-marts%", "recover-%", "ingest%")

_RUNNING = """
SELECT r.dataset_id, coalesce(d.title, r.dataset_id) AS title, r.started_at, r.started_at < now() - interval '24 hours' AS long
FROM ingest.run r LEFT JOIN catalog.dataset d USING (dataset_id)
WHERE r.status = 'running' ORDER BY r.started_at DESC
"""
_RECENT = """
SELECT command, argv, started_at, finished_at, seconds, exit_code, error FROM ingest.command_run
WHERE finished_at > now() - interval '24 hours' AND command LIKE ANY(%s) ORDER BY finished_at DESC LIMIT 50
"""
_SOURCES = """
WITH load AS (
  SELECT dataset_id, max(finished_at) FILTER (WHERE status IN ('succeeded', 'partial')) AS loaded_at,
         (array_agg(status ORDER BY started_at DESC))[1] AS last_status
  FROM ingest.run WHERE status <> 'running' GROUP BY dataset_id
), newest AS (
  SELECT DISTINCT ON (check_id) check_id, dataset_id, status, problem_count, problems, checked_at
  FROM ingest.data_check ORDER BY check_id, checked_at DESC
), checked AS (
  SELECT dataset_id, count(*) FILTER (WHERE status = 'pass') AS passed, count(*) FILTER (WHERE status <> 'not_loaded') AS checks, min(checked_at) AS checked_at,
         coalesce(jsonb_agg(jsonb_build_object('check_id', check_id, 'status', status, 'problem_count', problem_count,
           'problems', problems, 'checked_at', checked_at) ORDER BY check_id) FILTER (WHERE status IN ('fail', 'could_not_run')), '[]') AS failing
  FROM newest WHERE check_id = ANY(%s::text[]) OR %s::text[] IS NULL GROUP BY dataset_id
)
SELECT dataset_id, coalesce(d.title, dataset_id) AS title, l.loaded_at, l.last_status, coalesce(c.passed, 0) AS passed, coalesce(c.checks, 0) AS checks,
       c.checked_at, coalesce(c.failing, '[]') AS failing
FROM load l FULL JOIN checked c USING (dataset_id) LEFT JOIN catalog.dataset d USING (dataset_id)
WHERE l.loaded_at IS NOT NULL OR l.last_status = 'failed' OR c.checks > 0 ORDER BY title
"""


def _checks(path: Path) -> list[Check]:
    """The checks of this installation; none when the website runs without the project folder."""
    return load_checks(path) if path.is_file() else []


def _state(row: dict[str, Any]) -> str:
    """One word for the page. Passing its checks is all that "passed" says: a check can only see what it was written for."""
    if row["last_status"] == "failed":  # also after an earlier good load: the failed one may have left changed rows behind
        return "failed"
    if any(check["status"] == "fail" for check in row["failing"]):
        return "problems"
    if row["failing"]:
        return "could_not_run"
    if not row["checks"]:
        return "unchecked"
    if row["loaded_at"] and row["loaded_at"] > row["checked_at"]:
        return "changed"
    return "passed"


def _parts(conn: ReadOnlyConnection, checks: list[Check]) -> tuple[list[dict[str, Any]], list[str]]:
    """Held and published number of parts of each source that says how to count them, and the titles of those that could not be counted."""
    found, unread = [], []
    for check in checks:
        if not check.parts:
            continue
        try:
            rows = conn.execute(check.parts).fetchall()
        except (psycopg.errors.UndefinedTable, psycopg.errors.QueryCanceled):
            unread.append(check.id)
            if isinstance(conn, psycopg.Connection):
                conn.rollback()
            continue
        found += [{"dataset_id": check.dataset, "title": r["item"], "unit": r["unit"], "held": r["held"], "published": r["published"]} for r in rows]
    return sorted(found, key=lambda p: (p["held"] >= p["published"], p["title"])), unread


def get_progress(conn: ReadOnlyConnection, manifest: Path = MANIFEST, known_errors: Path = KNOWN) -> dict[str, Any]:
    """Loads running now, loads of the last 24 hours, sources loaded in parts, and every source with its checks."""
    checks = _checks(manifest)
    titles = {c.id: c.title for c in checks}
    known = list(titles) or None  # a check that was renamed or removed keeps its last result for ever; leave it out
    parts, unread = _parts(conn, checks)
    sources = conn.execute(_SOURCES, (known, known)).fetchall()
    lines = load_known(known_errors) if known_errors.is_file() else {}
    confirmed: dict[str, int] = {}
    for check in checks:
        confirmed[check.dataset] = confirmed.get(check.dataset, 0) + len(lines.get(check.id, ()))
    for row in sources:
        row["state"] = _state(row)
        if printed := confirmed.get(row["dataset_id"]):  # these do not fail a check, so "passed" alone would hide them
            row["title"] += f" ({printed:,} known {'error' if printed == 1 else 'errors or gaps'} of the publisher)"
        for problem in row["failing"]:
            problem["title"] = titles.get(problem["check_id"], problem["check_id"])
    recent = conn.execute(_RECENT, (list(LOADING),)).fetchall()
    for row in recent:
        row["line"] = " ".join(row.pop("argv") or [row["command"]])
    return {
        "running": serialize_rows(conn.execute(_RUNNING).fetchall()), "recent": serialize_rows(recent),
        "parts": parts, "parts_unread": unread, "sources": serialize_rows(sources),
    }
