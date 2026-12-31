"""Structured logging, secret redaction and run telemetry shared by every connector.

Three things live here so each connector gets them without its own code:

* ``emit`` writes one JSON line per event to ``$OPENDISCOURSE_LOG_DIR/opendiscourse.jsonl``
  (default ``./logs``) and, while an ``IngestionRun`` is active, also to ``ingest.run_event``.
* ``redact`` and ``redact_url`` strip API keys and tokens before anything is stored or printed.
* ``instrument`` adds timing and status events to an ``httpx.Client`` (URL query strings are
  never recorded).

Telemetry must never break a load: every write here swallows its own failures.
"""

from __future__ import annotations

import json
import os
import re
import time
from contextlib import suppress
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

LEVELS = ("debug", "info", "warning", "error")
SLOW_SECONDS = 10.0
_MAX_MESSAGE = 2000
_SENSITIVE_KEY = re.compile(r"(key|token|secret|password|authorization|credential)", re.IGNORECASE)
_SECRET_TEXT = [
    re.compile(r"(?i)\b(bearer|token)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)((?:^|[?&;,\s])(?:api[_-]?key|key|token|access[_-]?token|apikey|registrationkey|userid)=)[^&\s'\",]+"),
]
_current_run: ContextVar[str | None] = ContextVar("od_current_run", default=None)


def redact(value: str) -> str:
    """Return ``value`` with bearer tokens and ``key=...`` query values masked."""
    out = value
    out = _SECRET_TEXT[0].sub(lambda m: f"{m.group(1)} [redacted]", out)
    out = _SECRET_TEXT[1].sub(lambda m: f"{m.group(1)}[redacted]", out)
    return out


def redact_url(url: str) -> str:
    """Return scheme, host and path only; the query string is never kept."""
    parsed = httpx.URL(url)
    return str(parsed.copy_with(query=None, fragment=None, userinfo=b""))


def redact_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Mask sensitive-looking keys and secrets inside string values, recursively."""
    clean: dict[str, Any] = {}
    for name, value in fields.items():
        if _SENSITIVE_KEY.search(name):
            clean[name] = "[redacted]"
        elif isinstance(value, dict):
            clean[name] = redact_fields(value)
        elif isinstance(value, str):
            clean[name] = redact(value)
        else:
            clean[name] = value
    return clean


def bind_run(run_id: str | None) -> object:
    """Attach later events to this run; returns a token for ``unbind_run``."""
    return _current_run.set(str(run_id) if run_id else None)


def unbind_run(token: object) -> None:
    """Detach the run bound by ``bind_run``."""
    _current_run.reset(token)  # type: ignore[arg-type]


def current_run_id() -> str | None:
    """Return the run id events are currently attached to, if any."""
    return _current_run.get()


def log_file() -> Path:
    """Path of the JSON-lines log, from ``OPENDISCOURSE_LOG_DIR`` or ``./logs``."""
    return Path(os.environ.get("OPENDISCOURSE_LOG_DIR") or "logs") / "opendiscourse.jsonl"


def emit(event: str, *, level: str = "info", message: str = "", **fields: Any) -> dict[str, Any]:
    """Record one event to the log file and, inside a run, to ``ingest.run_event``."""
    if level not in LEVELS:
        level = "info"
    run_id = current_run_id()
    record = {
        "at": datetime.now(UTC).isoformat(),
        "level": level,
        "event": event,
        "message": redact(message)[:_MAX_MESSAGE],
        "run_id": run_id,
        "fields": redact_fields(fields),
    }
    with suppress(Exception):  # logging must never break a load
        path = log_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, default=str, sort_keys=True) + "\n")
    if run_id:
        _store(record)
    return record


def _store(record: dict[str, Any]) -> None:
    """Best-effort insert into ``ingest.run_event`` on its own short session."""
    with suppress(Exception):  # telemetry must never break a load
        from .db import session
        from .models.ingest import run_event_table

        with session() as active:
            active.execute(
                run_event_table().insert().values(
                    run_id=record["run_id"],
                    level=record["level"],
                    event=record["event"],
                    message=record["message"],
                    fields=record["fields"],
                )
            )


def _before(request: httpx.Request) -> None:
    request.extensions["od_started"] = time.monotonic()


def _after(response: httpx.Response) -> None:
    request = response.request
    seconds = time.monotonic() - request.extensions.get("od_started", time.monotonic())
    status = response.status_code
    level = "warning" if status >= 400 or seconds > SLOW_SECONDS else "debug"
    with suppress(Exception):
        from . import spans

        spans.record(
            "http", f"{request.method} {request.url.host}", seconds,
            status="error" if status >= 400 else "ok", http_status=status,
        )
    emit(
        "http_call",
        level=level,
        message=f"{request.method} {request.url.host} -> {status}",
        method=request.method,
        url=redact_url(str(request.url)),
        status=status,
        seconds=round(seconds, 3),
        bytes=response.headers.get("content-length"),
    )


def instrument(client: httpx.Client) -> httpx.Client:
    """Attach timing/status events to ``client`` (idempotent) and return it."""
    hooks = client.event_hooks
    if _before not in hooks["request"]:
        hooks["request"] = [*hooks["request"], _before]
        hooks["response"] = [*hooks["response"], _after]
        client.event_hooks = hooks
    return client
