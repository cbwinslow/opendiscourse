"""Unit and live-DB smoke tests for the Ops & Telemetry backend (Phase 5)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from opendiscourse_research.web import api, ops


class FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[dict[str, Any]]:
        return self._rows

    def fetchone(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


class FakeConn:
    def __init__(self, handlers: list[tuple[str, Any]]) -> None:
        self.handlers = handlers

    def execute(self, query: Any, params: Any = None) -> FakeCursor:
        text = str(query)
        for needle, result in self.handlers:
            if needle in text:
                if isinstance(result, Exception):
                    raise result
                return FakeCursor(result)
        return FakeCursor([])


def _fake_open_conn(conn: FakeConn):
    @contextmanager
    def open_conn():
        yield conn

    return open_conn


def test_ops_overview_returns_summary_commands_and_spans() -> None:
    now = datetime(2027, 1, 2, 6, 0, tzinfo=UTC)
    conn = FakeConn(
        [
            ("commands_7d", [{"commands_7d": 12, "failed_commands_7d": 2}]),
            (
                "FROM ingest.command_run",
                [
                    {
                        "command_id": "cmd-1",
                        "command": "load-congress",
                        "argv": ["load-congress"],
                        "started_at": now,
                        "finished_at": now,
                        "seconds": Decimal("4.250"),
                        "exit_code": 0,
                        "error": None,
                    }
                ],
            ),
            ("error_spans_7d", [{"error_spans_7d": 1}]),
            (
                "FROM ingest.span",
                [
                    {
                        "span_id": 1,
                        "command_id": "cmd-1",
                        "kind": "step",
                        "name": "fetch",
                        "started_at": now,
                        "seconds": Decimal("3.100"),
                        "status": "ok",
                    }
                ],
            ),
            ("FROM newest", []),
        ]
    )
    overview = ops.get_ops_overview(conn)
    assert overview["summary"]["commands_7d"] == 12
    assert overview["summary"]["failed_commands_7d"] == 2
    assert overview["summary"]["error_spans_7d"] == 1
    assert overview["commands"][0]["seconds"] == "4.250"
    assert overview["slow_spans"][0]["name"] == "fetch"
    assert overview["warnings"] == []


def test_ops_counts_every_failing_check_and_masks_keys() -> None:
    now = datetime(2027, 1, 2, 6, 0, tzinfo=UTC)
    run = {"command_id": "c", "command": "x", "argv": ["x", "https://a.gov/?api_key=abc123"], "started_at": now, "finished_at": now, "seconds": None, "exit_code": 1, "error": "GET ?api_key=abc123 failed"}
    check = {"check_id": "a", "dataset_id": "d", "status": "fail", "problem_count": 3, "checked_at": now, "failing": 40}
    overview = ops.get_ops_overview(FakeConn([("commands_7d", []), ("FROM ingest.command_run", [run]), ("FROM newest", [check])]))
    assert overview["summary"]["failing_checks"] == 40
    assert "failing" not in overview["failing_checks"][0]
    assert "abc123" not in str(overview)


def test_ops_overview_warns_when_tables_missing() -> None:
    conn = FakeConn([("ingest.", psycopg.errors.UndefinedTable("missing"))])
    overview = ops.get_ops_overview(conn)
    assert len(overview["warnings"]) == 3
    assert overview["commands"] == []


def test_ops_api_routes_and_404() -> None:
    conn = FakeConn([("FROM ingest.command_run", [])])
    client = TestClient(api.create_app(conn_factory=_fake_open_conn(conn)))

    res = client.get("/api/ops/overview?errors_only=true")
    assert res.status_code == 200
    assert "summary" in res.json()

    missing = client.get("/api/ops/commands/nope/spans")
    assert missing.status_code == 404


@pytest.mark.db
def test_live_db_ops_overview_smoke() -> None:
    from db_cluster import cloned_database

    from opendiscourse_research.db import connect

    with cloned_database(), connect() as conn:
        conn.read_only = True
        overview = ops.get_ops_overview(conn, limit=5)
        assert "summary" in overview
        assert isinstance(overview["commands"], list)
        conn.rollback()
