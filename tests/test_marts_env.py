"""dbt gets its connection from DATABASE_URL when that is complete."""

from __future__ import annotations

import pytest

from opendiscourse_research import marts


def test_database_url_wins_when_it_names_a_host_and_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DBT_PG_PORT", "1")
    monkeypatch.setattr(marts.settings, "database_url", "postgresql://u:p@localhost:5999/db")
    env = marts.dbt_environment()
    assert [env[f"DBT_PG_{k}"] for k in ("HOST", "PORT", "USER", "PASSWORD", "DBNAME")] == ["localhost", "5999", "u", "p", "db"]


def test_peer_authentication_keeps_the_dbt_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DBT_PG_PORT", "5434")
    monkeypatch.setattr(marts.settings, "database_url", "postgresql:///opendiscourse?port=5434")
    assert marts.dbt_environment()["DBT_PG_PORT"] == "5434"


@pytest.mark.parametrize(("codes", "expected"), [((0, 0), 0), ((1, 0), 1), ((0, 1), 2)])
def test_exit_code_tells_a_failed_check_from_a_failed_build(monkeypatch: pytest.MonkeyPatch, codes: tuple[int, int], expected: int) -> None:
    results = dict(zip(("run", "test"), codes, strict=True))
    monkeypatch.setattr(marts, "_dbt", lambda verb, models: results[verb])
    assert marts.build_marts([]) == expected


def test_rebuilding_one_table_includes_what_is_built_on_it(monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []

    def run(command: list[str], **_: object) -> object:
        commands.append(command)
        return type("Done", (), {"returncode": 0})()

    monkeypatch.setattr(marts.subprocess, "run", run)
    monkeypatch.setattr(marts, "dbt_program", lambda: "dbt")
    assert marts.build_marts(["mart_bill_clauses", "stg_bills+"]) == 0
    assert [c[-2:] for c in commands] == [["mart_bill_clauses+", "stg_bills+"]] * 2
