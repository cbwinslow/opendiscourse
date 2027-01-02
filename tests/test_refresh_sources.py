"""Which sources are due again, and what one scheduled run does with them."""

from __future__ import annotations

import inspect
from datetime import UTC, date, datetime, timedelta

from opendiscourse_research import build, cli
from opendiscourse_research import refresh_sources as rs
from opendiscourse_research.ingestion.fbi_crime import last_finished_month

NOW = datetime(2027, 1, 10, 12, tzinfo=UTC)


def _step(step_id="s", *commands, days=7, **kwargs):
    defaults = {
        "title": step_id, "group": "g", "profile": "standard", "needs": (), "key": None, "faster_with": None, "gb": 1.0, "hours": None,
        "refresh_days": days, "refresh_all": False, "derived": False, "gaps": False, "dataset": None,
    }
    return build.Step(id=step_id, commands=tuple(tuple(c.split()) for c in commands), **{**defaults, **kwargs})


def _run(command, days_ago, code=0):
    at = NOW - timedelta(days=days_ago)
    return rs.Run(tuple(command.split()), at, at if code in (0, 2) else None, code if code in (0, 2) else None)


def _due(steps, history, datasets=None):
    return [" ".join(d.command) for d in rs.make_plan(steps, history, datasets or {}, now=NOW).due]


def test_due_follows_the_interval_and_ignores_refresh_and_pace_options():
    step = _step("s", "load-x --refresh")
    assert _due([step], [_run("load-x --rate-limit 1.0", 8)]) == ["load-x --refresh"]
    assert _due([step], [_run("load-x", 3)]) == []
    assert _due([step], [_run("load-x", 30), _run("load-x --help", 0), _run("load-x --limit 5", 0)]) == ["load-x --refresh"]


def test_a_run_with_gaps_counts_only_where_gaps_are_expected():
    history = [_run("load-x", 30), _run("load-x --refresh", 1, code=2)]
    assert _due([_step("s", "load-x")], history) == ["load-x"]
    assert _due([_step("s", "load-x", gaps=True)], history) == []


def test_a_source_never_loaded_is_named_and_not_started():
    plan = rs.make_plan([_step("s", "load-x")], [_run("load-x", 1, code=1)], {}, now=NOW)
    assert (plan.due, plan.not_loaded) == ([], ["s"])


def test_the_run_ledger_answers_when_the_command_ledger_cannot():
    step = _step("s", "load-x", dataset="a.b")
    assert _due([step], [], {"a.b": NOW - timedelta(days=2)}) == []
    assert _due([step], [], {"a.b": NOW - timedelta(days=9)}) == ["load-x"]


def test_only_the_newest_two_periods_and_a_new_year_may_be_empty():
    step = _step("s", *(f"load-x --year {y}" for y in (2027, 2026, 2025, 2024)))
    plan = rs.make_plan([step], [_run("load-x --year 2026", 9), _run("load-x --year 2025", 99)], {}, now=NOW)
    assert [(" ".join(d.command), d.waiting) for d in plan.due] == [("load-x --year 2026", False), ("load-x --year 2027", True)]
    asked = [_run("load-x --year 2026", 1), _run("load-x --year 2027", 1, code=1)]
    assert _due([step], asked) == []


def test_every_held_year_is_asked_in_one_command_and_a_range_covers_its_years():
    step = _step("s", *(f"load-x --from-year {y} --to-year {y}" for y in range(2027, 2019, -1)), refresh_all=True)
    history = [_run("load-x --from-year 2020 --to-year 2026 --batch 3", 9)]
    assert _due([step], history) == [
        "load-x --from-year 2026 --to-year 2026", "load-x --from-year 2027 --to-year 2027", "load-x --from-year 2020 --to-year 2025",
    ]
    assert len(_due([step], [_run("load-x --from-year 2020 --to-year 2027", 1)])) == 0


def test_a_missing_key_is_named(monkeypatch):
    monkeypatch.setattr(build, "has_key", lambda name: False)
    plan = rs.make_plan([_step("s", "load-x", key="SOME_KEY")], [_run("load-x", 99)], {}, now=NOW)
    assert (plan.due, plan.missing_key) == ([], {"s": "SOME_KEY"})


def _plan(*items):
    return rs.Plan(due=[rs.Due(s, s.commands[0], 0, None, 1.0, waiting) for s, waiting in items])


def test_run_sorts_outcomes_and_goes_on_after_a_failure(monkeypatch):
    monkeypatch.setattr(build, "shortage", lambda step: "full disk" if step.id == "big" else None)
    codes = {"ok": 0, "bad": 1, "gap": 2, "odd": 2, "new": 1}
    steps = [(_step(n, n, gaps=n == "gap"), n == "new") for n in ("bad", "big", "gap", "odd", "new", "ok")]
    result = rs.run(_plan(*steps), hours=1, report=lambda t: None, wait=lambda r: None, runner=lambda c: codes[c[0]], explain=lambda c: "why", clock=lambda: 0)
    assert result == {"loaded": ["ok"], "gaps": ["gap"], "waiting": ["new: why"], "failed": ["bad: why", "odd: why"], "no_room": ["big: full disk"], "not_reached": []}


def test_run_starts_nothing_after_its_time(monkeypatch):
    monkeypatch.setattr(build, "shortage", lambda step: None)
    now = [0.0]

    def slow(command):
        now[0] += 7200
        return 0

    result = rs.run(_plan((_step("a", "a"), False), (_step("b", "b"), False)), hours=1, report=lambda t: None, wait=lambda r: None, runner=slow, clock=lambda: now[0])
    assert (result["loaded"], result["not_reached"]) == (["a"], ["b"])


def test_overdue_names_the_step_only_past_twice_its_interval():
    step = _step("s", "load-x")
    assert rs.overdue_steps([step], [_run("load-x", 15)], {}, now=NOW) == []
    assert rs.overdue_steps([step], [_run("load-x", 17)], {}, now=NOW)[0]["name"] == "step s"
    trial = _step("s", "load-x", dataset="a.b")
    assert rs.overdue_steps([trial], [_run("load-x", 17)], {"a.b": NOW}, now=NOW)


#: A year that names a publisher's edition or newest release, not the calendar year. Checked 2027-01-02.
EDITIONS = {"medicaid-new-adults", "economic-indicators", "federal-reserve", "cdc-places"}


def test_the_build_list_can_be_refreshed_as_written():
    """A scheduled load must fetch again, follow the calendar, and be readable by the planner."""
    options = {c.name: inspect.signature(c.callback).parameters for c in cli.app.registered_commands if c.name}
    for step in rs.refreshable(build.load_manifest(today=date(2027, 3, 1))):
        for command in step.commands:
            assert rs.describe(command), f"{step.id}: {command}"
            if "refresh" in options.get(command[0], {}):
                assert "--refresh" in command, f"{step.id} would read its kept file again and never see an update"
        words = step.commands[0]
        years = [int(w) for w in words if w.isdigit() and len(w) == 4]
        if step.id not in EDITIONS:
            assert all(y >= 2027 for y in years), f"{step.id} has a fixed year"


def test_last_finished_month():
    assert last_finished_month(date(2027, 1, 2)) == "12-2026"
    assert last_finished_month(date(2027, 3, 31)) == "02-2027"


def test_error_line_finds_the_error_in_a_cut_traceback():
    assert rs.error_line('/core.py", line 740, in invoke\n    return ctx\nhttpx.ReadTimeout: too slow\n') == "httpx.ReadTimeout: too slow"
    assert rs.error_line("HTTPStatusError: 404 for url\nFor more information check: x") == "HTTPStatusError: 404 for url"
    assert rs.error_line(" ") is None
