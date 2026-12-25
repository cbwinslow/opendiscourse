"""The Dagster view shows every load, starts none, and never calls a partial load complete."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from db_cluster import cloned_database

from opendiscourse_research.build import Step, load_manifest
from opendiscourse_research.db import connect

dg = pytest.importorskip("dagster", reason="needs the orchestration extra; CI runs this file with it")
from opendiscourse_research import orchestration as view

AT = datetime(2026, 12, 25, 3, tzinfo=UTC)


def _step(**changes: Any) -> Step:
    return Step(**{"id": "a", "title": "A", "group": "g", "profile": "core", "commands": (("load-a",),), **changes})


def _row(argv: list[str], exit_code: int = 0, minutes: int = 0, error: str | None = None) -> dict[str, Any]:
    at = AT + timedelta(minutes=minutes)
    return {"command_id": f"id{minutes}", "argv": argv, "started_at": at, "finished_at": at, "seconds": 90,
            "exit_code": exit_code, "error": error, "code_version": None}


def test_every_load_is_shown_with_what_it_needs_and_none_can_start() -> None:
    graph = view.defs.resolve_asset_graph()
    steps = load_manifest()
    assert {key.to_user_string() for key in graph.get_all_asset_keys()} == {step.id for step in steps}
    assert not graph.executable_asset_keys
    assert {key.asset_key.to_user_string() for key in graph.asset_check_keys} == {step.id for step in steps}
    for step in steps:
        assert {k.to_user_string() for k in graph.get(dg.AssetKey(step.id)).parent_keys} == set(step.needs)


@pytest.mark.parametrize(("gaps", "code", "result", "versions", "passed"), [
    (False, 0, "loaded", 1, True),
    (True, 2, "loaded with gaps", 1, False),
    (False, 2, "failed", 0, False),
    (True, 1, "failed", 0, False),
])
def test_a_run_is_reported_as_what_it_was(gaps: bool, code: int, result: str, versions: int, passed: bool) -> None:
    found = view.events(_step(gaps=gaps), _row(["load-a"], code))
    checks = [e for e in found if isinstance(e, dg.AssetCheckEvaluation)]
    assert len(found) - len(checks) == versions
    assert [c.passed for c in checks] == [passed]
    assert checks[0].metadata["result"].value == result
    assert ("reason" in checks[0].metadata) is (result != "loaded")


def test_every_entry_belongs_to_a_shown_load() -> None:
    """A name with a hyphen must not become another asset."""
    shown = view.defs.resolve_asset_graph().get_all_asset_keys()
    for step in load_manifest():
        assert {event.asset_key for event in view.events(step, _row(list(step.commands[0])))} == {dg.AssetKey(step.id)} <= shown


def test_commands_outside_the_list_are_counted() -> None:
    found, other = view.collect([_step()], [_row(["load-a"]), _row(["load-a", "--limit", "5"]), _row(["runs", "list"])])
    assert (len(found), other) == (2, 2)


def test_the_sensor_carries_on_after_the_last_command(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str | None] = []

    def fake(cursor: str | None) -> list[dict[str, Any]]:
        asked.append(cursor)
        return [_row(["runs", "list"], minutes=1), _row(["runs", "list"], minutes=2)] if cursor is None else []

    monkeypatch.setattr(view, "finished_since", fake)
    with dg.DagsterInstance.ephemeral() as instance:
        first = view.command_history(dg.build_sensor_context(instance=instance))
        assert json.loads(first.cursor) == [(AT + timedelta(minutes=2)).isoformat(), "id2"]
        again = view.command_history(dg.build_sensor_context(instance=instance, cursor=first.cursor))
    assert again.skip_reason and again.cursor is None and asked == [None, first.cursor]


@pytest.mark.db
def test_the_history_is_read_in_order_and_recent_rows_wait() -> None:
    now = datetime.now(UTC)
    finished = {"b2": now - timedelta(hours=1), "b1": now - timedelta(hours=1), "a": now - timedelta(hours=2), "new": now}
    with cloned_database():
        with connect() as conn:
            for command_id, at in finished.items():
                conn.execute(
                    "INSERT INTO ingest.command_run (command_id, command, argv, started_at, finished_at, seconds, exit_code) "
                    "VALUES (%s, 'x', '[\"load-a\"]', %s, %s, 1, 0)", (command_id, at, at))
            conn.commit()
        rows = view.finished_since(None, limit=2)
        assert [r["command_id"] for r in rows] == ["a", "b1"]
        cursor = json.dumps([rows[-1]["finished_at"].isoformat(), "b1"])
        assert [r["command_id"] for r in view.finished_since(cursor)] == ["b2"]


def test_a_database_error_is_not_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_cursor: str | None) -> list[dict[str, Any]]:
        raise RuntimeError("database is down")

    monkeypatch.setattr(view, "finished_since", broken)
    with dg.DagsterInstance.ephemeral() as instance, pytest.raises(RuntimeError, match="database is down"):
        view.command_history(dg.build_sensor_context(instance=instance))
