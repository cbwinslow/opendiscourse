"""SQL-batch spans: time bulk writes at the database boundary.

A bulk write becomes a ``sql`` span under the active run span: every ``executemany``
and ``COPY``, plus a single statement that affects at least ``MIN_EXECUTE_ROWS`` rows.
Only the operation, table, input row count and affected row count are recorded, never
bound values. Raw psycopg connections from :func:`opendiscourse_research.db.connect`
get a traced cursor subclass; SQLModel and SQLAlchemy sessions get engine events.
Recording is in memory and never changes a query or its result;
:func:`opendiscourse_research.spans.flush` pauses it while the span rows are written.
"""

from __future__ import annotations

import re
import select
import time
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg.copy import LibpqWriter

from . import spans

MIN_EXECUTE_ROWS = 1000

_WRITE_OPS = frozenset({"INSERT", "UPDATE", "DELETE", "MERGE", "COPY"})
_LEADING = re.compile(r"^\s*(?:(?:--[^\n]*\n?)|(?:/\*.*?\*/)\s*)*", re.DOTALL)
_IDENT = r'(?:"[^"]+"|[A-Za-z_][\w$]*)'
_WRITE_HEAD = re.compile(
    rf"(?is)^\s*(insert\s+into|insert|update|delete\s+from|merge\s+into|copy)\s+"
    rf"(?:only\s+)?({_IDENT}(?:\.{_IDENT})?)"
)


class PacedCopyWriter(LibpqWriter):
    """Send COPY data no faster than the server takes it.

    The driver queues unsent data in memory and moves the whole queue on every send. When the server is slower
    than the loader that queue grew past 2 GB and each send took longer than the last, so wait until it is empty.
    """

    def write(self, data: Any) -> None:
        super().write(data)
        pgconn = self._pgconn
        while pgconn.flush():
            readable, _, _ = select.select([pgconn.socket], [pgconn.socket], [], 10)
            if readable:
                pgconn.consume_input()


def _statement_text(query: Any, context: Any = None) -> str:
    """Best-effort SQL text for naming; never raises on an unusual query object."""
    if isinstance(query, str):
        return query
    if isinstance(query, (bytes, bytearray)):
        return bytes(query).decode("utf-8", "replace")
    as_string = getattr(query, "as_string", None)
    if callable(as_string):
        with suppress(Exception):
            return str(as_string(context))
    return str(query)


def parse_sql(query: Any, *, context: Any = None) -> tuple[str, str]:
    """Return ``(operation, qualified table)`` from a SQL statement; empty when unknown."""
    text = _LEADING.sub("", _statement_text(query, context), count=1)
    head = _WRITE_HEAD.match(text)
    if head:
        operation = head.group(1).split()[0].upper()
        return operation, head.group(2).replace('"', "")
    first = text.split(None, 1)
    operation = first[0].upper() if first and first[0].isalpha() else ""
    return operation, ""


def _param_count(parameters: Any) -> int | None:
    if isinstance(parameters, (str, bytes, dict)):
        return None
    if isinstance(parameters, (list, tuple)):
        return len(parameters)
    with suppress(TypeError):
        return len(parameters)
    return None


def _rowcount(target: Any) -> int | None:
    with suppress(Exception):
        value = target.rowcount
        return value if isinstance(value, int) and value >= 0 else None
    return None


def _record(
    operation: str,
    table: str,
    *,
    batch: str,
    started_at: datetime,
    seconds: float,
    rows: int | None,
    rowcount: int | None,
    status: str = "ok",
) -> None:
    with suppress(Exception):  # diagnostics must never break a query
        fields: dict[str, Any] = {"operation": operation or "SQL", "batch": batch}
        if table:
            fields["table"] = table
        if rows is not None:
            fields["rows"] = rows
        if rowcount is not None:
            fields["rowcount"] = rowcount
        name = f"{operation} {table}".strip() if operation else "SQL"
        spans.record("sql", name or "SQL", seconds, status=status, started_at=started_at, **fields)


def _trace_statement(
    cursor: Any, query: Any, context: Any, *, started_at: datetime, started: float
) -> None:
    with suppress(Exception):
        operation, table = parse_sql(query, context=context)
        rowcount = _rowcount(cursor)
        if operation in _WRITE_OPS and rowcount is not None and rowcount >= MIN_EXECUTE_ROWS:
            _record(
                operation,
                table,
                batch="execute",
                started_at=started_at,
                seconds=time.monotonic() - started,
                rows=None,
                rowcount=rowcount,
            )


class TracedCursor(psycopg.Cursor[Any]):
    """psycopg cursor that records bulk writes as ``sql`` spans."""

    def execute(self, query, params=None, *, prepare=None, binary=None):
        if spans.is_paused():
            return super().execute(query, params, prepare=prepare, binary=binary)
        started_at = datetime.now(UTC)
        started = time.monotonic()
        result = super().execute(query, params, prepare=prepare, binary=binary)
        _trace_statement(self, query, self.connection, started_at=started_at, started=started)
        return result

    def executemany(self, query, params_seq, *, returning=False):
        if spans.is_paused():
            return super().executemany(query, params_seq, returning=returning)
        rows = _param_count(params_seq)
        if rows == 0:
            return super().executemany(query, params_seq, returning=returning)
        started_at = datetime.now(UTC)
        started = time.monotonic()
        status = "ok"
        try:
            return super().executemany(query, params_seq, returning=returning)
        except BaseException:
            status = "error"
            raise
        finally:
            with suppress(Exception):
                operation, table = parse_sql(query, context=self.connection)
                _record(
                    operation,
                    table,
                    batch="executemany",
                    started_at=started_at,
                    seconds=time.monotonic() - started,
                    rows=rows,
                    rowcount=_rowcount(self),
                    status=status,
                )

    @contextmanager
    def copy(self, statement, params=None, *, writer=None):
        if writer is None and "from stdin" in _statement_text(statement, self).lower():
            writer = PacedCopyWriter(self)
        if spans.is_paused():
            with super().copy(statement, params, writer=writer) as copy:
                yield copy
            return
        started_at = datetime.now(UTC)
        started = time.monotonic()
        status = "ok"
        try:
            with super().copy(statement, params, writer=writer) as copy:
                yield copy
        except BaseException:
            status = "error"
            raise
        finally:
            with suppress(Exception):
                operation, table = parse_sql(statement, context=self.connection)
                rowcount = _rowcount(self)
                _record(
                    operation or "COPY",
                    table,
                    batch="copy",
                    started_at=started_at,
                    seconds=time.monotonic() - started,
                    rows=rowcount,
                    rowcount=rowcount,
                    status=status,
                )


def _sa_before(conn, cursor, statement, parameters, context, executemany) -> None:
    with suppress(Exception):
        if not spans.is_paused():
            context._od_sql_start = (datetime.now(UTC), time.monotonic())


def _sa_after(conn, cursor, statement, parameters, context, executemany) -> None:
    with suppress(Exception):
        marker = getattr(context, "_od_sql_start", None)
        if marker is None:
            return
        delattr(context, "_od_sql_start")
        if spans.is_paused():
            return
        started_at, started = marker
        operation, table = parse_sql(statement)
        if not operation:
            return
        rowcount = _rowcount(cursor)
        rows = _param_count(parameters) if executemany else None
        if executemany:
            if rows == 0:
                return
            batch = "executemany"
        elif operation in _WRITE_OPS and rowcount is not None and rowcount >= MIN_EXECUTE_ROWS:
            batch = "execute"
        else:
            return
        _record(
            operation,
            table,
            batch=batch,
            started_at=started_at,
            seconds=time.monotonic() - started,
            rows=rows,
            rowcount=rowcount,
        )


def instrument_engine(engine: Any) -> None:
    """Attach SQL-batch span events to a SQLAlchemy engine (idempotent)."""
    from sqlalchemy import event

    if event.contains(engine, "before_cursor_execute", _sa_before):
        return
    event.listen(engine, "before_cursor_execute", _sa_before)
    event.listen(engine, "after_cursor_execute", _sa_after)
