"""Older bills get their law from the kept Congress.gov record, never from the action text."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.bill_law_backfill import backfill_laws
from opendiscourse_research.ingestion.congress_bills import assemble_bill, bill_laws

LAW = [{"number": "107-265", "type": "Public Law"}]


def test_the_loader_reads_the_laws_field() -> None:
    detail = {"bill": {"congress": 107, "type": "HR", "number": "3739", "title": "T", "laws": LAW}}
    assert assemble_bill(detail=json.dumps(detail).encode())["laws"] == [
        {"law_type": "Public Law", "law_number": "107-265", "source_ordinal": 1, "source_member": "detail"}
    ]
    assert bill_laws({"laws": None}) == [] and bill_laws({}) == []


class _Conn:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows, self.saved, self.committed = rows, [], False

    def execute(self, statement: str, params: dict[str, Any]) -> _Conn:
        if statement.lstrip().startswith("INSERT"):
            self.saved.append(params)
        return self

    def fetchall(self) -> list[dict[str, Any]]:
        return self.rows

    def commit(self) -> None:
        self.committed = True


def test_laws_are_saved_and_gaps_are_reported(tmp_path: Path) -> None:
    named, silent = tmp_path / "a.json", tmp_path / "b.json"
    named.write_text(json.dumps({"bill": {"laws": LAW}}))
    silent.write_text(json.dumps({"bill": {"latestAction": {"text": "Became Public Law No: 107-1."}}}))
    rows = [{"bill_id": n, "congress": "107", "artifact_id": f"f{n}", "local_path": path} for n, path in ((1, str(named)), (2, str(silent)), (3, None))]
    conn = _Conn(rows)
    result = backfill_laws(conn)  # type: ignore[arg-type]
    assert [(p["bill_id"], p["law_number"], p["source_artifact_id"]) for p in conn.saved] == [(1, "107-265", "f1")]
    assert result["record_names_no_law"] == {"107": 1} and len(result["unreadable"]) == 1 and conn.committed


@pytest.mark.db
def test_a_bill_with_actions_after_the_law_is_found() -> None:
    """The last action of H.R. 2014 of the 105th Congress came after it became Public Law 105-34."""
    with cloned_database():
        sync_inventory()
        _load_one_bill_with_later_actions()


def _load_one_bill_with_later_actions() -> None:
    with connect() as conn:
        file = conn.execute("INSERT INTO ingest.artifact (dataset_id, remote_url, local_path, artifact_key, status) "
                            "VALUES ('congress.congress_gov_bills', 'https://example.gov', '/kept', 'actions', 'downloaded') RETURNING artifact_id").fetchone()["artifact_id"]
        for number, action in (("2014", "Became Public Law No: 105-34."), ("9", "Referred to a committee.")):
            row = conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, latest_action, metadata) "
                               "VALUES ('us', '105', 'hr', %s, 'Disapproval bills introduced.', '{\"source\": \"congress.congress_gov_bills\"}') RETURNING bill_id", (number,)).fetchone()
            conn.execute("INSERT INTO core.bill_action (bill_id, description, source_artifact_id, source_member, source_ordinal) VALUES (%s, %s, %s, 'actions', 1)", (row["bill_id"], action, file))
        assert len(backfill_laws(conn)["unreadable"]) == 1  # selected, and without a kept record here
