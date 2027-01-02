"""Checks on loaded data: gaps, broken joins, impossible values, totals that differ from the publisher's.

``inventory/checks.yaml`` holds each check as one read-only query that returns the *problems* it finds
(``item``, ``detail``); no rows means it passed. Results are kept in ``ingest.data_check``, so a failing
check shows up in ``research-db runs anomalies``, the alert file and the status page until it passes.

Checks decide by fixed rules only. A check that finds no problem because its data is not loaded says ``not_loaded``,
not ``pass``: nothing was proven. A problem that a person confirmed to be the publisher's own is listed, word for word, in
``inventory/corrections/known_errors.yaml``; it is counted and shown but does not fail the check. Any other problem does.
"""

from __future__ import annotations

import hashlib
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg
import yaml
from psycopg.types.json import Jsonb

from .command_tracker import current_command_id
from .config import PROJECT_ROOT
from .db import connect
from .spans import span
from .telemetry import emit, redact

MANIFEST = PROJECT_ROOT / "inventory" / "checks.yaml"
KEEP = 20  # problems stored per check; the count is always complete
FAST_LIMIT, SLOW_LIMIT = "60s", "30min"
KNOWN = PROJECT_ROOT / "inventory" / "corrections" / "known_errors.yaml"
SECOND_LIMIT = "10min"  # for a quick check that reached its limit, which a load on the same disk can cause


@dataclass(frozen=True)
class Check:
    """One rule about the data."""

    id: str
    dataset: str
    title: str
    sql: str
    severity: str = "error"
    slow: bool = False
    needs: str = ""  # the table, with a WHERE where several datasets share it, that has rows once this data is loaded
    each: str = ""  # a query listing values; the check runs once per value (%(each)s), so each part gets its own time limit
    parts: str = ""  # a quick query (item, unit, held, published) for the loading page, for a source that arrives in parts


def load_checks(path: Path = MANIFEST) -> list[Check]:
    """Read the checks and refuse a repeated id or unknown severity."""
    checks = [Check(**raw) for raw in yaml.safe_load(path.read_text(encoding="utf-8"))["checks"]]
    ids = [c.id for c in checks]
    if len(set(ids)) != len(ids) or any(c.severity not in ("error", "warning") for c in checks):
        raise ValueError("a check id is repeated or a severity is not error/warning")
    if silent := [c.id for c in checks if not c.needs and c.sql not in BUILT_IN]:
        raise ValueError(f"these checks do not say which data they need: {', '.join(silent)}")
    return checks


def load_known(path: Path = KNOWN) -> dict[str, set[str]]:
    """The confirmed problems of each check, word for word."""
    known: dict[str, set[str]] = {}
    for error in yaml.safe_load(path.read_text(encoding="utf-8"))["errors"]:
        if problems := error.get("problems"):
            known.setdefault(error["record"].removeprefix("check "), set()).update(problems)
    return known


def _sampled_files(conn: psycopg.Connection, sample: int = 200) -> list[str]:
    """Re-read a random sample of kept files (or their verified archive member) and compare checksums."""
    rows = conn.execute(
        "SELECT artifact_key, local_path, checksum_sha256, metadata FROM ingest.artifact TABLESAMPLE BERNOULLI (1) "
        "WHERE checksum_sha256 IS NOT NULL AND bytes_downloaded < 50000000 AND status IN ('downloaded', 'loaded', 'validated') LIMIT %s",
        (sample,),
    ).fetchall()
    problems = []
    for row in rows:
        path = Path(row["local_path"])
        copy_removed = (row.get("metadata") or {}).get("copy_removed")
        if path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        elif isinstance(copy_removed, dict) and copy_removed.get("same_bytes_in") and copy_removed.get("member"):
            archive = Path(copy_removed["same_bytes_in"])
            member = str(copy_removed["member"])
            if not archive.is_file():
                problems.append(f"{row['artifact_key']}: file is missing (and archive {archive.name} is missing)")
                continue
            try:
                with zipfile.ZipFile(archive) as zf, zf.open(member) as fh:
                    digest = hashlib.sha256(fh.read()).hexdigest()
            except (KeyError, zipfile.BadZipFile, OSError):
                problems.append(f"{row['artifact_key']}: file is missing (and member {member} unreadable in {archive.name})")
                continue
        else:
            problems.append(f"{row['artifact_key']}: file is missing")
            continue
        if digest != row["checksum_sha256"]:
            problems.append(f"{row['artifact_key']}: file changed since it was downloaded")
    return problems


def _unbuilt_views(conn: psycopg.Connection) -> list[str]:
    """Report tables and views that the code defines but the database does not have, once any of them was built."""
    built = {row["name"] for row in conn.execute("SELECT relname AS name FROM pg_class WHERE relnamespace = to_regnamespace('mart')").fetchall()}
    defined = {path.stem for path in (PROJECT_ROOT / "dbt" / "models" / "marts").rglob("*.sql")}
    if not defined & built:
        return []
    return [f"{name}: not built; run `research-db build-marts --select {name}`" for name in sorted(defined - built)]


BUILT_IN: dict[str, Callable[[psycopg.Connection], list[str]]] = {"kept_files": _sampled_files, "unbuilt_views": _unbuilt_views}


def _problems(conn: psycopg.Connection, check: Check) -> list[str]:
    if check.sql in BUILT_IN:
        return BUILT_IN[check.sql](conn)
    if not check.each:
        return [f"{row['item']}: {row['detail']}" for row in conn.execute(check.sql).fetchall()]
    values = [next(iter(row.values())) for row in conn.execute(check.each).fetchall()]
    return [f"{row['item']}: {row['detail']}" for value in values for row in conn.execute(check.sql, {"each": value}).fetchall()]


def _judge(check: Check, limit: str) -> tuple[str, list[str]]:
    """Status and problems of one check, in a read-only transaction of its own; reaching the time limit raises ``QueryCanceled``."""
    with connect() as conn:
        conn.read_only = True
        try:
            conn.execute(f"SET LOCAL statement_timeout = '{limit}'")
            if problems := _problems(conn, check):
                return "fail", problems
            loaded = not check.needs or conn.execute(f"SELECT 1 FROM {check.needs} LIMIT 1").fetchone()
            return ("pass" if loaded else "not_loaded"), []
        except psycopg.errors.QueryCanceled:
            raise
        except (psycopg.Error, OSError) as exc:
            return "could_not_run", [redact(f"{type(exc).__name__}: {exc}")[:300]]
        finally:
            conn.rollback()


def run_checks(
    checks: list[Check], *, only: set[str] | None = None, slow: bool = False, report: Callable[[str], None] = lambda text: None,
) -> list[dict[str, Any]]:
    """Run each chosen check in its own read-only transaction, store and return every result."""
    unknown = (only or set()) - {c.id for c in checks} - {c.dataset for c in checks}
    if unknown:
        raise ValueError(f"unknown check or dataset: {', '.join(sorted(unknown))}")
    chosen = [c for c in checks if ({c.id, c.dataset} & only if only else (slow or not c.slow))]
    confirmed = load_known()
    results = []
    for number, check in enumerate(chosen, start=1):
        report(f"check {number} of {len(chosen)}: {check.title}")
        started = time.monotonic()
        status, problems = "could_not_run", []
        for limit in (SLOW_LIMIT,) if check.slow else (FAST_LIMIT, SECOND_LIMIT):
            try:
                with span("check", check.id):
                    status, problems = _judge(check, limit)
                break
            except psycopg.errors.QueryCanceled:
                problems = [f"stopped after {limit}: the server may be busy; run `research-db check-data --only {check.id}` when no load runs"]
                report(f"{check.id}: no answer within {limit}")
        known = 0
        if status == "fail":  # only the problems nobody confirmed at the source are new
            new = [text for text in problems if text not in confirmed.get(check.id, ())]
            known, problems = len(problems) - len(new), new
            status = "fail" if new else "pass"
        result = {
            "check_id": check.id, "dataset_id": check.dataset, "title": check.title, "severity": check.severity, "status": status,
            "problem_count": len(problems), "problems": problems[:KEEP], "known": known, "seconds": round(time.monotonic() - started, 3),
        }
        if status not in ("pass", "not_loaded"):
            emit("data_check", level=check.severity, message=f"{check.id} {status}", check_id=check.id, problem_count=len(problems))
        results.append(result)
    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO ingest.data_check (check_id, dataset_id, severity, status, problem_count, problems, seconds, command_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [(r["check_id"], r["dataset_id"], r["severity"], r["status"], r["problem_count"], Jsonb(r["problems"]), r["seconds"], current_command_id())
                 for r in results],
            )
        conn.commit()
    return results


def render_text(results: list[dict[str, Any]]) -> str:
    """Plain text: failures first with examples, then what is not loaded, then the passes."""
    order = {"fail": 0, "could_not_run": 1, "not_loaded": 2, "pass": 3}
    words = {"fail": "FAILED", "could_not_run": "COULD NOT RUN", "not_loaded": "not loaded", "pass": "passed"}
    lines = []
    for r in sorted(results, key=lambda r: order[r["status"]]):
        lines.append(f"{words[r['status']]:<14}{r['title']} [{r['check_id']}]" + (f" - {r['problem_count']} problems" if r["status"] == "fail" else "")
                     + (f" ({r['known']} known errors of the publisher, see inventory/corrections/known_errors.yaml)" if r.get("known") else ""))
        lines += [f"                {text}" for text in (r["problems"][:5] if r["status"] != "pass" else [])]
    passed = sum(r["status"] == "pass" for r in results)
    absent = sum(r["status"] == "not_loaded" for r in results)
    return "\n".join([*lines, f"{passed} of {len(results)} checks passed." + (f" {absent} had nothing to check: their data is not loaded." if absent else "")])
