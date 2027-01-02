"""Rebuild the whole database from its publishers with one resumable command.

``inventory/build.yaml`` lists every load in dependency order. ``research-db build`` runs each one
as its own ``research-db`` command, so the command ledger (``ingest.command_run``) already records
what finished: a rerun skips those and carries on. One failing load never stops unrelated ones.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import yaml

from . import calm
from .capacity import free_space_floor
from .config import PROJECT_ROOT, settings
from .congress_calendar import current_congress
from .db import connect

MANIFEST = PROJECT_ROOT / "inventory" / "build.yaml"
PROFILES = ("core", "standard", "full")
OVERLOAD_LIMIT_SECONDS = 2 * 3600
Report = Callable[[str], None]


@dataclass(frozen=True)
class Step:
    """One load: a command, or one command per year, Congress or cycle."""

    id: str
    title: str
    group: str
    profile: str
    commands: tuple[tuple[str, ...], ...]
    needs: tuple[str, ...] = ()
    key: str | None = None
    faster_with: str | None = None
    gb: float = 0.0
    hours: float = 0.0
    refresh_days: int | None = None
    refresh_all: bool = False
    derived: bool = False
    gaps: bool = False
    dataset: str | None = None


@dataclass
class Outcome:
    """What a build did, by step id."""

    done: list[str] = field(default_factory=list)
    partial: dict[str, list[str]] = field(default_factory=dict)
    failed: dict[str, list[str]] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)


def _bound(value: int | str, today: date) -> int:
    """Resolve ``this_year``, ``this_fiscal_year``, ``this_congress`` and ``this_cycle`` so the list never goes stale."""
    names = {
        "this_year": today.year,
        "last_year": today.year - 1,
        "this_fiscal_year": today.year + (today.month >= 10),
        "this_congress": current_congress(today),
        "this_cycle": today.year + today.year % 2,
    }
    return names[value] if isinstance(value, str) else int(value)


def load_manifest(path: Path = MANIFEST, *, today: date | None = None) -> list[Step]:
    """Read and check the manifest; steps stay in file order, which must respect ``needs``."""
    today = today or datetime.now(UTC).date()
    steps: list[Step] = []
    seen: dict[str, Step] = {}
    for raw in yaml.safe_load(path.read_text(encoding="utf-8"))["steps"]:
        if "each" in raw:
            each = raw["each"]
            first, last = _bound(each["from"], today), _bound(each["to"], today)
            by = abs(int(each.get("step", 1)))
            values: Iterable[int] = range(first, last - 1, -by) if first >= last else range(first, last + 1, by)
            commands = tuple(tuple(shlex.split(raw["run"].format(n=n))) for n in values if n not in each.get("except", []))
        else:
            commands = (tuple(shlex.split(raw["run"])),)
        step = Step(
            id=raw["id"], title=raw["title"], group=raw["group"], profile=raw["profile"], commands=commands,
            needs=tuple(raw.get("needs", ())), key=raw.get("key"), faster_with=raw.get("faster_with"),
            gb=float(raw.get("gb", 0)), hours=float(raw.get("hours", 0)), refresh_days=raw.get("refresh_days"),
            refresh_all=bool(raw.get("refresh_all", False)),
            derived=bool(raw.get("derived", False)), gaps=bool(raw.get("gaps", False)),
            dataset=raw.get("dataset"),
        )
        if step.id in seen or step.profile not in PROFILES:
            raise ValueError(f"build step {step.id!r} is repeated or has an unknown profile {step.profile!r}")
        for need in step.needs:
            if need not in seen:
                raise ValueError(f"build step {step.id!r} needs {need!r}, which is not listed before it")
            if PROFILES.index(seen[need].profile) > PROFILES.index(step.profile):
                raise ValueError(f"build step {step.id!r} needs {need!r} from a larger profile")
        seen[step.id] = step
        steps.append(step)
    return steps


def not_included(path: Path = MANIFEST) -> list[str]:
    """Data held by the project that the build does not rebuild yet, in plain words."""
    return list(yaml.safe_load(path.read_text(encoding="utf-8")).get("not_included", ()))


def select(steps: list[Step], profile: str, only: Iterable[str] = ()) -> list[Step]:
    """Steps of a profile (each includes the smaller ones), or named steps/groups plus what they need."""
    wanted = set(only)
    if not wanted:
        return [s for s in steps if PROFILES.index(s.profile) <= PROFILES.index(profile)]
    unknown = wanted - {s.id for s in steps} - {s.group for s in steps}
    if unknown:
        raise ValueError(f"unknown step or group: {', '.join(sorted(unknown))}")
    by_id = {s.id: s for s in steps}
    chosen: set[str] = set()

    def add(step: Step) -> None:
        if step.id not in chosen:
            chosen.add(step.id)
            for need in step.needs:
                add(by_id[need])

    for step in steps:
        if step.id in wanted or step.group in wanted:
            add(step)
    return [s for s in steps if s.id in chosen]


def has_key(name: str) -> bool:
    """Whether an API key setting is filled in; the value is never returned or printed."""
    return bool(getattr(settings, name.lower(), None))


def finished_commands() -> dict[tuple[str, ...], tuple[int, datetime]]:
    """Newest finished run of each exact command that loaded something: ``(exit code, when)``."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT ON (argv) argv, exit_code, finished_at FROM ingest.command_run "
            "WHERE exit_code IN (0, 2) ORDER BY argv, finished_at DESC"
        ).fetchall()
    return {tuple(r["argv"]): (r["exit_code"], r["finished_at"]) for r in rows}


def newest_input(step: Step, by_id: dict[str, Step], finished: dict[tuple[str, ...], tuple[int, datetime]]) -> datetime | None:
    """When anything a derived step is computed from was last loaded."""
    sources = step.needs or [other for other in by_id if other != step.id]  # no needs: computed from everything
    times = [finished[c][1] for need in sources if need in by_id for c in by_id[need].commands if c in finished]
    return max(times, default=None)


def pending(step: Step, finished: dict[tuple[str, ...], tuple[int, datetime]], *, retry_partial: bool = False,
            inputs_at: datetime | None = None) -> list[tuple[str, ...]]:
    """Commands of a step still to run. The newest period is due again after ``refresh_days``, with ``refresh_all`` every period;
    a derived step is due again once its inputs (``inputs_at``) are newer than its last run.
    """
    due = []
    for position, command in enumerate(step.commands):
        run = finished.get(command)
        if run is not None and run[0] == 2 and not step.gaps:
            run = None  # for this command exit code 2 is a usage error, not a load with gaps
        stale = (
            run is not None and (position == 0 or step.refresh_all) and step.refresh_days is not None
            and datetime.now(UTC) - run[1] > timedelta(days=step.refresh_days)
        )
        outdated = run is not None and step.derived and inputs_at is not None and inputs_at > run[1]
        if run is None or stale or outdated or (retry_partial and run[0] == 2):
            due.append(command)
    return due


def run_command(command: tuple[str, ...]) -> int:
    """Run one ``research-db`` command in its own process and return its exit code."""
    code = "from opendiscourse_research.command_tracker import main; main()"
    return subprocess.run([sys.executable, "-c", code, *command], cwd=PROJECT_ROOT, check=False).returncode


def free_gb() -> float:
    """Free space where downloads are kept."""
    root = Path(settings.data_root)
    while not root.exists():
        root = root.parent
    return shutil.disk_usage(root).free / 1e9


def floor_gb() -> float:
    """Free space every large load leaves, in the unit of ``free_gb``."""
    return free_space_floor() / 1e9


def shortage(step: Step) -> str | None:
    """Why the next command of a step does not fit above the free-space floor. Steps under 1 GB, such as daily refreshes, are left to the loaders."""
    size = step.gb / len(step.commands)
    if step.gb < 1 or free_gb() - size >= floor_gb():
        return None
    return f"needs about {size:.0f} GB and {floor_gb():.0f} GB must stay free, but {free_gb():.0f} GB is free: make room, then run this again"


def wait_for_calm(report: Report) -> None:
    """Let a backup end, however long it takes, and an overloaded moment pass; after two hours of overload go on, or a busy machine is never built."""
    if not calm.wait(lambda text: report(f"    {text}"), overload_limit_seconds=OVERLOAD_LIMIT_SECONDS):
        report("    still overloaded after two hours, going on")


def build(
    steps: list[Step],
    *,
    report: Report,
    wait: Callable[[Report], None] = wait_for_calm,
    runner: Callable[[tuple[str, ...]], int] = run_command,
    retry_partial: bool = False,
) -> Outcome:
    """Run every step that is not finished yet, in order, and say what happened to each."""
    outcome = Outcome()
    finished = finished_commands()
    by_id = {s.id: s for s in steps}
    for number, step in enumerate(steps, start=1):
        label = f"[{number}/{len(steps)}] {step.title}"
        if step.key and not has_key(step.key):
            outcome.skipped[step.id] = f"needs {step.key} in .env (free)"
            report(f"{label}: skipped, {outcome.skipped[step.id]}")
            continue
        blocked = [n for n in step.needs if n in outcome.failed or n in outcome.skipped]
        if blocked:
            outcome.skipped[step.id] = f"waits for {', '.join(blocked)}"
            report(f"{label}: skipped, {outcome.skipped[step.id]}")
            continue
        if step.derived:
            finished = finished_commands()  # earlier steps of this build may have loaded new inputs
        todo = pending(step, finished, retry_partial=retry_partial, inputs_at=newest_input(step, by_id, finished))
        if not todo:
            outcome.done.append(step.id)
            report(f"{label}: already loaded")
            continue
        for index, command in enumerate(todo, start=1):
            wait(report)
            if short := shortage(step):
                outcome.skipped[step.id] = short
                report(f"{label}: stopped, {short}")
                break
            report(f"{label} ({index}/{len(todo)}): research-db {shlex.join(command)}")
            started = time.monotonic()
            code = runner(command)
            if code == 2 and step.gaps:
                outcome.partial.setdefault(step.id, []).append(shlex.join(command))
            elif code != 0:
                outcome.failed.setdefault(step.id, []).append(shlex.join(command))
            word = "done" if code == 0 else "loaded, with gaps listed above" if code == 2 and step.gaps else f"FAILED (exit {code})"
            report(f"    {word} in {(time.monotonic() - started) / 60:.1f} min")
        if step.id not in outcome.failed and step.id not in outcome.skipped:
            outcome.done.append(step.id)
    return outcome


def overview(steps: list[Step]) -> list[dict[str, Any]]:
    """Per step: what is left, its size and time when loaded from nothing, and any key it lacks."""
    try:
        finished = finished_commands()
    except psycopg.errors.UndefinedTable:  # a new database: nothing is loaded yet
        finished = {}
    by_id = {s.id: s for s in steps}
    rows = []
    for step in steps:
        left = len(pending(step, finished, inputs_at=newest_input(step, by_id, finished)))
        rows.append({
            "id": step.id, "group": step.group, "profile": step.profile, "title": step.title,
            "left": left, "total": len(step.commands), "gb": step.gb * left / len(step.commands),
            "hours": step.hours * left / len(step.commands),
            "missing_key": step.key if step.key and not has_key(step.key) else None,
            "faster_with": step.faster_with if step.faster_with and not has_key(step.faster_with) else None,
        })
    return rows
