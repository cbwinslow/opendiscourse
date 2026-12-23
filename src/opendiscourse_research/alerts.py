"""Alert hook for command-center anomalies: file, log and optional webhook.

``run_alerts`` compares the current anomaly list with the set already active in a
small state file and appends one JSON line per change to the alert file: ``fired``
when an anomaly first appears and ``resolved`` when it no longer appears. Each change
is also written to the telemetry log as an ``alert`` event. Writes are serialized with
a file lock and the state is replaced atomically, so two checks cannot double-alert.

When a webhook URL is given, changed records are also POSTed as JSON. Delivery is
at-least-once: a failed batch is kept in the state file and retried on the next check.
A file or webhook problem is returned in ``error`` / ``delivery.error`` and never raised
into a monitoring command. The webhook URL itself (often a secret token in its path)
is never stored or logged; only its host is reported.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from .file_lock import lock_exclusive, unlock
from .telemetry import emit, log_file, redact

WEBHOOK_TIMEOUT = 10.0
MAX_PENDING = 500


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


def _read_state(path: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], str | None]:
    """Active anomalies and undelivered webhook records; a missing file is empty."""
    if not path.exists():
        return {}, [], None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        active = loaded.get("active")
        if not isinstance(active, dict):
            raise ValueError("active is not a mapping")
        pending_raw = loaded.get("pending", [])
        if isinstance(pending_raw, list):
            pending = [dict(item) for item in pending_raw if isinstance(item, dict)]
            warning = None
        else:
            pending = []
            warning = "alert state pending queue malformed; discarded"
        return active, pending, warning
    except (OSError, ValueError) as exc:
        return {}, [], f"alert state unreadable ({exc}); treating current anomalies as new"


def _write_state(
    path: Path,
    active: dict[str, dict[str, Any]],
    pending: list[dict[str, Any]],
) -> None:
    """Replace the state file atomically so a crash cannot leave a half-written file."""
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(
        json.dumps({"active": active, "pending": pending}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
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


def webhook_host(url: str) -> str | None:
    """Host of a webhook URL for reporting; the path and query are never kept."""
    try:
        return httpx.URL(url).host or None
    except (httpx.InvalidURL, ValueError):
        return None


def webhook_payload(records: list[dict[str, Any]]) -> dict[str, Any]:
    """JSON body POSTed to the alert webhook: counts plus the redacted records."""
    return {
        "source": "opendiscourse",
        "event": "command-center-alert",
        "fired": sum(1 for item in records if item.get("action") == "fired"),
        "resolved": sum(1 for item in records if item.get("action") == "resolved"),
        "alerts": records,
    }


def _post_webhook(
    url: str, payload: dict[str, Any], *, timeout: float = WEBHOOK_TIMEOUT
) -> tuple[bool, int | None, str | None]:
    """POST one JSON batch; return ``(ok, status, error)`` without exposing the URL."""
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            response = client.post(url, json=payload)
    except httpx.TimeoutException:
        return False, None, "webhook timed out"
    except httpx.HTTPError as exc:
        return False, None, f"webhook request failed ({type(exc).__name__})"
    except (httpx.InvalidURL, ValueError):
        return False, None, "webhook URL is invalid"
    status = response.status_code
    if 200 <= status < 300:
        return True, status, None
    return False, status, f"webhook returned HTTP {status}"


def run_alerts(
    report: dict[str, Any],
    alert_file: Path,
    *,
    now: datetime | None = None,
    webhook_url: str | None = None,
) -> dict[str, Any]:
    """Compare current anomalies with the active set; record and optionally deliver changes.

    Appends one JSON line per change (``action`` is ``fired`` or ``resolved``) to
    ``alert_file`` and emits the same change as an ``alert`` event to the telemetry
    log. With ``webhook_url``, changed records are POSTed as JSON; a failed batch is
    queued in the state file and retried on the next check. Returns ``file``, ``new``,
    ``resolved``, ``error``, ``warning`` and ``delivery``.
    """
    now = now or datetime.now(UTC)
    stamp = now.isoformat()
    alert_file = Path(alert_file)
    webhook_url = (webhook_url or "").strip() or None
    delivery: dict[str, Any] = {
        "url_host": webhook_host(webhook_url) if webhook_url else None,
        "sent": 0,
        "pending": 0,
        "status": None,
        "error": None,
    }
    result: dict[str, Any] = {
        "file": str(alert_file),
        "new": [],
        "resolved": [],
        "error": None,
        "warning": None,
        "delivery": delivery,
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
                active, pending, warning = _read_state(state_path)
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
                pending_queue = pending if webhook_url else []
                to_deliver = [*pending_queue, *records]
                if webhook_url and to_deliver:
                    ok, status, error = _post_webhook(webhook_url, webhook_payload(to_deliver))
                    delivery["status"] = status
                    if ok:
                        delivery["sent"] = len(to_deliver)
                        pending_queue = []
                    else:
                        delivery["error"] = error
                        if len(to_deliver) > MAX_PENDING:
                            delivery["dropped"] = len(to_deliver) - MAX_PENDING
                            pending_queue = to_deliver[-MAX_PENDING:]
                        else:
                            pending_queue = to_deliver
                delivery["pending"] = len(pending_queue)
                _write_state(state_path, new_active, pending_queue)
            finally:
                unlock(lock_handle)
    except OSError as exc:
        result["error"] = str(exc)
    return result
