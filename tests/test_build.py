"""The one-command build: the manifest stays runnable, resumes, and isolates failures."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from typer.main import get_command
from typer.testing import CliRunner

from opendiscourse_research import build
from opendiscourse_research.cli import app
from opendiscourse_research.config import Settings

NOW = datetime.now(UTC)


def _step(step_id: str, *commands: str, **kwargs) -> build.Step:
    return build.Step(id=step_id, title=step_id, group="g", profile="core", commands=tuple((c,) for c in commands), **kwargs)


def _parse(argv: tuple[str, ...]) -> None:
    """Parse a command line against the real CLI, without running it."""
    command, args = get_command(app), list(argv)
    context = command.make_context("research-db", [], resilient_parsing=True)
    while hasattr(command, "commands"):
        name = args.pop(0)
        assert name in command.commands, f"no such command: {name}"
        command = command.commands[name]
        context = command.make_context(name, args, parent=context, resilient_parsing=hasattr(command, "commands"))
        args = args if hasattr(command, "commands") else []


@pytest.mark.parametrize("today", [date(2026, 12, 22), date(2027, 1, 4)])
def test_every_manifest_command_is_accepted_by_the_cli(today: date) -> None:
    steps = build.load_manifest(today=today)
    for step in steps:
        # Options accept a continuous range, so the first and last value cover the ones between.
        for command in {step.commands[0], step.commands[-1]}:
            _parse(command)
        assert step.key is None or step.key.lower() in Settings.model_fields
        assert step.faster_with is None or step.faster_with.lower() in Settings.model_fields


def test_ranges_follow_the_calendar_newest_first() -> None:
    steps = {s.id: s for s in build.load_manifest(today=date(2027, 1, 4))}
    assert steps["bills"].commands[0] == ("sync-billstatus", "--congress", "120")
    assert steps["pac-money"].commands[0][-1] == "2028"
    assert steps["pac-money"].commands[-1][-1] == "1980"


def test_select_adds_what_a_step_needs() -> None:
    steps = build.load_manifest()
    assert [s.id for s in build.select(steps, "core", ["committees"])] == ["members", "committees"]
    assert {s.profile for s in build.select(steps, "core")} == {"core"}
    with pytest.raises(ValueError, match="unknown step"):
        build.select(steps, "core", ["nope"])


def test_manifest_rejects_a_step_listed_before_its_need(tmp_path: Path) -> None:
    path = tmp_path / "build.yaml"
    path.write_text("steps:\n  - {id: a, title: a, group: g, profile: core, run: x, needs: [b]}\n")
    with pytest.raises(ValueError, match="not listed before it"):
        build.load_manifest(path)


def test_pending_resumes_refreshes_the_newest_and_recomputes_derived() -> None:
    step = _step("a", "new", "old", refresh_days=7, gaps=True)
    long_ago = NOW - timedelta(days=30)
    assert build.pending(step, {("old",): (0, long_ago)}) == [("new",)]
    assert build.pending(step, {("new",): (0, long_ago), ("old",): (0, long_ago)}) == [("new",)]
    late = _step("a", "new", "old", refresh_days=7, refresh_all=True)
    assert build.pending(late, {("new",): (0, NOW), ("old",): (0, long_ago)}) == [("old",)], "packages are added to old years too"
    partial = {("new",): (0, NOW), ("old",): (2, NOW)}
    assert build.pending(step, partial) == []
    assert build.pending(step, partial, retry_partial=True) == [("old",)]
    assert build.pending(_step("u", "old"), {("old",): (2, NOW)}) == [("old",)]
    derived = _step("d", "link", derived=True, needs=("a",))
    finished = {("link",): (0, long_ago), ("new",): (0, NOW)}
    assert build.pending(derived, finished, inputs_at=build.newest_input(derived, {"a": step}, finished)) == [("link",)]


def test_a_failure_only_stops_what_depends_on_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(build, "finished_commands", lambda: {("held",): (0, NOW)})
    monkeypatch.setattr(build, "has_key", lambda name: False)
    ran: list[tuple[str, ...]] = []
    waited: list[int] = []

    def runner(command: tuple[str, ...]) -> int:
        ran.append(command)
        return {"bad": 1, "gaps": 2}.get(command[0], 0)

    outcome = build.build(
        [_step("held", "held"), _step("broken", "bad", "good"), _step("child", "never", needs=("broken",)),
         _step("keyed", "never", key="FRED_API_KEY"), _step("gaps", "gaps", gaps=True), _step("after", "after", needs=("gaps",))],
        report=lambda line: None, runner=runner, wait=lambda report: waited.append(len(ran)),
    )
    assert waited == [0, 1, 2, 3]  # before each command, and not for steps that are skipped or held
    assert ran == [("bad",), ("good",), ("gaps",), ("after",)]
    assert outcome.failed == {"broken": ["bad"]}
    assert outcome.partial == {"gaps": ["gaps"]}
    assert set(outcome.skipped) == {"child", "keyed"}
    assert outcome.done == ["held", "gaps", "after"]


def test_lobbying_key_is_read_under_either_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LDA_API_KEY", raising=False)
    monkeypatch.setenv("LDA_GOV_KEY", "x")
    assert Settings(_env_file=None).lda_api_key == "x"


def test_an_unreachable_database_is_explained_not_dumped(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> None:
        raise psycopg.OperationalError("connection failed: server closed the connection\n\tmore detail")

    monkeypatch.setattr(build, "finished_commands", refuse)
    result = CliRunner().invoke(app, ["build", "--list"])
    assert result.exit_code == 1
    assert "docker compose up -d --wait" in result.output
    assert "Traceback" not in result.output


def test_the_example_settings_describe_one_database() -> None:
    """The app, Docker and dbt settings a new user copies must name the same database."""
    lines = (Path(__file__).parents[1] / ".env.example").read_text().splitlines()
    env = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    assert env["DATABASE_URL"] == (
        f"postgresql://{env['POSTGRES_USER']}:{env['POSTGRES_PASSWORD']}@localhost:{env['POSTGRES_PORT']}/{env['POSTGRES_DB']}"
    )
    assert (env["DBT_PG_USER"], env["DBT_PG_PASSWORD"], env["DBT_PG_PORT"], env["DBT_PG_DBNAME"]) == (
        env["POSTGRES_USER"], env["POSTGRES_PASSWORD"], env["POSTGRES_PORT"], env["POSTGRES_DB"])
