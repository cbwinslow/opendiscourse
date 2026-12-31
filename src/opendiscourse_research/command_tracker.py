"""Command center: every ``research-db`` invocation is recorded and can be reviewed.

``main`` is the console entry point. It wraps the Typer app, writes one
``command_started`` and one ``command_finished`` event (duration, exit code, redacted
arguments, failure traceback tail) to the telemetry log, and never changes what the
command does or returns. ``command-report`` reads those events back to show slow,
failing and unfinished commands. The log is local JSON lines (``telemetry.log_file``),
so it needs no database and works on every platform.
"""

from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import sys
import time
import traceback
import uuid
from collections import defaultdict, deque
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta
from functools import cache
from importlib import metadata
from typing import Any

import typer

from . import spans
from .config import PROJECT_ROOT
from .telemetry import SLOW_SECONDS, emit, log_file, redact

COMMAND_EVENTS = ("command_started", "command_finished")
_TRACE_TAIL = 1500
_TERMINAL_CODES = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_current_id: str | None = None


def command_name(argv: Sequence[str]) -> str:
    """Leading words that are not options, e.g. ``ingest govinfo`` (at most two)."""
    words: list[str] = []
    for arg in argv:
        if arg.startswith("-"):
            break
        words.append(arg)
        if len(words) == 2:
            break
    return " ".join(words) or "(none)"


def _strip_url_secrets(arg: str) -> str:
    """Drop user:password@, query string and fragment from any URL in ``arg``."""
    prefix, _, rest = arg.partition("://")
    host_part = rest.split("?", 1)[0].split("#", 1)[0]
    if "@" in host_part.split("/", 1)[0]:
        host_part = host_part.split("@", 1)[1]
    return f"{prefix}://{host_part}"


def safe_argv(argv: Sequence[str]) -> list[str]:
    """Arguments with secrets masked (``--api-key abc`` and ``--api-key=abc``)."""
    out: list[str] = []
    mask_next = False
    for arg in argv:
        if mask_next:
            out.append("***")
            mask_next = False
            continue
        lowered = arg.lower()
        sensitive = any(word in lowered for word in ("key", "token", "secret", "password"))
        if arg.startswith("--") and sensitive and "=" in arg:
            out.append(arg.split("=", 1)[0] + "=***")
        elif arg.startswith("--") and sensitive:
            out.append(arg)
            mask_next = True
        elif "://" in arg:
            out.append(redact(_strip_url_secrets(arg)))
        else:
            out.append(redact(arg))
    return out


def _exit_code(exc: SystemExit) -> int:
    code = exc.code
    if code is None:
        return 0
    return code if isinstance(code, int) else 1


def current_command_id() -> str | None:
    """The id of the command this process is running, or ``None`` outside ``research-db``."""
    return _current_id


def _shorten(text: str, room: int) -> str:
    """Cut a long text in its middle, never at its start or end."""
    return text if len(text) <= room else f"{text[:room // 2]} ... {text[-(room // 2 - 5):]}"


def describe(exc: BaseException) -> str:
    """The error's type and message, then those of the errors that caused it, as Python itself would show them."""
    causes: list[str] = []
    seen = {id(exc)}
    current: BaseException | None = exc
    while current is not None:
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
        if current is None or id(current) in seen:
            break
        seen.add(id(current))
        causes.append(redact(f"Caused by {type(current).__name__}: {current}"))
    text = redact(f"{type(exc).__name__}: {exc}")
    if not causes:
        return _shorten(text, _TRACE_TAIL)
    return _shorten(text, _TRACE_TAIL * 2 // 3 - 1) + "\n" + _shorten("\n".join(causes), _TRACE_TAIL // 3)


@contextmanager
def last_output() -> Iterator[deque[str]]:
    """Keep the end of what the command prints, so that a run that stops without an exception can say why.

    The streams stay the same objects and print as before; only what passes through ``write`` is remembered.
    """
    kept: deque[str] = deque(maxlen=400)

    def remember(write: Any) -> Any:
        def both(text: Any) -> Any:
            written = write(text)
            if isinstance(text, str):  # click first tries an empty byte string, to learn what the stream takes
                kept.append(redact(text)[-_TRACE_TAIL:])  # masked first: a cut could take away the name that marks a key
            return written

        return both

    changed: list[tuple[Any, Any]] = []
    for stream in {id(s): s for s in (sys.stdout, sys.stderr)}.values():
        with suppress(AttributeError):  # no stream at all, or one that cannot be watched
            before = getattr(stream, "__dict__", {}).get("write")  # someone else may watch this stream too
            stream.write = remember(stream.write)  # type: ignore[method-assign, union-attr]
            changed.append((stream, before))
    try:
        yield kept
    finally:
        for stream, before in changed:
            with suppress(AttributeError):
                if before is None:
                    del stream.write
                else:
                    stream.write = before


def last_message(kept: deque[str]) -> str | None:
    """What a command printed last: its last sentence first, then the lines before it, without colours and drawn-over progress."""
    printed = "".join(kept)
    if len(kept) == kept.maxlen:  # older output was dropped, perhaps within a line: a key may have lost its name there
        printed = "".join(re.split(r"([\r\n])", printed, maxsplit=1)[2:])
    lines = [line.rsplit("\r", 1)[-1].rstrip() for line in _TERMINAL_CODES.sub("", printed).replace("\r\n", "\n").rstrip("\r").split("\n")]
    lines = [redact(line) for line in lines if line.strip()]
    if not lines:
        return None
    at = next((n for n in range(len(lines) - 1, -1, -1) if re.search(r"[A-Za-z]{2}", lines[n])), len(lines) - 1)  # not a closing bracket
    text = f"It printed last: {lines[at].strip()[:_TRACE_TAIL // 2]}"
    before = "\n".join(lines[:at])
    room = _TRACE_TAIL - len(text) - len("\nBefore that:\n")
    return f"{text}\nBefore that:\n{before[-room:]}" if before else text


def failure_reason(exc: BaseException) -> str | None:
    """The error behind a command that printed a message and exited, found through the exception chain."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if not isinstance(current, SystemExit | typer.Exit):
            return describe(current)
        current = current.__cause__ or current.__context__
    return None


@cache
def code_version() -> str:
    """The git commit running, marked ``+edited`` when tracked files differ; else the package version.

    ``--no-optional-locks``: a ``git status`` stopped by the time limit must not leave ``index.lock`` behind, which blocks every later commit.
    """
    def git(*args: str) -> str:
        return subprocess.run(["git", "--no-optional-locks", "-C", str(PROJECT_ROOT), *args], capture_output=True, text=True, timeout=5, check=True).stdout.strip()

    try:
        return git("rev-parse", "--short=12", "HEAD") + ("+edited" if git("status", "--porcelain", "--untracked-files=no") else "")
    except (OSError, subprocess.SubprocessError):
        with suppress(metadata.PackageNotFoundError):
            return metadata.version("opendiscourse-research")
        return "unknown"


#: Commands that only answer a question, some of them every minute. Exit code 2 is an answer there, not a failure to report.
QUESTIONS = frozenset({"server-calm"})


def run_tracked(call: Any, argv: Sequence[str]) -> int:
    """Run ``call()`` while recording start, finish, duration and failures.

    Returns the exit code. Exceptions from ``call`` propagate after being recorded.
    """
    global _current_id
    if command_name(argv) in QUESTIONS:
        call()
        return 0
    command_id = _current_id = uuid.uuid4().hex[:12]
    name = command_name(argv)
    base = {
        "command_id": command_id,
        "command": name,
        "argv": safe_argv(argv),
        "python": platform.python_version(),
        "os": platform.system(),
        "pid": os.getpid(),
    }
    emit("command_started", message=name, **base)
    spans.reset()
    started_at = datetime.now(UTC)
    started = time.monotonic()
    exit_code = 0
    error: str | None = None
    try:
        with last_output() as printed:
            call()
    except SystemExit as exc:
        exit_code = _exit_code(exc)
        if exit_code:
            error = failure_reason(exc) or (redact(exc.code) if isinstance(exc.code, str) else last_message(printed))
        raise
    except BaseException as exc:
        exit_code = 1
        error = describe(exc)
        where = redact("".join(traceback.format_tb(exc.__traceback__)))
        if room := _TRACE_TAIL - len(error) - 1:
            error = f"{error}\n{where[-room:]}" if room > 0 else error
        raise
    finally:
        seconds = round(time.monotonic() - started, 3)
        fields: dict[str, Any] = {
            "command_id": command_id,
            "command": name,
            "exit_code": exit_code,
            "seconds": seconds,
        }
        if error:
            fields["error"] = error
        emit(
            "command_finished",
            level="error" if exit_code else ("warning" if seconds >= SLOW_SECONDS * 6 else "info"),
            message=f"{name} exit={exit_code} {seconds}s",
            **fields,
        )
        spans.flush(
            {
                "command_id": command_id,
                "command": name,
                "argv": base["argv"],
                "started_at": started_at,
                "finished_at": datetime.now(UTC),
                "seconds": seconds,
                "exit_code": exit_code,
                "error": error,
                "os": base["os"],
                "python": base["python"],
                "code_version": code_version(),
            }
        )
    return exit_code


def _not_set_up(exc: BaseException) -> bool:
    """True when a command failed because the database was never set up with ``init-db``."""
    import psycopg

    from .db import connect

    current: BaseException | None = exc
    while current is not None and not isinstance(current, psycopg.errors.UndefinedTable | psycopg.errors.InvalidSchemaName):
        current = current.__cause__ or current.__context__
    if current is None:
        return False
    try:
        with connect() as conn:
            row = conn.execute("SELECT to_regclass('public.alembic_version') IS NULL AS missing").fetchone()
    except psycopg.Error:
        return False
    return bool(row and row["missing"])


def main() -> None:
    """Console entry point for ``research-db``."""
    from .cli import app

    exit_code = 0
    try:
        run_tracked(app, sys.argv[1:])
    except SystemExit as exc:
        exit_code = _exit_code(exc)
    except Exception as exc:
        if not _not_set_up(exc):
            raise
        typer.secho("The database is empty: its tables have not been created. Run `research-db init-db` first, then this command again.", err=True, fg=typer.colors.RED)
        exit_code = 1
    sys.exit(exit_code)


def read_events(since: datetime | None = None) -> Iterable[dict[str, Any]]:
    """Command events from the log, oldest first; unreadable lines are skipped."""
    path = log_file()
    if not path.exists():
        return
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            with suppress(ValueError):
                record = json.loads(line)
                if record.get("event") not in COMMAND_EVENTS:
                    continue
                if since and datetime.fromisoformat(record["at"]) < since:
                    continue
                yield record


def build_report(*, days: int = 7, slow_seconds: float = 60.0, limit: int = 15) -> dict[str, Any]:
    """Per-command totals, slowest and failed runs, and starts with no finish."""
    since = datetime.now(UTC) - timedelta(days=days)
    started: dict[str, dict[str, Any]] = {}
    finished: dict[str, dict[str, Any]] = {}
    for record in read_events(since):
        cid = record["fields"].get("command_id")
        if not cid:
            continue
        (started if record["event"] == "command_started" else finished)[cid] = record
    per: dict[str, dict[str, Any]] = defaultdict(lambda: {"runs": 0, "failed": 0, "seconds": 0.0, "max": 0.0})
    runs: list[dict[str, Any]] = []
    for cid, record in finished.items():
        f = record["fields"]
        row = per[f["command"]]
        row["runs"] += 1
        row["failed"] += 1 if f.get("exit_code") else 0
        row["seconds"] += f.get("seconds", 0.0)
        row["max"] = max(row["max"], f.get("seconds", 0.0))
        runs.append({"at": record["at"], "command_id": cid, **f})
    unfinished = [
        {"at": r["at"], "command_id": cid, "command": r["fields"]["command"]}
        for cid, r in started.items()
        if cid not in finished and cid != _current_id
    ]
    summary = [
        {"command": name, "runs": v["runs"], "failed": v["failed"],
         "avg_seconds": round(v["seconds"] / v["runs"], 2), "max_seconds": round(v["max"], 2)}
        for name, v in sorted(per.items(), key=lambda item: -item[1]["runs"])
    ]
    return {
        "window_days": days,
        "commands": summary,
        "failed": sorted((r for r in runs if r.get("exit_code")), key=lambda r: r["at"], reverse=True)[:limit],
        "slow": sorted((r for r in runs if r["seconds"] >= slow_seconds), key=lambda r: -r["seconds"])[:limit],
        "unfinished": unfinished[-limit:],
        "log_file": str(log_file()),
    }


def render_text(report: dict[str, Any]) -> str:
    """Human-readable command report."""
    lines = [f"Commands, last {report['window_days']} days  (log: {report['log_file']})", ""]
    if not report["commands"] and not report["unfinished"]:
        return "\n".join([*lines, "No commands recorded yet."])
    if report["commands"]:
        lines.append(f"{'command':34} {'runs':>5} {'fail':>5} {'avg s':>8} {'max s':>8}")
    lines += [
        f"{c['command'][:34]:34} {c['runs']:>5} {c['failed']:>5} {c['avg_seconds']:>8} {c['max_seconds']:>8}"
        for c in report["commands"]
    ]
    if report["failed"]:
        lines += ["", "Failed:"]
        lines += [f"  {r['at'][:19]}  {r['command']}  exit {r['exit_code']}  {r['command_id']}" for r in report["failed"]]
    if report["slow"]:
        lines += ["", "Slow:"]
        lines += [f"  {r['at'][:19]}  {r['command']}  {r['seconds']}s  {r['command_id']}" for r in report["slow"]]
    if report["unfinished"]:
        lines += ["", "Started but not finished (still running, or killed/crashed):"]
        lines += [f"  {r['at'][:19]}  {r['command']}  {r['command_id']}" for r in report["unfinished"]]
    return "\n".join(lines)
