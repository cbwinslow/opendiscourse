"""The loading page: what runs, how far sources are, and what the last checks said."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pytest
from db_cluster import cloned_database
from fastapi.testclient import TestClient

from opendiscourse_research.db import connect
from opendiscourse_research.web import api, progress

NOW = datetime(2027, 1, 1, tzinfo=UTC)
CHECKS = """
checks:
  - {id: years-listed, dataset: epa.tri, title: Every year is loaded, needs: t, sql: SELECT 1, parts: COUNT YEARS}
  - {id: other, dataset: epa.tri, title: Another rule, needs: t, sql: SELECT 1}
"""


class _Rows:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows

    def fetchall(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.rows]


class _Conn:
    """Answers by the query asked; an exception given as an answer is raised."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers, self.params = answers, {}

    def execute(self, sql: str, params: Any = ()) -> _Rows:
        self.params[sql] = params
        answer = self.answers.get(sql, [])
        if isinstance(answer, Exception):
            raise answer
        return _Rows(answer)


def _source(**given: Any) -> dict[str, Any]:
    return {"dataset_id": "epa.tri", "title": "TRI", "loaded_at": NOW, "last_status": "succeeded", "passed": 1, "checks": 1,
            "checked_at": NOW + timedelta(hours=1), "failing": []} | given


@pytest.mark.unit
def test_a_source_is_called_passed_only_when_its_newest_load_was_checked() -> None:
    assert progress._state(_source()) == "passed"
    assert progress._state(_source(checked_at=NOW - timedelta(hours=1))) == "changed"
    assert progress._state(_source(checks=0, checked_at=None)) == "unchecked"
    assert progress._state(_source(last_status="failed")) == "failed", "an earlier good load does not hide a failed one"
    assert progress._state(_source(loaded_at=None, last_status="failed", checks=0, checked_at=None)) == "failed"
    assert progress._state(_source(failing=[{"status": "could_not_run"}, {"status": "fail"}])) == "problems"
    assert progress._state(_source(failing=[{"status": "could_not_run"}])) == "could_not_run"


@pytest.mark.unit
def test_parts_problems_and_commands_are_reported_in_words(tmp_path: Path) -> None:
    manifest = tmp_path / "checks.yaml"
    manifest.write_text(CHECKS, encoding="utf-8")
    failing = {"check_id": "years-listed", "status": "fail", "problem_count": 33, "problems": ["1988: not loaded"], "checked_at": "2027-01-01"}
    conn = _Conn({
        "COUNT YEARS": [{"item": "Toxic releases", "unit": "years", "held": 6, "published": 39}],
        progress._SOURCES: [_source(failing=[failing])],
        progress._RECENT: [{"command": "load-epa-tri", "argv": ["load-epa-tri", "--year", "2021"], "finished_at": NOW, "seconds": 9, "exit_code": 0, "error": None}],
    })
    known = tmp_path / "known_errors.yaml"
    known.write_text('errors: [{record: check other, problems: ["a: 1", "b: 2"]}]', encoding="utf-8")
    found = progress.get_progress(conn, manifest, known)
    assert found["sources"][0]["title"] == "TRI (2 known errors or gaps of the publisher)", "a passed check must not hide what the publisher got wrong"
    assert found["parts"] == [{"dataset_id": "epa.tri", "title": "Toxic releases", "unit": "years", "held": 6, "published": 39}]
    assert found["sources"][0]["state"] == "problems" and found["sources"][0]["failing"][0]["title"] == "Every year is loaded"
    assert found["recent"][0]["line"] == "load-epa-tri --year 2021"
    assert conn.params[progress._SOURCES][0] == ["years-listed", "other"]  # results of checks that no longer exist are left out


@pytest.mark.unit
def test_a_count_that_cannot_be_read_is_named_and_the_page_still_opens(tmp_path: Path) -> None:
    manifest = tmp_path / "checks.yaml"
    manifest.write_text(CHECKS, encoding="utf-8")
    found = progress.get_progress(_Conn({"COUNT YEARS": psycopg.errors.UndefinedTable("no table")}), manifest)
    assert found["parts"] == [] and found["parts_unread"] == ["years-listed"]


@pytest.mark.unit
def test_without_the_project_folder_every_stored_check_counts(tmp_path: Path) -> None:
    conn = _Conn({})
    assert progress.get_progress(conn, tmp_path / "missing.yaml")["sources"] == []
    assert conn.params[progress._SOURCES] == (None, None)


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        yield


@pytest.mark.db
def test_the_page_answers_on_an_empty_database(database: None) -> None:
    @contextmanager
    def read_only():
        with connect() as conn:
            conn.read_only = True
            yield conn
            conn.rollback()

    answer = TestClient(api.create_app(conn_factory=read_only)).get("/api/progress")
    assert answer.status_code == 200
    found = answer.json()
    assert found["parts_unread"] == [] and all(p["held"] <= p["published"] for p in found["parts"])


@pytest.mark.db
def test_a_load_of_several_days_is_shown_while_it_runs_and_after_it_ends(database: None) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO catalog.provider (provider_id, name) VALUES ('p', 'P') ON CONFLICT DO NOTHING")
        conn.execute("INSERT INTO catalog.dataset (dataset_id, provider_id, title, access_method, grain_description) VALUES ('p.long', 'p', 'Long load', 'file', 'row')")
        conn.execute("INSERT INTO ingest.run (dataset_id, mode, status, started_at) VALUES ('p.long', 'manual', 'running', now() - interval '3 days')")
        conn.execute(
            "INSERT INTO ingest.command_run (command_id, command, started_at, finished_at, seconds, exit_code) "
            "VALUES ('long', 'load-long', now() - interval '3 days', now(), 259200, 0)"
        )
        found = progress.get_progress(conn)
        conn.rollback()
    assert [(r["title"], r["long"]) for r in found["running"]] == [("Long load", True)]
    assert [r["line"] for r in found["recent"]] == ["load-long"]
