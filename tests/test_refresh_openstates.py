"""Unit tests for the portable monthly OpenStates refresh orchestrator (Phase 6B)."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from opendiscourse_research.ingestion.refresh_openstates import (
    OPENSTATES_STEP_ORDER,
    build_openstates_refresh_plan,
    run_refresh_openstates,
)


def test_build_openstates_refresh_plan_order_and_flags() -> None:
    plan = build_openstates_refresh_plan(
        snapshot_key="data-2026-08",
        month="2026-08",
        limit=5,
        python_executable="/usr/bin/python3",
    )
    assert tuple(s.name for s in plan) == OPENSTATES_STEP_ORDER
    assert plan[0].argv[-7:] == ("bootstrap", "openstates-dump", "--data", "--year", "2026", "--month", "8")
    assert plan[1].argv[-3:] == ("restore-openstates", "--month", "2026-08")
    assert plan[2].argv[-1] == "activate-openstates"
    promote = next(s for s in plan if s.name == "promote_states").argv
    assert "--limit" in promote and "5" in promote
    assert "--snapshot-key" in promote and "data-2026-08" in promote
    assert plan[0].network is True
    assert all(not s.network for s in plan[1:])


def test_build_openstates_refresh_plan_rejects_unknown_step() -> None:
    with pytest.raises(ValueError, match="unknown OpenStates refresh step"):
        build_openstates_refresh_plan(skip=("bogus",))


def test_run_refresh_openstates_dry_run_never_invokes_runner() -> None:
    called = False

    def _boom(argv: Sequence[str]) -> tuple[int, str, str]:
        nonlocal called
        called = True
        return 0, "", ""

    report = run_refresh_openstates(dry_run=True, runner=_boom)
    assert not called
    assert report["dry_run"] is True
    assert report["status"] == "planned"
    assert [s["name"] for s in report["steps"]] == list(OPENSTATES_STEP_ORDER)


def test_run_refresh_openstates_handles_partial_and_stops_on_failure() -> None:
    seen: list[tuple[str, ...]] = []

    def _partial_then_fail(argv: Sequence[str]) -> tuple[int, str, str]:
        seen.append(tuple(argv))
        if len(seen) == 1:
            return 2, "partial warning", ""
        if len(seen) == 2:
            return 1, "", "drift gate failed"
        return 0, "", ""

    report = run_refresh_openstates(
        skip=("download_dump",),
        runner=_partial_then_fail,
    )
    assert report["status"] == "failed"
    assert len(report["steps"]) == 2
    assert report["steps"][0]["status"] == "partial"
    assert report["steps"][1]["status"] == "failed"
    assert "drift gate failed" in report["steps"][1]["error_tail"]


def test_every_step_calls_a_command_that_exists() -> None:
    """The download step named a command that was never written, so the monthly job could not fetch anything."""
    from typer.main import get_command

    from opendiscourse_research.cli import app

    known = get_command(app)
    for step in build_openstates_refresh_plan(month="2026-08"):
        if "opendiscourse_research.cli" not in step.argv:
            continue
        words = list(step.argv[step.argv.index("opendiscourse_research.cli") + 1 :])
        command = known.commands[words.pop(0)]  # type: ignore[attr-defined]
        if hasattr(command, "commands"):
            command = command.commands[words.pop(0)]
        options = {name for parameter in command.params for name in (*parameter.opts, *parameter.secondary_opts)}
        assert {word for word in words if word.startswith("--")} <= options, step.name


def test_a_month_must_look_like_one() -> None:
    with pytest.raises(ValueError, match="YYYY-MM"):
        build_openstates_refresh_plan(month="August")
