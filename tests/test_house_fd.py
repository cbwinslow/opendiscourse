"""Unit and DB tests for the U.S. House Clerk Financial Disclosure Connector (Phase 5B)."""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path
from zipfile import ZipFile

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.house_fd import (
    DOCUMENT_TYPE,
    HouseFdConnector,
    build_filing_pdf_url,
    parse_house_fd_xml,
)

SAMPLE_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<FinancialDisclosure>
  <Member>
    <Prefix>Hon.</Prefix>
    <Last>Smith</Last>
    <First>Jane</First>
    <Suffix></Suffix>
    <FilingType>P</FilingType>
    <StateDst>CA12</StateDst>
    <Year>2025</Year>
    <FilingDate>4/15/2025</FilingDate>
    <DocID>20029999</DocID>
  </Member>
  <Member>
    <Prefix></Prefix>
    <Last>Doe</Last>
    <First>John</First>
    <Suffix>Jr.</Suffix>
    <FilingType>O</FilingType>
    <StateDst>TX31</StateDst>
    <Year>2025</Year>
    <FilingDate>5/15/2025</FilingDate>
    <DocID>10079999</DocID>
  </Member>
</FinancialDisclosure>
"""


def _make_fd_zip(xml_bytes: bytes) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w") as zf:
        zf.writestr("2025FD.xml", xml_bytes)
    return buf.getvalue()


class _FakeHouseFdClient:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def archive_url(self, year: int) -> str:
        return f"https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.zip"

    def size(self, year: int) -> int:
        return len(self._payload)

    def download(self, year: int) -> tuple[str, bytes]:
        return self.archive_url(year), self._payload

    def close(self) -> None:
        pass


def test_build_filing_pdf_url() -> None:
    assert build_filing_pdf_url(2025, "20029999", "P").endswith("/ptr-pdfs/2025/20029999.pdf")
    assert build_filing_pdf_url(2025, "10079999", "O").endswith("/financial-pdfs/2025/10079999.pdf")


def test_parse_house_fd_xml() -> None:
    filings = parse_house_fd_xml(SAMPLE_XML, default_year=2025)
    assert len(filings) == 2
    assert filings[0].doc_id == "20029999"
    assert filings[0].filing_type == "P"
    assert filings[0].filing_type_label == "Periodic Transaction Report"
    assert filings[0].state_dst == "CA12"
    assert filings[0].filing_date is not None and filings[0].filing_date.year == 2025
    assert filings[1].filer_name_raw == "John Doe Jr."


@pytest.fixture(scope="module")
def fd_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_house_fd_connector_end_to_end_idempotent_and_never_touches_people(
    fd_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    payload = _make_fd_zip(SAMPLE_XML)

    with connect() as conn:
        people_before = conn.execute("SELECT count(*) AS n FROM core.person").fetchone()["n"]

    c1 = HouseFdConnector(year=2025, client=_FakeHouseFdClient(payload))
    run_connector(c1)
    assert c1.result["filings_parsed"] == 2
    assert c1.result["documents_inserted"] == 2
    assert c1.result["documents_updated"] == 0
    assert c1.result["periodic_transaction_reports"] == 1

    with connect() as conn:
        people_after = conn.execute("SELECT count(*) AS n FROM core.person").fetchone()["n"]
        assert people_after == people_before  # NEVER name-matches or creates people!
        docs = conn.execute(
            "SELECT source_key, canonical_url, metadata->>'filing_type' AS ftype "
            "FROM core.document WHERE document_type = %s ORDER BY source_key",
            (DOCUMENT_TYPE,),
        ).fetchall()
        assert len(docs) == 2
        assert docs[1]["ftype"] == "P"
        assert "/ptr-pdfs/2025/20029999.pdf" in docs[1]["canonical_url"]

    # Rerun is idempotent (0 new inserts, 2 updates).
    c2 = HouseFdConnector(year=2025, client=_FakeHouseFdClient(payload))
    run_connector(c2)
    assert c2.result["documents_inserted"] == 0
    assert c2.result["documents_updated"] == 2
