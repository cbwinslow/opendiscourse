"""Unit tests for the portable federal Congress refresh orchestrator (R6)."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from opendiscourse_research.ingestion.refresh_congress import (
    STEP_ORDER,
    build_refresh_plan,
    run_refresh_congress,
)


def test_build_refresh_plan_orders_dependencies_and_validates_inputs() -> None:
    plan = build_refresh_plan([119], python_executable="/usr/bin/python3")
    assert [step.name for step in plan] == list(STEP_ORDER)
    assert plan[0].argv == ("/usr/bin/python3", "-m", "opendiscourse_research.cli", "load-legislators")
    assert "--congress" in plan[2].argv and "119" in plan[2].argv
    assert plan[-2].network is False and plan[-1].network is False

    with pytest.raises(ValueError, match="unknown refresh step"):
        build_refresh_plan([119], skip=["not_a_step"])
    with pytest.raises(ValueError, match="at least one Congress"):
        build_refresh_plan([])
    with pytest.raises(ValueError, match="outside the GovInfo"):
        build_refresh_plan([107])


def test_dry_run_executes_nothing_and_returns_exact_plan() -> None:
    called: list[Sequence[str]] = []

    def fake_runner(argv: Sequence[str]) -> tuple[int, str, str]:
        called.append(argv)
        return 0, "", ""

    report = run_refresh_congress([119], skip=["bill_text"], dry_run=True, runner=fake_runner)
    assert called == []
    assert report["dry_run"] is True
    assert report["status"] == "planned"
    assert "bill_text" not in [s["name"] for s in report["steps"]]


def test_runner_stops_on_failure_and_preserves_partial_status() -> None:
    calls: list[str] = []

    def failing_runner(argv: Sequence[str]) -> tuple[int, str, str]:
        calls.append(argv[3])
        if argv[3] == "sync-committee-membership":
            return 1, "", "network timeout"
        return 0, "ok", ""

    failed = run_refresh_congress([119], runner=failing_runner)
    assert failed["status"] == "failed"
    assert calls == ["load-legislators", "sync-committee-membership"]
    assert failed["steps"][-1]["error_tail"] == "network timeout"

    def partial_runner(argv: Sequence[str]) -> tuple[int, str, str]:
        return (2, "partial warning", "") if argv[3] == "load-legislators" else (0, "ok", "")

    partial = run_refresh_congress([119], runner=partial_runner)
    assert partial["status"] == "partial"
    assert len(partial["steps"]) == len(STEP_ORDER)
