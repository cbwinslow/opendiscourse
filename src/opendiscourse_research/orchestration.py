"""Dagster view of ``inventory/build.yaml``: every load, what it needs, and when it last ran.

Stage 1 of ADR 0013 only watches. The loads are external assets, which Dagster can show but not start,
and one sensor copies finished commands from ``ingest.command_run`` (read-only) into Dagster's history.
``build.yaml`` stays the only list of loads and ``research-db`` stays the only thing that runs them.

Needs the ``orchestration`` extra; nothing else in the package imports this module.
"""

from __future__ import annotations

import json
import shlex
from collections.abc import Iterable
from datetime import UTC
from typing import Any

import dagster as dg

from .build import Step, load_manifest
from .db import connect

BATCH = 200
CHECK = "last_run"
FIRST = ("1970-01-01T00:00:00+00:00", "")
# A command's row is written just after its finish time, so very recent rows are left for the next look:
# otherwise a slower, slightly earlier one could be passed over for good.
FINISHED = """
    SELECT command_id, argv, started_at, finished_at, seconds, exit_code, error, code_version
    FROM ingest.command_run
    WHERE (finished_at, command_id) > (%(at)s::timestamptz, %(id)s)
      AND finished_at < now() - interval '2 minutes'
    ORDER BY finished_at, command_id
    LIMIT %(limit)s
"""


def outcome(step: Step, exit_code: int) -> str:
    """``loaded``, ``loaded with gaps`` or ``failed``; gaps are never reported as complete."""
    if exit_code == 0:
        return "loaded"
    return "loaded with gaps" if exit_code == 2 and step.gaps else "failed"


def spec(step: Step) -> dg.AssetSpec:
    """One load as an asset Dagster displays but cannot start."""
    first = f"research-db {shlex.join(step.commands[0])}"
    more = f" (newest of {len(step.commands)} periods)" if len(step.commands) > 1 else ""
    metadata: dict[str, Any] = {"command": first, "periods": len(step.commands), "size_gb": step.gb}
    if step.hours:
        metadata["hours_from_nothing"] = step.hours
    if step.refresh_days:
        metadata["refresh_days"] = step.refresh_days
    if step.key:
        metadata["needs_key"] = step.key
    return dg.AssetSpec(
        step.id, deps=list(step.needs), group_name=step.group.replace("-", "_"),
        description=f"{step.title}.\n\nRun by hand: `{first}`{more}", metadata=metadata, tags={"profile": step.profile},
    )


def events(step: Step, row: dict[str, Any]) -> list[dg.AssetMaterialization | dg.AssetCheckEvaluation]:
    """What one finished command says about its load: a check result and, if it loaded, a new version."""
    result = outcome(step, row["exit_code"])
    metadata: dict[str, Any] = {
        "result": result,
        "command": f"research-db {shlex.join(row['argv'])}",
        "finished": dg.MetadataValue.timestamp(row["finished_at"].timestamp()),
        "minutes": round(float(row["seconds"]) / 60, 1),
        "command_id": row["command_id"],
        "code_version": row["code_version"] or "not recorded",
    }
    if result != "loaded":
        metadata["reason"] = row["error"] or f"none recorded; see: research-db runs show {row['command_id']}"
    key = dg.AssetKey(step.id)  # given as text, a materialization would split "survey-tables" into two parts
    found: list[dg.AssetMaterialization | dg.AssetCheckEvaluation] = []
    if result != "failed":
        found.append(dg.AssetMaterialization(asset_key=key, metadata=metadata))
    severity = dg.AssetCheckSeverity.ERROR if result == "failed" else dg.AssetCheckSeverity.WARN
    found.append(dg.AssetCheckEvaluation(
        asset_key=key, check_name=CHECK, passed=result == "loaded", severity=severity, metadata=metadata,
    ))
    return found


def read_cursor(cursor: str | None) -> tuple[str, str]:
    """Finish time and id of the last command already copied."""
    if not cursor:
        return FIRST
    at, command_id = json.loads(cursor)
    return at, command_id


def finished_since(cursor: str | None, limit: int = BATCH) -> list[dict[str, Any]]:
    """The next finished commands after ``cursor``, oldest first; the connection cannot write."""
    at, command_id = read_cursor(cursor)
    with connect() as conn:
        conn.read_only = True
        return conn.execute(FINISHED, {"at": at, "id": command_id, "limit": limit}).fetchall()


def collect(steps: Iterable[Step], rows: list[dict[str, Any]]) -> tuple[list[Any], int]:
    """Events for the commands that belong to a listed load, and how many belong to none."""
    owner = {command: step for step in steps for command in step.commands}
    found: list[Any] = []
    other = 0
    for row in rows:
        step = owner.get(tuple(row["argv"]))
        if step is None:
            other += 1
        else:
            found.extend(events(step, row))
    return found, other


@dg.sensor(name="command_history", minimum_interval_seconds=60, default_status=dg.DefaultSensorStatus.RUNNING,
           description="Copies finished research-db commands into this history. Starts nothing.")
def command_history(context: dg.SensorEvaluationContext) -> dg.SensorResult:
    """Copy the next finished commands; a database error fails this look and the next one repeats it."""
    rows = finished_since(context.cursor)
    if not rows:
        return dg.SensorResult(skip_reason="No command finished since the last look.")
    found, other = collect(load_manifest(), rows)
    context.log.info(f"{len(rows)} finished commands read; {other} are not a load listed in inventory/build.yaml")
    last = rows[-1]
    cursor = json.dumps([last["finished_at"].astimezone(UTC).isoformat(), last["command_id"]])
    return dg.SensorResult(asset_events=found, cursor=cursor)


def last_run_checks(steps: list[Step]) -> dg.AssetChecksDefinition:
    """Declare the check the sensor reports on, so a failed or partial load shows on its asset.

    Dagster has no check it cannot start, so this one refuses; it never touches a load.
    """
    specs = [dg.AssetCheckSpec(CHECK, asset=step.id, description="Whether the newest finished run loaded everything.") for step in steps]

    @dg.multi_asset_check(name="last_run_checks", specs=specs)
    def reported():
        raise dg.Failure("This result comes from research-db's own history; it cannot be started here.", allow_retries=False)

    return reported


def definitions() -> dg.Definitions:
    """Every load in the build list, the check on its newest run, and the sensor."""
    steps = load_manifest()
    return dg.Definitions(assets=[spec(step) for step in steps], asset_checks=[last_run_checks(steps)], sensors=[command_history])


defs = definitions()
