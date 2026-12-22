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
