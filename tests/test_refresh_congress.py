"""Unit tests for the portable federal Congress refresh orchestrator (R6)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import pytest

from opendiscourse_research.config import settings
from opendiscourse_research.ingestion.refresh_congress import (
    NEEDS_KEY,
    STEP_ORDER,
    build_refresh_plan,
    run_refresh_congress,
)


@pytest.fixture(autouse=True)
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "congress_api_key", "set")


def test_without_a_key_only_the_steps_that_need_one_are_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "congress_api_key", None)
    assert [step.name for step in build_refresh_plan([119])] == [name for name in STEP_ORDER if name not in NEEDS_KEY]


def test_build_refresh_plan_orders_dependencies_and_validates_inputs() -> None:
    plan = build_refresh_plan([119], python_executable="/usr/bin/python3")
    assert [step.name for step in plan] == list(STEP_ORDER)
    assert plan[0].argv == ("/usr/bin/python3", "-m", "opendiscourse_research.cli", "load-legislators")
    assert "--congress" in plan[2].argv and "119" in plan[2].argv
    assert [step.name for step in plan if not step.network] == ["link_bills", "classify_votes", "amendment_words"]
    assert plan[-5].argv[3:] == ("sync-executive-business", "treaty", "--congress", "119")
    assert plan[-4].argv[3:] == ("sync-executive-business", "amendment", "--congress", "119")
    assert plan[-3].argv[3:] == ("sync-executive-business", "amendment-text", "--congress", "119")
    assert plan[-2].argv[3:] == ("load-amendment-words", "--congress", "119")
    assert plan[-1].argv[3:] == ("sync-laws", "--congress", "119")

    with pytest.raises(ValueError, match="unknown refresh step"):
        build_refresh_plan([119], skip=["not_a_step"])
    with pytest.raises(ValueError, match="at least one Congress"):
        build_refresh_plan([])
    with pytest.raises(ValueError, match="outside the GovInfo"):
        build_refresh_plan([107])


def test_new_laws_are_asked_for_only_where_they_are_published_one_by_one() -> None:
    assert [s.congress for s in build_refresh_plan([112, 119]) if s.name == "laws"] == [119]
    assert build_refresh_plan([112, 119])[-1].argv[3:] == ("sync-laws", "--congress", "119")
    assert "laws" not in [step.name for step in build_refresh_plan([112])]  # without a Congress the command would load every volume since 1789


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

    failed = run_refresh_congress([119, 120], runner=failing_runner)
    assert failed["status"] == "failed"
    assert calls == ["load-legislators", "sync-committee-membership"]
    assert failed["steps"][-1]["error_tail"] == "network timeout"

    def partial_runner(argv: Sequence[str]) -> tuple[int, str, str]:
        return (2, "partial warning", "") if argv[3] == "load-legislators" else (0, "ok", "")

    partial = run_refresh_congress([119], runner=partial_runner)
    assert partial["status"] == "partial"
    assert len(partial["steps"]) == len(STEP_ORDER)


def test_a_failing_congress_stops_only_itself_and_an_empty_one_is_named() -> None:
    def runner(argv: Sequence[str]) -> tuple[int, str, str]:
        if argv[3] == "sync-billstatus" and argv[-1] == "119":
            return 1, "", "GovInfo is down"
        return 0, '{"not_published_yet": [120]}' if argv[3] == "sync-laws" else "{}", ""

    report = run_refresh_congress([120, 119], runner=runner)
    assert report["status"] == "failed"
    assert [s["name"] for s in report["steps"] if s["congress"] == 119] == ["billstatus"]
    assert [s["name"] for s in report["steps"] if s["congress"] == 120] == list(STEP_ORDER[2:])
    assert report["steps"][-1]["not_published_yet"] == [120]


def test_without_a_number_the_date_chooses_the_congresses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("opendiscourse_research.congress_calendar.today", lambda: date(2027, 1, 4))
    plan = build_refresh_plan()
    assert list(dict.fromkeys(s.congress for s in plan)) == [None, 119, 120]
    assert all(str(s.congress) == s.argv[-1] for s in plan if s.congress and s.name != "classify_votes")
