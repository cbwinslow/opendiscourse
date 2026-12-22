"""Unit and DB tests for the U.S. Senate LDA Federal Lobbying Connector (Phase 7A)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion import senate_lda
from opendiscourse_research.ingestion.senate_lda import (
    DOCUMENT_TYPE,
    SenateLdaConnector,
    backfill_year,
    chunk_name,
    parse_lda_filings,
)

from opendiscourse_research.providers import senate_lda as provider

SAMPLE_FILINGS = [
    {
        "filing_uuid": "4f33e46d-4018-4899-8926-c03bb9977ae2",
        "filing_year": 2025,
        "filing_period": "first_quarter",
        "filing_type": "Q1",
        "dt_posted": "2025-04-15T12:00:00-04:00",
        "filing_document_url": "https://lda.gov/filings/public/filing/4f33e46d/print/",
        "income": "120000.00",
        "expenses": None,
        "registrant": {"id": 401109030, "name": "COVENANT GOVERNMENT AFFAIRS, LLC", "state": "FL"},
        "client": {"id": 63333, "name": "FUSE INTEGRATION, INC.", "state": "CA"},
        "lobbying_activities": [
            {"general_issue_code": "DEF", "description": "NDAA H.R. 1234 communications"}
        ],
    }
]
SAMPLE_BYTES = json.dumps(SAMPLE_FILINGS).encode("utf-8")


class _FakeLdaClient:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def build_url(self, *, year: int, page: int = 1, page_size: int = 25) -> str:
        return f"https://lda.gov/api/v1/filings/?filing_year={year}&page={page}&page_size={page_size}"

    def estimate_bytes(self, limit: int) -> int:
        return max(1, limit) * 6144

    def fetch_filings(self, *, year: int, limit: int = 100) -> tuple[str, bytes]:
        return self.build_url(year=year), self._payload

    def close(self) -> None:
        pass


def test_parse_lda_filings() -> None:
    recs = parse_lda_filings(SAMPLE_BYTES)
    assert len(recs) == 1
    assert recs[0].filing_uuid == "4f33e46d-4018-4899-8926-c03bb9977ae2"
    assert recs[0].income == 120000.0
    assert recs[0].registrant_id == "401109030"
    assert recs[0].client_id == "63333"
    assert recs[0].issue_codes == ("DEF",)


@pytest.fixture(scope="module")
def lda_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_senate_lda_connector_end_to_end_idempotent_and_zero_person_mutation(
    lda_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))

    with connect() as conn:
        people_before = conn.execute("SELECT count(*) AS n FROM core.person").fetchone()["n"]

    c1 = SenateLdaConnector(year=2025, limit=1, client=_FakeLdaClient(SAMPLE_BYTES))
    run_connector(c1)
    assert c1.result["filings_parsed"] == 1
    assert c1.result["organizations_created"] == 2
    assert c1.result["documents_inserted"] == 1
    assert c1.result["documents_updated"] == 0

    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM core.person").fetchone()["n"] == people_before
        doc = conn.execute(
            "SELECT source_key, metadata->>'registrant_organization_id' AS reg_id, "
            "metadata->>'client_organization_id' AS cli_id "
            "FROM core.document WHERE document_type = %s",
            (DOCUMENT_TYPE,),
        ).fetchone()
        assert doc["reg_id"] is not None and doc["cli_id"] is not None

    # Rerun is 100% idempotent (0 new orgs, 0 new docs).
    c2 = SenateLdaConnector(year=2025, limit=1, client=_FakeLdaClient(SAMPLE_BYTES))
    run_connector(c2)
    assert c2.result["organizations_created"] == 0
    assert c2.result["documents_inserted"] == 0
    assert c2.result["documents_updated"] == 1


def _year_api(count: int, calls: list[int]) -> httpx.Client:
    """An HTTP client answering like lda.gov for a year holding ``count`` filings."""

    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        assert request.url.params["ordering"] == "dt_posted"
        calls.append(page)
        ids = range((page - 1) * 25, min(page * 25, count))
        results = [{**SAMPLE_FILINGS[0], "filing_uuid": f"u{i}", "filing_year": 2001} for i in ids]
        return httpx.Response(200, json={"count": count, "next": "x" if page * 25 < count else None, "results": results})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_partly_filled_block_is_not_complete() -> None:
    client = provider.SenateLdaClient(client=_year_api(60, []))
    assert client.fetch_pages(year=2001, first_page=1, pages=2).complete is True
    last = client.fetch_pages(year=2001, first_page=3, pages=2)
    assert (last.total, last.last_page, last.complete, len(json.loads(last.payload))) == (60, 3, False, 10)
    assert client.fetch_pages(year=2001, first_page=3, pages=1).complete is False


def test_rate_limit_and_dropped_connection_are_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr(provider.time, "sleep", waits.append)
    answers = iter([httpx.Response(429, headers={"retry-after": "40"}), httpx.ConnectError("reset"), httpx.Response(200, json={"count": 0, "results": []})])

    def handler(request: httpx.Request) -> httpx.Response:
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client = provider.SenateLdaClient(client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert client.fetch_pages(year=2001, first_page=1, pages=1).total == 0
    assert waits == [41.0, 4.0]


@pytest.mark.db
def test_year_backfill_resumes_and_picks_up_new_filings(lda_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(senate_lda, "CHUNK_PAGES", 2)
    calls: list[int] = []
    first = backfill_year(2001, client=provider.SenateLdaClient(client=_year_api(110, calls)), retain_dir=tmp_path)
    assert (first["publisher_count"], first["held"], first["missing"], first["blocks_skipped"]) == (110, 110, 0, 0)
    assert calls == [1, 2, 3, 4, 5]

    calls.clear()  # ten filings were posted since: only the open block is read again
    second = backfill_year(2001, client=provider.SenateLdaClient(client=_year_api(120, calls)), retain_dir=tmp_path)
    assert (second["held"], second["missing"], second["blocks_skipped"]) == (120, 0, 2)
    assert calls == [1, 5]
    with connect() as conn:
        members = conn.execute("SELECT DISTINCT source_member FROM core.document WHERE metadata->>'filing_uuid' = 'u119'").fetchall()
    assert [m["source_member"] for m in members] == [f"lda-{chunk_name(2001, 5)}.json"]
