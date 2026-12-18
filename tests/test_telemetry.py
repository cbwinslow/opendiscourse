"""Telemetry: secrets are redacted, the log file is written, HTTP calls are timed, and
telemetry failures never break a load. DB cases cover run events and the run report."""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research import telemetry
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.base import IngestionRun
from opendiscourse_research.run_report import build_report, render_text, run_timeline

KEY = "sk-test-SECRETVALUE123456"


@pytest.fixture(autouse=True)
def _log_dir(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENDISCOURSE_LOG_DIR", str(tmp_path / "logs"))


def test_redact_masks_tokens_and_query_keys() -> None:
    text = f"GET https://x.test/a?api_key={KEY}&q=1 Authorization: Token {KEY}"
    out = telemetry.redact(text)
    assert KEY not in out
    assert "q=1" in out


def test_redact_fields_masks_sensitive_names_recursively() -> None:
    out = telemetry.redact_fields({"api_key": KEY, "nested": {"token": KEY, "ok": "fine"}, "n": 3})
    assert out == {"api_key": "[redacted]", "nested": {"token": "[redacted]", "ok": "fine"}, "n": 3}


def test_redact_url_drops_query() -> None:
    assert telemetry.redact_url(f"https://x.test/a/b?key={KEY}") == "https://x.test/a/b"


def test_emit_writes_json_line_without_secrets(tmp_path) -> None:
    telemetry.emit("thing", message=f"token={KEY}", api_key=KEY, count=2)
    line = telemetry.log_file().read_text().splitlines()[-1]
    record = json.loads(line)
    assert record["event"] == "thing"
    assert record["fields"]["count"] == 2
    assert KEY not in line


def test_emit_survives_unwritable_log_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENDISCOURSE_LOG_DIR", "/proc/forbidden/logs")
    assert telemetry.emit("still_ok")["event"] == "still_ok"


def test_instrument_records_status_and_hides_query() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(503, content=b"no"))
    client = telemetry.instrument(httpx.Client(transport=transport))
    assert telemetry.instrument(client) is client
    client.get(f"https://x.test/data?api_key={KEY}")
    records = [json.loads(line) for line in telemetry.log_file().read_text().splitlines()]
    call = next(r for r in records if r["event"] == "http_call")
    assert call["fields"]["status"] == 503
    assert call["level"] == "warning"
    assert call["fields"]["url"] == "https://x.test/data"
    assert KEY not in telemetry.log_file().read_text()


@pytest.mark.db
class TestRunEvents:
    @staticmethod
    @pytest.fixture(scope="class")
    def database() -> Iterator[None]:
        with cloned_database():
            sync_inventory()
            yield

    def test_run_records_events_and_redacts_failure(self, database: None) -> None:
        run = IngestionRun("bls.cpi", {"telemetry_test": "true", "api_key": KEY})
        with pytest.raises(RuntimeError), run:
            raise RuntimeError(f"upstream said api_key={KEY}")
        with connect() as conn:
            events = run_timeline(conn, str(run.run_id))
            row = conn.execute(
                "SELECT status, error_message FROM ingest.run WHERE run_id = %s", (run.run_id,)
            ).fetchone()
        assert [e["event"] for e in events] == ["run_started", "run_failed"]
        assert row["status"] == "failed"
        assert KEY not in json.dumps(events, default=str)
        assert KEY not in row["error_message"]

    def test_success_run_and_report(self, database: None) -> None:
        with IngestionRun("bls.cpi", {"telemetry_test": "true"}) as run:
            run.record_count = 5
        with connect() as conn:
            events = run_timeline(conn, str(run.run_id))
            report = build_report(conn, days=1)
        assert [e["event"] for e in events] == ["run_started", "run_finished"]
        assert any(d["dataset_id"] == "bls.cpi" and d["failed"] >= 1 for d in report["datasets"])
        assert "bls.cpi" in render_text(report)
