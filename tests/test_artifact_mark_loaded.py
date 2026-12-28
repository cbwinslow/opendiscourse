"""Unit tests for repositories.artifacts.mark_artifacts_loaded."""

from __future__ import annotations

from typing import Self

from opendiscourse_research.repositories.artifacts import mark_artifacts_loaded


class _FakeCursor:
    def __init__(self, rowcount: int) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []
        self.rowcount = rowcount

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[object, ...]) -> None:
        self.executed.append((sql, params))


class _FakeConn:
    def __init__(self, rowcount: int = 0) -> None:
        self.cur = _FakeCursor(rowcount)

    def cursor(self) -> _FakeCursor:
        return self.cur


def test_mark_artifacts_loaded_empty_noop() -> None:
    conn = _FakeConn(rowcount=5)
    assert mark_artifacts_loaded([], conn=conn) == 0
    assert mark_artifacts_loaded([None, None], conn=conn) == 0
    assert conn.cur.executed == []


def test_mark_artifacts_loaded_dedupes_and_guards_status() -> None:
    conn = _FakeConn(rowcount=2)
    count = mark_artifacts_loaded(["id-1", "id-2", "id-1", None], conn=conn)
    assert count == 2
    assert len(conn.cur.executed) == 1
    sql, params = conn.cur.executed[0]
    assert "status = 'downloaded'" in sql
    assert "status = 'loaded'" in sql
    assert params == (["id-1", "id-2"],)
