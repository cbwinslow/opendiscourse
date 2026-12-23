"""Spans: nesting, error marking, the memory bound and the database round trip."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from db_cluster import cloned_database

from opendiscourse_research import spans
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.base import IngestionRun
from opendiscourse_research.runs_cli import render_tree


@pytest.fixture(autouse=True)
def _fresh():
    spans.reset()
    yield
    spans.reset()


def test_spans_nest_and_record_order():
    with spans.span("run", "outer"):
        with spans.span("http", "inner"):
            pass
        spans.record("http", "measured", 1.5, http_status=200)
    got = {s.name: s for s in spans.collected()}
    assert got["outer"].parent_seq is None
    assert got["inner"].parent_seq == got["outer"].seq
    assert got["measured"].parent_seq == got["outer"].seq and got["measured"].seconds == 1.5


def test_exception_marks_error_and_propagates():
    with pytest.raises(ValueError), spans.span("run", "boom"):
        raise ValueError("x")
    assert spans.collected()[0].status == "error"


def test_traced_times_a_function_keeps_its_name_and_records_why_it_failed():
    @spans.traced("parse")
    def read_file(ok):
        """Docs stay."""
        if not ok:
            raise ValueError("bad row 7")
        return "done"

    assert read_file(True) == "done" and read_file.__doc__ == "Docs stay."
    with pytest.raises(ValueError):
        read_file(False)
    good, bad = spans.collected()
    assert (good.kind, good.status) == ("parse", "ok") and good.name.endswith("read_file")
    assert bad.status == "error" and bad.fields["error"] == "ValueError: bad row 7"


def test_secrets_in_names_and_fields_are_masked():
    with spans.span("http", "GET host", api_key="SECRETVALUE1234567890"):
        pass
    assert "SECRETVALUE1234567890" not in str(spans.collected()[0].fields)


def test_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(spans, "MAX_SPANS", 3)
    for i in range(5):
        spans.record("http", f"call {i}", 0.1)
    assert len(spans.collected()) == 3 and spans.dropped() == 2


def test_render_tree_indents_children():
    command = {"command": "sync-votes", "exit_code": 0, "seconds": 2.0, "command_id": "abc", "error": None}
    items = [
        {"seq": 1, "parent_seq": None, "kind": "run", "name": "votes", "seconds": 2.0, "status": "ok"},
        {"seq": 2, "parent_seq": 1, "kind": "http", "name": "GET x", "seconds": 0.5, "status": "error"},
    ]
    text = render_tree(command, items)
    assert "\n  run: votes" in text and "\n    http: GET x  0.5s  [error]" in text


@pytest.mark.db
class TestStored:
    @staticmethod
    @pytest.fixture(scope="class")
    def database():
        with cloned_database():
            sync_inventory()
            yield

    @staticmethod
    def _command(command_id: str) -> dict:
        now = datetime.now(UTC)
        return {"command_id": command_id, "command": "t", "argv": ["t"], "started_at": now,
                "finished_at": now, "seconds": 0.3, "exit_code": 0, "error": None, "os": "x", "python": "3"}

    def test_flush_stores_command_and_spans_and_cascades(self, database) -> None:
        command_id = uuid.uuid4().hex[:12]
        with spans.span("run", "dataset (full)"):
            spans.record("http", "GET host", 0.2)
        assert spans.flush(self._command(command_id))
        with connect() as conn:
            assert conn.execute("SELECT count(*) AS n FROM ingest.span WHERE command_id=%s", (command_id,)).fetchone()["n"] == 2
            conn.execute("DELETE FROM ingest.command_run WHERE command_id=%s", (command_id,))
            assert conn.execute("SELECT count(*) AS n FROM ingest.span WHERE command_id=%s", (command_id,)).fetchone()["n"] == 0

    def test_ingestion_run_becomes_a_span_with_its_run_id(self, database) -> None:
        command_id = uuid.uuid4().hex[:12]
        with IngestionRun("bls.cpi", {"span_test": "true"}) as run:
            pass
        assert spans.flush(self._command(command_id))
        with connect() as conn:
            row = conn.execute(
                "SELECT kind, status, run_id FROM ingest.span WHERE command_id=%s", (command_id,)
            ).fetchone()
            conn.execute("DELETE FROM ingest.command_run WHERE command_id=%s", (command_id,))
        assert row["kind"] == "run" and row["status"] == "ok" and str(row["run_id"]) == str(run.run_id)

    def test_flush_never_raises_when_the_database_is_unreachable(self, monkeypatch) -> None:
        monkeypatch.setattr("opendiscourse_research.db.connect", lambda: (_ for _ in ()).throw(OSError("down")))
        assert spans.flush(self._command("zzz")) is False
