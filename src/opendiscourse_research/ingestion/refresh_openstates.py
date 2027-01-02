"""Ordered, resumable monthly OpenStates refresh orchestrator (Phase 6B).

Ties together the decoupled, portable OpenStates pipeline steps in strict order:

1. ``download_dump`` — download the monthly public PostgreSQL snapshot into ``DATA_ROOT``
2. ``restore_copy`` — restore it into a database of its own and compare it with the active copy (``openstates_restore``)
3. ``activate_copy`` — rename it to ``openstates``; the previous copy is kept under another name
4. ``drift_check`` — run the fail-closed 133-column FDW drift gate (``openstates_audit``)
5. ``promote_states`` — idempotently promote all 56 U.S. states/territories into ``core``/``fact``
6. ``people_records`` — add offices, names, pages and contact offices of people from the kept files (``openstates_records``)
7. ``vote_records`` — add every vote as published from the same files, also those without a known person (``openstates_kept``)
8. ``bill_details`` — add abstracts, titles, sources, versions and related bills from the same files
9. ``bill_texts`` — add the wording of bills from the same files
10. ``events`` — add hearings with their agendas, participants and papers from the same files
11. ``rebuild_marts`` — rebuild and test state & Governor dbt marts

Designed to run identically on any citizen's checkout (using ``sys.executable``
and zero machine-specific paths). Supports ``--dry-run`` to preview the exact
command plan without downloading or mutating a single byte, and ``--skip`` to
resume or run only some of them.
"""

from __future__ import annotations

import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

OPENSTATES_STEP_ORDER: tuple[str, ...] = (
    "download_dump",
    "restore_copy",
    "activate_copy",
    "drift_check",
    "corrections",
    "promote_states",
    "people_records",
    "vote_records",
    "register",
    "bill_records",
    "bill_details",
    "bill_texts",
    "events",
    "rebuild_marts",
)


@dataclass(frozen=True)
class OpenStatesRefreshStep:
    """One ordered OpenStates refresh step and the exact argv that executes it."""

    name: str
    argv: tuple[str, ...]
    network: bool


def build_openstates_refresh_plan(
    *,
    snapshot_key: str | None = None,
    month: str | None = None,
    limit: int | None = None,
    skip: Sequence[str] = (),
    python_executable: str | None = None,
) -> list[OpenStatesRefreshStep]:
    """Build the ordered OpenStates monthly refresh plan."""
    unknown = sorted(set(skip) - set(OPENSTATES_STEP_ORDER))
    if unknown:
        raise ValueError(f"unknown OpenStates refresh step(s): {', '.join(unknown)}")
    if limit is not None and limit < 1:
        raise ValueError(f"limit must be >= 1, got {limit}")

    py = python_executable or sys.executable
    cli = (py, "-m", "opendiscourse_research.cli")

    year_and_month = month.split("-") if month else []
    if month and not (len(year_and_month) == 2 and all(part.isdigit() for part in year_and_month)):
        raise ValueError(f"month must be YYYY-MM, got {month!r}")
    download_argv: tuple[str, ...] = (*cli, "bootstrap", "openstates-dump", "--data")
    restore_argv: tuple[str, ...] = (*cli, "restore-openstates")
    if month:
        download_argv += ("--year", year_and_month[0], "--month", str(int(year_and_month[1])))
        restore_argv += ("--month", month)
    drift_argv: tuple[str, ...] = (
        py,
        "-c",
        (
            "import json, sys; "
            "from opendiscourse_research.db import connect; "
            "from opendiscourse_research.ingestion.openstates_audit import check_openstates_fdw_drift; "
            "conn = connect(); res = check_openstates_fdw_drift(conn); conn.close(); "
            "print(json.dumps(res, indent=2, sort_keys=True)); "
            "sys.exit(0 if res['passed'] else 1)"
        ),
    )
    promote_args: list[str] = [
        *cli,
        "promote-openstates",
        "--all-states",
    ]
    if snapshot_key:
        promote_args.extend(["--snapshot-key", snapshot_key])
    if limit is not None:
        promote_args.extend(["--limit", str(limit)])

    dbt_argv: tuple[str, ...] = (
        "dbt",
        "build",
        "--project-dir",
        "dbt",
        "--profiles-dir",
        "dbt",
        "--select",
        "mart_state_member_voting_profile",
        "mart_governor_bill_actions",
    )

    all_steps = [
        OpenStatesRefreshStep("download_dump", download_argv, network=True),
        OpenStatesRefreshStep("restore_copy", restore_argv, network=False),
        OpenStatesRefreshStep("activate_copy", (*cli, "activate-openstates"), network=False),
        OpenStatesRefreshStep("drift_check", drift_argv, network=False),
        # Before the promotion: it skips the votes of a person whose two numbers still belong to two records.
        # The promotion reads the same list, so it makes no new doubles.
        OpenStatesRefreshStep("corrections", (*cli, "apply-corrections"), network=False),
        OpenStatesRefreshStep("promote_states", tuple(promote_args), network=False),
        OpenStatesRefreshStep("people_records", (*cli, "load-openstates-people-records"), network=False),
        OpenStatesRefreshStep("vote_records", (*cli, "load-openstates-vote-records"), network=False),
        OpenStatesRefreshStep("register", (*cli, "load-openstates-register"), network=False),
        OpenStatesRefreshStep("bill_records", (*cli, "load-openstates-bill-records"), network=False),
        OpenStatesRefreshStep("bill_details", (*cli, "load-openstates-bill-details"), network=False),
        OpenStatesRefreshStep("bill_texts", (*cli, "load-openstates-bill-texts"), network=False),
        OpenStatesRefreshStep("events", (*cli, "load-openstates-events"), network=False),
        OpenStatesRefreshStep("rebuild_marts", dbt_argv, network=False),
    ]
    skip_set = set(skip)
    return [step for step in all_steps if step.name not in skip_set]


def _default_runner(argv: Sequence[str]) -> tuple[int, str, str]:
    completed = subprocess.run(
        list(argv),
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode, completed.stdout, completed.stderr


def run_refresh_openstates(
    *,
    snapshot_key: str | None = None,
    month: str | None = None,
    limit: int | None = None,
    skip: Sequence[str] = (),
    dry_run: bool = False,
    stop_on_error: bool = True,
    runner: Callable[[Sequence[str]], tuple[int, str, str]] = _default_runner,
) -> dict[str, Any]:
    """Execute (or preview) the ordered monthly OpenStates refresh pipeline."""
    plan = build_openstates_refresh_plan(
        snapshot_key=snapshot_key,
        month=month,
        limit=limit,
        skip=skip,
    )
    if dry_run:
        return {
            "dry_run": True,
            "snapshot_key": snapshot_key,
            "month": month,
            "status": "planned",
            "steps": [
                {
                    "name": step.name,
                    "argv": list(step.argv),
                    "network": step.network,
                    "status": "planned",
                }
                for step in plan
            ],
        }

    results: list[dict[str, Any]] = []
    overall = "succeeded"
    for step in plan:
        t0 = time.monotonic()
        rc, stdout, stderr = runner(step.argv)
        elapsed = round(time.monotonic() - t0, 2)
        if rc == 0:
            step_status = "succeeded"
        elif rc == 2:
            step_status = "partial"
            if overall == "succeeded":
                overall = "partial"
        else:
            step_status = "failed"
            overall = "failed"
        entry: dict[str, Any] = {
            "name": step.name,
            "network": step.network,
            "exit_code": rc,
            "status": step_status,
            "elapsed_seconds": elapsed,
        }
        if rc != 0:
            tail = (stderr or stdout).strip().splitlines()[-5:]
            entry["error_tail"] = "\n".join(tail)
        results.append(entry)
        if rc not in (0, 2) and stop_on_error:
            break

    return {
        "dry_run": False,
        "snapshot_key": snapshot_key,
        "month": month,
        "status": overall,
        "steps": results,
    }
