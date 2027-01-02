"""Bring every loaded source that publishes updates up to date: ``research-db refresh-sources``.

``inventory/build.yaml`` says how often each load is due again (``refresh_days``). This module asks which of those
are overdue and runs them, most overdue first, inside a time budget. It differs from ``research-db build`` on purpose:
it never starts a source that is not loaded yet, and never fills in old periods, so it is safe on a timer.
``refresh-congress`` owns the daily Congress loads; they are left to it.

What was loaded when comes from the command ledger (``ingest.command_run``) and, for loads older than that ledger,
from the last successful run of the step's ``dataset`` (``ingest.run``).
"""

from __future__ import annotations

import contextlib
import re
import shlex
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from . import build
from .config import settings
from .db import connect
from .file_lock import lock_exclusive, unlock
from .ingestion.refresh_congress import build_refresh_plan

Command = tuple[str, ...]
#: A new year or cycle may have nothing published for a while; a failure on it is then a wait, not an error.
#: The period before it runs the same loader, so a broken loader still shows as a failure.
WAIT_DAYS = 180
#: The newest period and the one before it: a year goes on being corrected after it ends.
PERIODS = 2
#: Options that change how fast a load runs, not what it loads.
_PACE = ("--batch", "--rate-limit")
_PERIOD_OPTIONS = ("--year", "--fiscal-year", "--cycle", "--congress")
#: A run with one of these did not load the whole thing, so it does not count as a refresh.
_NOT_A_LOAD = {"--help", "--dry-run", "--limit", "--list"}


@dataclass(frozen=True)
class Load:
    """What one command loads: the same ``what`` for every period, and the periods it covers."""

    what: Command
    first: int | None = None
    last: int | None = None

    def covers(self, other: Load) -> bool:
        """Whether running this also did the work of ``other``."""
        if self.what != other.what:
            return False
        if other.first is None or other.last is None:
            return self.first is None
        return self.first is not None and self.last is not None and self.first <= other.first and other.last <= self.last


def describe(command: Command) -> Load | None:
    """The load a command stands for, or None when it is not a complete load. ``--refresh`` and pacing options do not matter."""
    if _NOT_A_LOAD & set(command):
        return None
    what: list[str] = []
    first = last = None
    words = iter(command)
    for word in words:
        if word == "--refresh":
            continue
        if word in _PACE:
            next(words, None)
            continue
        if word in (*_PERIOD_OPTIONS, "--from-year", "--to-year"):
            value = next(words, "")
            if not value.isdigit() or (word in _PERIOD_OPTIONS and first is not None):
                return None  # several periods in one command: not a shape the build list uses
            if word != "--to-year":
                first = int(value)
            if word != "--from-year":
                last = int(value)
            continue
        what.append(word)
    return Load(tuple(what), first, last)


@dataclass(frozen=True)
class Run:
    """The newest try of one exact command, and its newest success."""

    command: Command
    tried_at: datetime
    loaded_at: datetime | None
    exit_code: int | None


@dataclass(frozen=True)
class Due:
    """One command to run now."""

    step: build.Step
    command: Command
    position: int
    last: datetime | None
    overdue: float
    waiting: bool = False


@dataclass
class Plan:
    """What is due now, and every other refreshable step with the reason it is not."""

    due: list[Due] = field(default_factory=list)
    current: list[str] = field(default_factory=list)
    not_loaded: list[str] = field(default_factory=list)
    missing_key: dict[str, str] = field(default_factory=dict)


def refreshable(steps: list[build.Step]) -> list[build.Step]:
    """Steps with a refresh interval that the daily Congress refresh does not already run."""
    daily = {word for step in build_refresh_plan([119], has_key=True) for word in step.argv}
    return [s for s in steps if s.refresh_days is not None and not s.derived and s.commands[0][0] not in daily]


def command_history(conn: Any) -> list[Run]:
    """Newest try and newest success of every exact command. Exit code 2 is kept: only the step knows if it means gaps."""
    rows = conn.execute(
        """
        SELECT argv, max(finished_at) AS tried_at, max(finished_at) FILTER (WHERE exit_code IN (0, 2)) AS loaded_at,
               (array_agg(exit_code ORDER BY finished_at DESC) FILTER (WHERE exit_code IN (0, 2)))[1] AS exit_code
        FROM ingest.command_run GROUP BY argv
        """
    ).fetchall()
    return [Run(tuple(r["argv"]), r["tried_at"], r["loaded_at"], r["exit_code"]) for r in rows]


def dataset_history(conn: Any) -> dict[str, datetime]:
    """When each dataset last loaded, from the run ledger, which is never pruned."""
    rows = conn.execute(
        "SELECT dataset_id, max(finished_at) AS loaded_at FROM ingest.run "
        "WHERE status IN ('succeeded', 'partial') AND finished_at IS NOT NULL GROUP BY dataset_id"
    ).fetchall()
    return {r["dataset_id"]: r["loaded_at"] for r in rows}


def period_start(command: Command) -> date | None:
    """First day of the year, fiscal year or two-year cycle a command loads."""
    load = describe(command)
    if load is None or load.first is None:
        return None
    if "--fiscal-year" in command:
        return date(load.first - 1, 10, 1)
    if "--cycle" in command:
        return date(load.first - 1, 1, 1)
    return date(load.first, 1, 1)


def make_plan(steps: list[build.Step], history: list[Run], datasets: dict[str, datetime], *, now: datetime) -> Plan:
    """Decide what is due. Reads nothing and runs nothing."""
    plan = Plan()
    known = [(describe(run.command), run) for run in history]
    for step in refreshable(steps):
        loads = [describe(command) for command in step.commands]
        mine = [(load, run) for load, run in known if load and loads[0] and load.what == loads[0].what]
        good = [(load, run) for load, run in mine if run.loaded_at and (run.exit_code == 0 or step.gaps)]
        dataset_at = datasets.get(step.dataset) if step.dataset else None
        if not good and dataset_at is None:
            plan.not_loaded.append(step.id)
            continue
        if step.key and not build.has_key(step.key):
            plan.missing_key[step.id] = step.key
            continue
        every = timedelta(days=step.refresh_days or 0)
        found = []
        for position, (command, load) in enumerate(zip(step.commands, loads, strict=True)):
            if position >= PERIODS and not step.refresh_all:
                break
            if load is None:
                raise ValueError(f"build step {step.id!r} has a command refresh-sources cannot read: {shlex.join(command)}")
            last = max((run.loaded_at for other, run in good if run.loaded_at and other.covers(load)), default=None)
            if last is None and len(step.commands) == 1:
                last = dataset_at
            start = period_start(command)
            waiting = position == 0 and last is None and start is not None and (now.date() - start).days < WAIT_DAYS
            if waiting:  # asked already and nothing was there: ask again after a week at most
                tried = max((run.tried_at for other, run in mine if other.covers(load)), default=None)
                if tried and now - tried < min(every, timedelta(days=7)):
                    continue
            if last is None:
                overdue = 1.0
            elif now - last < every - timedelta(hours=6):  # the timer starts a little earlier or later each day
                continue
            else:
                overdue = (now - last) / every
            found.append(Due(step, command, position, last, overdue, waiting))
        found = _join_old_years(found)
        plan.due += found
        if not found:
            plan.current.append(step.id)
    plan.due.sort(key=lambda item: (item.position >= PERIODS, -item.overdue, item.position))
    return plan


def _join_old_years(found: list[Due]) -> list[Due]:
    """Ask for neighbouring old years in one command when it takes ``--from-year`` and ``--to-year``, not in one per year."""
    kept: list[Due] = []
    for item in found:
        load, before = describe(item.command), kept[-1] if kept else None
        other = describe(before.command) if before else None
        if (
            item.position > PERIODS and before and before.position >= PERIODS and "--from-year" in item.command
            and load and other and load.last is not None and other.first == load.last + 1
        ):
            command = list(before.command)
            command[command.index("--from-year") + 1] = str(load.first)
            last = None if item.last is None or before.last is None else min(item.last, before.last)
            kept[-1] = Due(item.step, tuple(command), before.position, last, max(item.overdue, before.overdue))
        else:
            kept.append(item)
    return kept


def overdue_steps(steps: list[build.Step], history: list[Run], datasets: dict[str, datetime], *, now: datetime) -> list[dict[str, Any]]:
    """Loaded steps whose newest success is older than twice their interval plus two days, as ``stale`` anomalies."""
    found = []
    for step in refreshable(steps):
        first = describe(step.commands[0])
        times = [
            run.loaded_at for run in history
            if run.loaded_at and (run.exit_code == 0 or step.gaps) and (load := describe(run.command)) and first and load.what == first.what
        ]
        if not times and step.dataset in datasets:  # a trial load also writes the run ledger, so the command ledger goes first
            times.append(datasets[step.dataset])
        if not times:
            continue
        age, allowed = (now - max(times)).total_seconds() / 86400, 2 * (step.refresh_days or 0) + 2
        if age > allowed:
            found.append({
                "kind": "stale", "name": f"step {step.id}", "last_success": max(times).isoformat(),
                "age_days": round(age, 1), "max_days": allowed,
                "detail": f"{step.title}: last loaded {age:.0f} days ago, due every {step.refresh_days} "
                f"(run research-db refresh-sources --only {step.id})",
            })
    return found


def read_plan(steps: list[build.Step]) -> Plan:
    """The plan for this database, now."""
    with connect() as conn:
        return make_plan(steps, command_history(conn), dataset_history(conn), now=datetime.now(UTC))


@contextlib.contextmanager
def only_one_refresh(report: Callable[[str], None]) -> Iterator[None]:
    """Hold the lock that ``refresh-congress`` and ``refresh-sources`` share, waiting for the other to end."""
    path = Path(settings.data_root) / ".refresh.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as handle:
        report("Waiting for any other refresh to end.")
        lock_exclusive(handle)
        try:
            yield
        finally:
            unlock(handle)


def error_line(text: str | None) -> str | None:
    """The line that names the error. A long error is stored without its start, so it can begin inside a traceback."""
    lines = (text or "").strip().splitlines()
    named = [line for line in lines if re.match(r"[\w.]*(Error|Exception|Timeout|Exit)\b", line)]
    return (named or lines)[-1][:300] if lines else None


def last_error(command: Command) -> str | None:
    """What the newest run of this exact command said went wrong, so that a report can say why."""
    with connect() as conn:
        row = conn.execute(
            "SELECT error FROM ingest.command_run WHERE argv = %s ORDER BY started_at DESC LIMIT 1", (Jsonb(list(command)),)
        ).fetchone()
    return error_line((row or {}).get("error"))


def run(
    plan: Plan,
    *,
    hours: float,
    report: Callable[[str], None],
    runner: Callable[[Command], int] = build.run_command,
    wait: Callable[[Callable[[str], None]], None] = build.wait_for_calm,
    explain: Callable[[Command], str | None] = last_error,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, list[str]]:
    """Run what is due until ``hours`` have passed; a load that has started is always finished."""
    result: dict[str, list[str]] = {k: [] for k in ("loaded", "gaps", "waiting", "failed", "no_room", "not_reached")}
    end = clock() + hours * 3600
    for number, item in enumerate(plan.due, start=1):
        line = shlex.join(item.command)
        if clock() < end:
            wait(report)
        if clock() >= end:
            result["not_reached"].append(line)
            continue
        if short := build.shortage(item.step):
            result["no_room"].append(f"{line}: {short}")
            continue
        report(f"[{number}/{len(plan.due)}] {item.step.title}: research-db {line}")
        started = clock()
        code = runner(item.command)
        if code == 0:
            outcome = "loaded"
        elif code == 2 and item.step.gaps:
            outcome = "gaps"
        else:
            outcome = "waiting" if item.waiting else "failed"
        if outcome in ("waiting", "failed"):
            line += f": {explain(item.command) or 'no error recorded'}"
        result[outcome].append(line)
        report(f"    {outcome} (exit {code}) in {(clock() - started) / 60:.1f} min")
    return result
