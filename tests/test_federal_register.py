"""Federal Register documents: each day replaced as a whole, checked against the publisher's count, and resumed where it stopped."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.federal_register import (
    FederalRegisterConnector,
    read_document,
    years_to_read,
)
from opendiscourse_research.providers.federal_register import (
    FIELDS,
    FederalRegisterClient,
)

TODAY = date(2026, 12, 29)


def _item(number: str, day: str, **more: Any) -> dict[str, Any]:
    return {**dict.fromkeys(FIELDS), "document_number": number, "publication_date": day, "type": "Rule", "title": f"Rule {number}", "start_page": 5, "volume": 60, "significant": False,
            "agencies": [{"id": 1, "name": "Test Agency", "raw_name": "TEST"}, {"raw_name": "UNLISTED"}], "cfr_references": [{"title": 8, "part": "106", "chapter": None}],
            "docket_ids": ["D-1"], "regulation_id_numbers": ["1615-AC68"], "regulation_id_number_info": {"1615-AC68": {"title": "Fees"}}, "topics": [], "corrections": [], "effective_on": "", **more}


class _Register:
    """Answers like federalregister.gov, two documents to a page."""

    def __init__(self) -> None:
        self.days = {"1995-01-09": [_item("95-379", "1995-01-09"), _item("95-380", "1995-01-09"), _item("95-381", "1995-01-09")], "1995-01-12": [_item("95-379", "1995-01-12")]}
        self.calls: list[str] = []
        self.broken: set[str] = set()
        self.short: set[str] = set()
        self.extra: dict[str, Any] = {}

    def answer(self, request: httpx.Request) -> httpx.Response:
        path, params = request.url.path.removeprefix("/api/v1/"), request.url.params
        if path == "documents/facets/daily":
            return httpx.Response(200, json={"1995-01-08": {"count": 0}, **{day: {"count": len(items)} for day, items in self.days.items()}})
        if path == "agencies.json":
            return httpx.Response(200, json=[{"id": 1, "name": "Test Agency", "short_name": "", "slug": "test", "parent_id": None, "description": "d", "agency_url": ""}])
        if path != "documents.json":
            return httpx.Response(200, json={**dict.fromkeys(FIELDS), "page_views": {"count": 1}, **self.extra})
        day, page = params["conditions[publication_date][is]"], int(params.get("page", 1))
        self.calls.append(f"{day}/{page}")
        if day in self.broken:
            return httpx.Response(500)
        items = self.days.get(day, [])
        return httpx.Response(200, json={"count": len(items) + (day in self.short), "total_pages": (len(items) + 1) // 2, "results": items[2 * page - 2 : 2 * page]})

    def load(self, **options: Any) -> dict[str, Any]:
        client = FederalRegisterClient(httpx.Client(transport=httpx.MockTransport(self.answer)), pace_seconds=0)
        connector = FederalRegisterConnector(1995, client=client, today=TODAY, **options)
        run_connector(connector)
        return connector.result


@pytest.fixture
def register(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Register]:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    with cloned_database():
        sync_inventory()
        yield _Register()


def _query(statement: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(statement).fetchall()]


def test_a_document_keeps_its_agencies_and_regulations_and_blank_text_is_empty() -> None:
    row, agencies, parts = read_document(_item("95-379", "1995-01-09"))
    assert (row["effective_on"], row["document_type"], row["regulation_ids"], row["significant"]) == (None, "Rule", ["1615-AC68"], False)
    assert [(a["agency_id"], a["raw_name"]) for a in agencies] == [(1, "TEST"), (None, "UNLISTED")]
    assert parts == [{"cfr_title": 8, "cfr_part": "106", "cfr_chapter": None}]


@pytest.mark.parametrize("year", [1993, 2027])
def test_a_year_without_documents_is_refused(year: int) -> None:
    with pytest.raises(ValueError, match="1994"):
        FederalRegisterConnector(year, today=TODAY)


def test_january_also_reads_the_year_before() -> None:
    assert years_to_read([2027], date(2027, 1, 5)) == [2027, 2026]
    assert years_to_read([2027], date(2027, 6, 1)) == [2027]
    assert years_to_read([1995], date(2027, 1, 5)) == [1995]


@pytest.mark.db
def test_every_page_is_read_and_a_number_used_on_two_days_is_two_documents(register: _Register) -> None:
    result = register.load()
    assert (result["published"], result["stored"], result["complete"], result["unknown_fields"]) == (4, 4, True, [])
    assert _query("SELECT count(*) FROM core.federal_register_document WHERE document_number = '95-379'") == [(2,)]
    assert _query("SELECT (SELECT count(*) FROM core.federal_register_document_agency) AS a, (SELECT count(*) FROM core.federal_register_document_cfr) AS c, (SELECT short_name FROM core.federal_register_agency) AS s") == [(8, 4, None)]
    [(path,)] = _query("SELECT local_path FROM ingest.artifact WHERE artifact_key = 'documents/1995-01-09'")
    assert Path(path).is_file()


@pytest.mark.db
def test_a_second_run_asks_for_nothing_and_a_broken_day_is_reported_and_resumed(register: _Register) -> None:
    register.broken = {"1995-01-12"}
    first = register.load()
    assert (first["complete"], first["stored"], len(first["failed"])) == (False, 3, 1)
    register.broken, register.calls = set(), []
    assert register.load()["complete"] and register.calls == ["1995-01-12/1"]
    register.calls = []
    assert register.load()["days_read"] == 0 and register.calls == []


@pytest.mark.db
def test_reading_again_replaces_a_corrected_document_and_leaves_unchanged_days(register: _Register) -> None:
    register.load()
    register.days["1995-01-12"] = [_item("95-379", "1995-01-12", title="Corrected", agencies=[])]
    result = register.load(again=True)
    assert (result["days_read"], result["days_unchanged"], result["saved"]) == (2, 1, 1)
    assert _query("SELECT title FROM core.federal_register_document WHERE publication_date = '1995-01-12'") == [("Corrected",)]
    assert _query("SELECT count(*) FROM core.federal_register_document_agency WHERE publication_date = '1995-01-12'") == [(0,)]


@pytest.mark.db
def test_a_short_reply_is_not_stored_and_a_new_field_is_reported(register: _Register) -> None:
    register.short, register.extra = {"1995-01-12"}, {"new_field": 1}
    register.days["1995-01-13"] = [_item("95-400", "1995-01-13")]
    result = register.load()
    assert (result["complete"], result["stored"], result["unknown_fields"]) == (False, 4, ["new_field"])
    assert json.dumps(result["failed"]).count("1 documents received, 2 stated") == 1
    assert _query("SELECT status FROM ingest.run ORDER BY started_at DESC LIMIT 1") == [("partial",)]
