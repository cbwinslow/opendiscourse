"""Unit and DB tests for the U.S. Senate LDA Federal Lobbying Connector (Phase 7A)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.senate_lda import (
    DOCUMENT_TYPE,
    SenateLdaConnector,
    parse_lda_filings,
)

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
