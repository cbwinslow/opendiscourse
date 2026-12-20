"""Alert hook for command-center anomalies: file and log first, email/webhook later.

``run_alerts`` compares the current anomaly list with the set already active in a
small state file and appends one JSON line per change to the alert file: ``fired``
when an anomaly first appears and ``resolved`` when it no longer appears. Each change
is also written to the telemetry log as an ``alert`` event. Writes are serialized with
a file lock and the state is replaced atomically, so two checks cannot double-alert.
A file problem is returned in ``error`` and never raised into a monitoring command.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .file_lock import lock_exclusive, unlock
from .telemetry import emit, log_file, redact


def default_alert_file() -> Path:
    """Default alert JSON-lines file beside the telemetry log (``logs/alerts.jsonl``)."""
    return log_file().parent / "alerts.jsonl"


def state_file(alert_file: Path) -> Path:
    """Where the set of already-alerted anomalies is remembered between checks."""
    return alert_file.with_name(alert_file.name + ".state.json")


def alert_key(anomaly: dict[str, Any]) -> str:
    """Stable identity of an anomaly across checks, used to avoid repeating alerts."""
    kind = str(anomaly.get("kind", "unknown"))
    name = str(anomaly.get("name", ""))
    if kind == "stale":
        return f"stale:{name}"
    if kind == "repeated_failure":
        return f"repeated_failure:{name}"
    if kind == "row_band":
        return f"row_band:{anomaly.get('run_id')}:{name}"
    if kind == "slow":
        return f"slow:{anomaly.get('command_id')}:{name}"
    if kind == "stuck_run":
        return f"stuck_run:{anomaly.get('run_id')}"
    if kind == "crashed_command":
        return f"crashed_command:{anomaly.get('command_id')}"
    ident = anomaly.get("command_id") or anomaly.get("run_id") or name
    return f"{kind}:{ident}"


def _read_state(path: Path) -> tuple[dict[str, dict[str, Any]], str | None]:
    """Active anomalies from the state file; a missing file is empty, a bad one is reported."""
    if not path.exists():
        return {}, None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        active = loaded.get("active")
        if not isinstance(active, dict):
            raise ValueError("active is not a mapping")
        return active, None
    except (OSError, ValueError) as exc:
        return {}, f"alert state unreadable ({exc}); treating current anomalies as new"


def _write_state(path: Path, active: dict[str, dict[str, Any]]) -> None:
    """Replace the state file atomically so a crash cannot leave a half-written file."""
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps({"active": active}, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temp, path)


def _event(
    action: str, key: str, anomaly: dict[str, Any], at: str, *, first_seen: str
) -> dict[str, Any]:
    """One JSON-lines alert record for a fired or resolved anomaly."""
    return {
        "at": at,
        "action": action,
        "key": key,
        "kind": anomaly.get("kind", ""),
        "name": anomaly.get("name", ""),
        "detail": redact(str(anomaly.get("detail", ""))),
        "first_seen": first_seen,
    }


def run_alerts(report: dict[str, Any], alert_file: Path, *, now: datetime | None = None) -> dict[str, Any]:
    """Compare current anomalies with the active set; record new and resolved alerts.

    Appends one JSON line per change (``action`` is ``fired`` or ``resolved``) to
    ``alert_file`` and emits the same change as an ``alert`` event to the telemetry
    log. Returns ``file``, ``new``, ``resolved``, ``error`` and ``warning``.
    """
    now = now or datetime.now(UTC)
    stamp = now.isoformat()
    alert_file = Path(alert_file)
    result: dict[str, Any] = {
        "file": str(alert_file),
        "new": [],
        "resolved": [],
        "error": None,
        "warning": None,
    }
    current: dict[str, dict[str, Any]] = {}
    for anomaly in report.get("anomalies", []):
        current.setdefault(alert_key(anomaly), anomaly)
    try:
        alert_file.parent.mkdir(parents=True, exist_ok=True)
        lock_path = alert_file.with_name(alert_file.name + ".lock")
        with lock_path.open("a+", encoding="utf-8") as lock_handle:
            lock_exclusive(lock_handle)
            try:
                state_path = state_file(alert_file)
                active, warning = _read_state(state_path)
                result["warning"] = warning
                records: list[dict[str, Any]] = []
                new_active = dict(active)
                for key, anomaly in current.items():
                    if key in active:
                        continue
                    event = _event("fired", key, anomaly, stamp, first_seen=stamp)
                    records.append(event)
                    new_active[key] = {
                        "key": key,
                        "kind": event["kind"],
                        "name": event["name"],
                        "detail": event["detail"],
                        "first_seen": stamp,
                    }
                    result["new"].append(
                        {"key": key, **{name: event[name] for name in ("kind", "name", "detail")}}
                    )
                for key, previous in active.items():
                    if key in current:
                        continue
                    anomaly = {
                        "kind": previous.get("kind", ""),
                        "name": previous.get("name", ""),
                        "detail": previous.get("detail", ""),
                    }
                    event = _event(
                        "resolved", key, anomaly, stamp, first_seen=str(previous.get("first_seen", ""))
                    )
                    records.append(event)
                    new_active.pop(key, None)
                    result["resolved"].append(
                        {"key": key, **{name: event[name] for name in ("kind", "name", "detail")}}
                    )
                if records:
                    with alert_file.open("a", encoding="utf-8") as handle:
                        for record in records:
                            handle.write(json.dumps(record, default=str, sort_keys=True) + "\n")
                    for record in records:
                        emit(
                            "alert",
                            level="warning" if record["action"] == "fired" else "info",
                            message=record["detail"],
                            action=record["action"],
                            key=record["key"],
                            kind=record["kind"],
                            name=record["name"],
                        )
                _write_state(state_path, new_active)
            finally:
                unlock(lock_handle)
    except OSError as exc:
        result["error"] = str(exc)
    return result
