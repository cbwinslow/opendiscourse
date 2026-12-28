"""Timed, nested steps (spans) recorded for the command that is running.

``span("http", "GET example.org")`` times a block and remembers its parent, so a command
becomes a call tree: command, connector run, provider call, SQL batch. Spans are held in
memory and written once, when the command ends (``flush``), so recording costs almost
nothing and a database problem can never break a load.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import wraps
from threading import Lock
from typing import Any, ParamSpec, TypeVar

from . import otel
from .telemetry import current_run_id, redact, redact_fields

P = ParamSpec("P")
R = TypeVar("R")
MAX_SPANS = 5000  # a runaway loop must not grow memory without bound


@dataclass
class Span:
    """One finished step."""

    seq: int
    parent_seq: int | None
    kind: str
    name: str
    started_at: datetime
    seconds: float
    status: str
    run_id: str | None
    fields: dict[str, Any] = field(default_factory=dict)


_collected: list[Span] = []
_dropped = 0
_lock = Lock()
_next_seq = 0
_parent: ContextVar[int | None] = ContextVar("od_span_parent", default=None)
_paused: ContextVar[bool] = ContextVar("od_spans_paused", default=False)


def reset() -> None:
    """Forget collected spans (start of a command)."""
    global _dropped, _next_seq
    with _lock:
        _collected.clear()
        _dropped = 0
        _next_seq = 0


def _new_seq() -> int:
    global _next_seq
    with _lock:
        _next_seq += 1
        return _next_seq


def _add(item: Span) -> None:
    global _dropped
    with _lock:
        if len(_collected) < MAX_SPANS:
            _collected.append(item)
        else:
            _dropped += 1


@contextmanager
def span(kind: str, name: str, **fields: Any):
    """Time the block as a child of the surrounding span; an exception marks it ``error``."""
    seq = _new_seq()
    token = _parent.set(seq)
    parent = token.old_value if token.old_value is not token.MISSING else None
    started = datetime.now(UTC)
    clock = time.monotonic()
    status = "ok"
    try:
        with otel.start_span(kind, name, **fields):
            yield
    except BaseException as exc:
        status = "error"
        fields = {**fields, "error": redact(f"{type(exc).__name__}: {exc}")[:300]}
        raise
    finally:
        _parent.reset(token)
        _add(
            Span(
                seq=seq,
                parent_seq=parent,
                kind=kind,
                name=redact(name)[:300],
                started_at=started,
                seconds=round(time.monotonic() - clock, 3),
                status=status,
                run_id=current_run_id(),
                fields=redact_fields(fields),
            )
        )


def traced(kind: str = "function", name: str | None = None) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorator: time every call of a function and record its failures, inside the running command.

    ``@traced("parse")`` is enough for a slow or fragile function. Arguments are never recorded.
    """

    def wrap(function: Callable[P, R]) -> Callable[P, R]:
        label = name or f"{function.__module__.rpartition('.')[2]}.{function.__qualname__}"

        @wraps(function)
        def call(*args: P.args, **kwargs: P.kwargs) -> R:
            with span(kind, label):
                return function(*args, **kwargs)

        return call

    return wrap


def record(
    kind: str,
    name: str,
    seconds: float,
    *,
    status: str = "ok",
    started_at: datetime | None = None,
    **fields: Any,
) -> None:
    """Add an already-measured step (for example an HTTP call timed by a hook)."""
    started = started_at or datetime.now(UTC)
    otel.record_span(kind, name, seconds, status=status, started_at=started, **fields)
    _add(
        Span(
            seq=_new_seq(),
            parent_seq=_parent.get(),
            kind=kind,
            name=redact(name)[:300],
            started_at=started,
            seconds=round(seconds, 3),
            status=status,
            run_id=current_run_id(),
            fields=redact_fields(fields),
        )
    )


@contextmanager
def pause():
    """Stop tracing new steps while diagnostic writes themselves run."""
    token = _paused.set(True)
    try:
        yield
    finally:
        _paused.reset(token)


def is_paused() -> bool:
    """Whether tracing is paused in the current context."""
    return _paused.get()


def collected() -> list[Span]:
    """Spans recorded so far, in start order of their sequence number."""
    with _lock:
        return sorted(_collected, key=lambda item: item.seq)


def dropped() -> int:
    """How many spans were discarded after ``MAX_SPANS``."""
    return _dropped


def flush_partial(command_id: str) -> int:
    """Checkpoint any collected spans for an in-flight command; returns rows written.

    Never raises and never clears ``_collected`` so callers still see the full
    in-memory tree; ``ON CONFLICT (command_id, seq) DO NOTHING`` makes repeated
    checkpoints safe if a long load is killed mid-run (ADR 0013 Stage 3).
    """
    from psycopg.types.json import Jsonb

    from .db import connect

    items = collected()
    if not items:
        return 0
    written = 0
    with pause(), suppress(Exception), connect() as conn, conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO ingest.span
                (command_id, seq, parent_seq, kind, name, started_at, seconds, status, run_id, fields)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            [
                (
                    command_id, s.seq, s.parent_seq, s.kind, s.name, s.started_at,
                    s.seconds, s.status, s.run_id, Jsonb(s.fields),
                )
                for s in items
            ],
        )
        written = max(cursor.rowcount, 0)
        conn.commit()
    return written


def flush(command: dict[str, Any]) -> bool:
    """Write the command row and its spans to the database; never raises, returns success."""
    from psycopg.types.json import Jsonb

    from .db import connect

    otel.force_flush()
    items = collected()
    with pause(), suppress(Exception):  # diagnostics must never break or slow a command's exit
        with connect() as conn:
            conn.execute(
                """
                INSERT INTO ingest.command_run
                    (command_id, command, argv, started_at, finished_at, seconds, exit_code, error, os, python, code_version)
                VALUES (%(command_id)s, %(command)s, %(argv)s, %(started_at)s, %(finished_at)s,
                        %(seconds)s, %(exit_code)s, %(error)s, %(os)s, %(python)s, %(code_version)s)
                ON CONFLICT (command_id) DO NOTHING
                """,
                {"code_version": None, **command, "argv": Jsonb(command.get("argv", []))},
            )
            if items:
                with conn.cursor() as cursor:
                    cursor.executemany(
                        """
                        INSERT INTO ingest.span
                            (command_id, seq, parent_seq, kind, name, started_at, seconds, status, run_id, fields)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        [
                            (
                                command["command_id"], s.seq, s.parent_seq, s.kind, s.name, s.started_at,
                                s.seconds, s.status, s.run_id, Jsonb(s.fields),
                            )
                            for s in items
                        ],
                    )
            conn.commit()
        return True
    return False
