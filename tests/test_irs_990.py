"""Unit and DB tests for the IRS Form 990 Nonprofits / NGOs Connector (Phase 7B)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.irs_990 import (
    DOCUMENT_TYPE,
    Irs990Connector,
    normalize_ein,
    parse_irs_990_csv,
)

SAMPLE_CSV = (
    "RETURN_ID,FILING_TYPE,EIN,TAX_PERIOD,SUB_DATE,TAXPAYER_NAME,RETURN_TYPE,DLN,OBJECT_ID,XML_BATCH_ID\n"
    ",EFILE,934400793,202412,2025,PIVOTAL PHILANTHROPIES MOMENTUM FOUNDATION,990PF,93491356005095,202543569349100509,2025_TEOS_XML_12A\n"
    ",EFILE,581524250,202506,2025,GEORGIA GREEN INDUSTRY ASSOCIATION INC,990,93493257001625,202522579349300162,2025_TEOS_XML_09A\n"
).encode("utf-8")


class _FakeIrs990Client:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def index_url(self, year: int) -> str:
        return f"https://apps.irs.gov/pub/epostcard/990/xml/{year}/index_{year}.csv"

    def estimate_bytes(self, limit: int | None) -> int:
        if limit is None:
            return len(self._payload)
        return max(1, limit + 1) * 256

    def remote_size(self, year: int) -> int:
        return len(self._payload)

    def fetch_index_slice(self, *, year: int, limit: int = 500) -> tuple[str, bytes]:
        return self.index_url(year), self._payload

    def fetch_index_full(self, *, year: int) -> tuple[str, bytes]:
        return self.index_url(year), self._payload

    def close(self) -> None:
        pass


def test_normalize_ein() -> None:
    assert normalize_ein("93-4400793") == "934400793"
    assert normalize_ein("581524250") == "581524250"
    with pytest.raises(ValueError, match="invalid 9-digit EIN"):
        normalize_ein("12345")


def test_parse_irs_990_csv() -> None:
    rows = parse_irs_990_csv(SAMPLE_CSV, year=2025)
    assert len(rows) == 2
    assert rows[0].ein == "934400793"
    assert rows[0].return_type == "990PF"
    assert rows[1].object_id == "202522579349300162"


@pytest.fixture(scope="module")
def irs_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_irs_990_connector_end_to_end_and_idempotent(
    irs_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))

    c1 = Irs990Connector(year=2025, limit=2, client=_FakeIrs990Client(SAMPLE_CSV))
    run_connector(c1)
    assert c1.result["rows_parsed"] == 2
    assert c1.result["organizations_created"] == 2
    assert c1.result["documents_inserted"] == 2

    with connect() as conn:
        eins = {
            r["external_id"]
            for r in conn.execute(
                "SELECT external_id FROM core.organization_identifier WHERE namespace = 'ein'"
            ).fetchall()
        }
        assert {"934400793", "581524250"}.issubset(eins)
        assert (
            conn.execute(
                "SELECT count(*) AS n FROM core.document WHERE document_type = %s",
                (DOCUMENT_TYPE,),
            ).fetchone()["n"]
            == 2
        )

    # Second run is 100% idempotent.
    c2 = Irs990Connector(year=2025, limit=2, client=_FakeIrs990Client(SAMPLE_CSV))
    run_connector(c2)
    assert c2.result["organizations_created"] == 0
    assert c2.result["documents_inserted"] == 0
    assert c2.result["documents_updated"] == 2

    # Full-year COPY mode (--all-rows) handles duplicate OBJECT_IDs cleanly.
    dup_csv = SAMPLE_CSV + (
        ",EFILE,934400793,202412,2025,PIVOTAL PHILANTHROPIES MOMENTUM FOUNDATION,990PF,"
        "93491356005095,202543569349100509,2025_TEOS_XML_12A\n"
    ).encode("utf-8")
    c3 = Irs990Connector(year=2025, all_rows=True, client=_FakeIrs990Client(dup_csv))
    run_connector(c3)
    assert c3.result["all_rows"] is True
    assert c3.result["rows_parsed"] == 3
    assert c3.result["organizations_created"] == 0
    assert c3.result["documents_inserted"] == 0
    assert c3.result["documents_updated"] == 2
