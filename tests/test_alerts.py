"""Command-center alert hook: deduplicated fired/resolved records in a file and the log."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from opendiscourse_research import alerts

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def _stale(dataset: str, detail: str = "old") -> dict:
    return {"kind": "stale", "name": dataset, "detail": detail}


def _report(*anomalies: dict) -> dict:
    return {"window_days": 30, "generated_at": NOW.isoformat(), "anomalies": list(anomalies)}


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture(autouse=True)
def _log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENDISCOURSE_LOG_DIR", str(tmp_path / "logs"))


def test_alert_key_is_stable_and_per_run_for_transient_kinds() -> None:
    assert alerts.alert_key(_stale("d", "first")) == alerts.alert_key(_stale("d", "second")) == "stale:d"
    fail_a = {"kind": "repeated_failure", "name": "sync-x"}
    fail_b = {"kind": "repeated_failure", "name": "sync-y"}
    assert alerts.alert_key(fail_a) == "repeated_failure:sync-x"
    assert alerts.alert_key(fail_b) != alerts.alert_key(fail_a)
    assert alerts.alert_key({"kind": "slow", "name": "c", "command_id": "one"}) != alerts.alert_key(
        {"kind": "slow", "name": "c", "command_id": "two"}
    )
    assert alerts.alert_key({"kind": "stuck_run", "run_id": "r1"}) == "stuck_run:r1"
    assert alerts.alert_key({"kind": "crashed_command", "name": "x", "command_id": "c9"}) == "crashed_command:c9"
    assert alerts.alert_key({"kind": "unknown_kind", "name": "thing"}) == "unknown_kind:thing"


def test_first_check_fires_and_second_check_is_silent(tmp_path: Path) -> None:
    path = tmp_path / "alerts.jsonl"
    first = alerts.run_alerts(_report(_stale("a"), _stale("b")), path, now=NOW)
    assert [item["name"] for item in first["new"]] == ["a", "b"]
    assert first["resolved"] == [] and first["error"] is None
    records = _lines(path)
    assert [r["action"] for r in records] == ["fired", "fired"]
    assert all(r["first_seen"] == NOW.isoformat() for r in records)

    second = alerts.run_alerts(_report(_stale("a"), _stale("b")), path, now=NOW)
    assert second["new"] == [] and second["resolved"] == []
    assert len(_lines(path)) == 2  # no duplicate lines


def test_resolved_anomaly_is_recorded_and_reappearance_fires_again(tmp_path: Path) -> None:
    path = tmp_path / "alerts.jsonl"
    alerts.run_alerts(_report(_stale("a"), _stale("b")), path, now=NOW)
    later = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    changed = alerts.run_alerts(_report(_stale("a")), path, now=later)
    assert [item["name"] for item in changed["resolved"]] == ["b"]
    assert changed["new"] == []
    records = _lines(path)
    assert records[-1]["action"] == "resolved" and records[-1]["key"] == "stale:b"
    assert records[-1]["first_seen"] == NOW.isoformat() and records[-1]["at"] == later.isoformat()

    again = alerts.run_alerts(_report(_stale("a"), _stale("b")), path, now=later)
    assert [item["name"] for item in again["new"]] == ["b"]
    assert _lines(path)[-1]["action"] == "fired"


def test_changes_are_also_written_to_the_telemetry_log(tmp_path: Path) -> None:
    path = tmp_path / "alerts.jsonl"
    alerts.run_alerts(_report(_stale("a")), path, now=NOW)
    alerts.run_alerts(_report(), path, now=NOW)
    log = Path(__import__("os").environ["OPENDISCOURSE_LOG_DIR"]) / "opendiscourse.jsonl"
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [e["event"] for e in events] == ["alert", "alert"]
    assert [e["fields"]["action"] for e in events] == ["fired", "resolved"]
    assert events[0]["level"] == "warning" and events[1]["level"] == "info"


def test_corrupt_state_is_reported_and_treated_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "alerts.jsonl"
    alerts.state_file(path).write_text("{not json", encoding="utf-8")
    result = alerts.run_alerts(_report(_stale("a")), path, now=NOW)
    assert result["error"] is None and "unreadable" in (result["warning"] or "")
    assert [item["name"] for item in result["new"]] == ["a"]
    assert json.loads(alerts.state_file(path).read_text(encoding="utf-8"))["active"]["stale:a"]


def test_unwritable_alert_path_returns_error_without_raising(tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("file", encoding="utf-8")
    result = alerts.run_alerts(_report(_stale("a")), blocker / "alerts.jsonl", now=NOW)
    assert result["error"] and result["new"] == []


def test_detail_is_redacted_in_the_alert_file(tmp_path: Path) -> None:
    path = tmp_path / "alerts.jsonl"
    alerts.run_alerts(_report(_stale("a", "GET https://x.test/?api_key=topsecret")), path, now=NOW)
    line = path.read_text(encoding="utf-8")
    assert "topsecret" not in line and "api_key=[redacted]" in line


def test_default_alert_file_sits_beside_the_log(tmp_path: Path) -> None:
    assert alerts.default_alert_file() == tmp_path / "logs" / "alerts.jsonl"


WEBHOOK = "https://hooks.example.test/secret-path-token"


@respx.mock
def test_webhook_delivers_changed_records_and_reports_host_only(tmp_path: Path) -> None:
    route = respx.post(WEBHOOK).mock(return_value=httpx.Response(204))
    path = tmp_path / "alerts.jsonl"
    result = alerts.run_alerts(_report(_stale("a")), path, now=NOW, webhook_url=WEBHOOK)
    assert route.called
    body = json.loads(route.calls[0].request.content)
    assert body["source"] == "opendiscourse" and body["event"] == "command-center-alert"
    assert body["fired"] == 1 and body["resolved"] == 0
    assert body["alerts"][0]["key"] == "stale:a" and body["alerts"][0]["action"] == "fired"
    assert result["delivery"] == {
        "url_host": "hooks.example.test",
        "sent": 1,
        "pending": 0,
        "status": 204,
        "error": None,
    }
    assert "secret-path-token" not in json.dumps(result, default=str)
    log = Path(__import__("os").environ["OPENDISCOURSE_LOG_DIR"]) / "opendiscourse.jsonl"
    assert "secret-path-token" not in log.read_text(encoding="utf-8")


@respx.mock
def test_webhook_not_called_when_nothing_changed(tmp_path: Path) -> None:
    route = respx.post(WEBHOOK).mock(return_value=httpx.Response(200))
    path = tmp_path / "alerts.jsonl"
    alerts.run_alerts(_report(_stale("a")), path, now=NOW, webhook_url=WEBHOOK)
    second = alerts.run_alerts(_report(_stale("a")), path, now=NOW, webhook_url=WEBHOOK)
    assert route.call_count == 1
    assert second["delivery"]["sent"] == 0 and second["delivery"]["error"] is None


@respx.mock
def test_resolved_change_is_delivered(tmp_path: Path) -> None:
    route = respx.post(WEBHOOK).mock(return_value=httpx.Response(200))
    path = tmp_path / "alerts.jsonl"
    alerts.run_alerts(_report(_stale("a")), path, now=NOW, webhook_url=WEBHOOK)
    alerts.run_alerts(_report(), path, now=NOW, webhook_url=WEBHOOK)
    body = json.loads(route.calls[1].request.content)
    assert body["fired"] == 0 and body["resolved"] == 1
    assert body["alerts"][0]["action"] == "resolved" and body["alerts"][0]["key"] == "stale:a"


@respx.mock
def test_failed_webhook_is_queued_and_retried_next_run(tmp_path: Path) -> None:
    route = respx.post(WEBHOOK).mock(side_effect=[httpx.Response(500), httpx.Response(200)])
    path = tmp_path / "alerts.jsonl"
    first = alerts.run_alerts(_report(_stale("a")), path, now=NOW, webhook_url=WEBHOOK)
    assert first["error"] is None
    assert first["delivery"]["error"] == "webhook returned HTTP 500"
    assert first["delivery"]["status"] == 500
    assert first["delivery"]["sent"] == 0 and first["delivery"]["pending"] == 1
    state = json.loads(alerts.state_file(path).read_text(encoding="utf-8"))
    assert state["active"]["stale:a"] and state["pending"][0]["key"] == "stale:a"

    second = alerts.run_alerts(_report(_stale("a")), path, now=NOW, webhook_url=WEBHOOK)
    assert second["new"] == [] and second["resolved"] == []
    assert second["delivery"]["error"] is None and second["delivery"]["sent"] == 1
    assert second["delivery"]["pending"] == 0
    body = json.loads(route.calls[1].request.content)
    assert body["alerts"][0]["key"] == "stale:a" and body["alerts"][0]["action"] == "fired"
    state = json.loads(alerts.state_file(path).read_text(encoding="utf-8"))
    assert state["pending"] == []

    third = alerts.run_alerts(_report(_stale("a")), path, now=NOW, webhook_url=WEBHOOK)
    assert route.call_count == 2 and third["delivery"]["sent"] == 0


@respx.mock
def test_webhook_transport_error_is_reported_without_the_url(tmp_path: Path) -> None:
    respx.post(WEBHOOK).mock(side_effect=httpx.ConnectError("secret-path-token refused"))
    path = tmp_path / "alerts.jsonl"
    result = alerts.run_alerts(_report(_stale("a")), path, now=NOW, webhook_url=WEBHOOK)
    assert result["delivery"]["error"] == "webhook request failed (ConnectError)"
    assert result["delivery"]["pending"] == 1
    assert "secret-path-token" not in json.dumps(result, default=str)


@respx.mock
def test_failed_webhook_queue_is_capped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(alerts, "MAX_PENDING", 1)
    route = respx.post(WEBHOOK).mock(return_value=httpx.Response(503))
    path = tmp_path / "alerts.jsonl"
    result = alerts.run_alerts(
        _report(_stale("a"), _stale("b")), path, now=NOW, webhook_url=WEBHOOK
    )
    assert route.call_count == 1
    assert result["delivery"]["pending"] == 1 and result["delivery"]["dropped"] == 1
    state = json.loads(alerts.state_file(path).read_text(encoding="utf-8"))
    assert [item["key"] for item in state["pending"]] == ["stale:b"]
