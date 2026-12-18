"""Unit and DB tests for the USAspending.gov Federal Awards Connector (Phase 7C)."""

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
from opendiscourse_research.ingestion.usaspending import (
    DOCUMENT_TYPE,
    UsaspendingConnector,
    build_congressional_district_geoid,
    parse_usaspending_awards,
)

SAMPLE_BUNDLE = {
    "source": "usaspending.awards",
    "fiscal_year": 2025,
    "awards": [
        {
            "award_group": "contracts",
            "search": {
                "Award ID": "W31P4Q15A0024",
                "Recipient Name": "ACME FEDERAL SERVICES LLC",
                "Recipient UEI": "ZE6ZM6NKSV43",
                "Award Amount": 529372730.56,
                "Awarding Agency": "Department of Defense",
                "Awarding Agency Code": "97",
                "Awarding Sub Agency": "Department of the Army",
                "Awarding Sub Agency Code": "1700",
                "Start Date": "2025-01-15",
                "End Date": "2025-12-31",
                "Description": "Federal services pilot",
                "Place of Performance City Code": "RESTON",
                "Place of Performance State Code": "VA",
                "Place of Performance Country Code": "USA",
                "Place of Performance Zip5": "20190",
                "generated_internal_id": "CONT_AWD_W31P4Q15A0024_9700_9700",
            },
            "detail": {
                "generated_unique_award_id": "CONT_AWD_W31P4Q15A0024_9700_9700",
                "place_of_performance": {
                    "state_code": "VA",
                    "congressional_code": "11",
                    "zip5": "20190",
                },
            },
        },
        {
            "award_group": "grants",
            "search": {
                "Award ID": "AM25CPLFS000C024",
                "Recipient Name": "WYOMING COMMUNITY HEALTH",
                "Recipient UEI": "G6JLG3FANUA9",
                "Award Amount": 14513470.0,
                "Awarding Agency": "Department of Health and Human Services",
                "Awarding Agency Code": "75",
                "Awarding Sub Agency": "Centers for Disease Control and Prevention",
                "Awarding Sub Agency Code": "7523",
                "Start Date": "2025-02-01",
                "End Date": "2025-09-30",
                "Description": "Public health grant",
                "Place of Performance State Code": "WY",
                "Place of Performance Country Code": "USA",
                "generated_internal_id": "ASST_NON_AM25CPLFS000C024_012",
            },
            "detail": {
                "generated_unique_award_id": "ASST_NON_AM25CPLFS000C024_012",
                "place_of_performance": {"state_code": "WY", "congressional_code": "00"},
            },
        },
    ],
}
SAMPLE_BYTES = json.dumps(SAMPLE_BUNDLE).encode("utf-8")


class _FakeUsaspendingClient:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def search_url(self) -> str:
        return "https://api.usaspending.gov/api/v2/search/spending_by_award/"

    def estimate_bytes(self, limit: int) -> int:
        return max(1, limit) * 16 * 1024

    def fetch_awards(self, *, fiscal_year: int, limit: int = 200) -> tuple[str, bytes]:
        return self.search_url(), self._payload

    def close(self) -> None:
        pass


def test_build_congressional_district_geoid() -> None:
    assert build_congressional_district_geoid("VA", "11") == "5111"
    assert build_congressional_district_geoid("WY", "00") == "5600"
    assert build_congressional_district_geoid("va", "1") == "5101"
    assert build_congressional_district_geoid(None, "11") is None
    assert build_congressional_district_geoid("VA", None) is None


def test_parse_usaspending_awards() -> None:
    rows = parse_usaspending_awards(SAMPLE_BYTES)
    assert len(rows) == 2
    assert rows[0].generated_internal_id == "CONT_AWD_W31P4Q15A0024_9700_9700"
    assert rows[0].recipient_uei == "ZE6ZM6NKSV43"
    assert rows[0].congressional_district_geoid == "5111"
    assert rows[1].award_group == "grants"
    assert rows[1].congressional_district_geoid == "5600"
    assert rows[1].place_of_performance_congressional_code == "00"


def test_parse_usaspending_rejects_invalid_payload() -> None:
    with pytest.raises(ValueError, match="JSON object"):
        parse_usaspending_awards(b"[]")
    with pytest.raises(ValueError, match="awards"):
        parse_usaspending_awards(b"{}")


@pytest.fixture(scope="module")
def awards_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_usaspending_connector_end_to_end_idempotent_and_zero_person_mutation(
    awards_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))

    with connect() as conn:
        people_before = conn.execute("SELECT count(*) AS n FROM core.person").fetchone()["n"]

    c1 = UsaspendingConnector(
        fiscal_year=2025, limit=2, client=_FakeUsaspendingClient(SAMPLE_BYTES)
    )
    run_connector(c1)
    assert c1.result["awards_parsed"] == 2
    assert c1.result["organizations_created"] == 2
    assert c1.result["documents_inserted"] == 2
    assert c1.result["documents_updated"] == 0

    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM core.person").fetchone()["n"] == people_before
        ueis = {
            r["external_id"]
            for r in conn.execute(
                "SELECT external_id FROM core.organization_identifier WHERE namespace = 'uei'"
            ).fetchall()
        }
        assert {"ZE6ZM6NKSV43", "G6JLG3FANUA9"}.issubset(ueis)
        doc = conn.execute(
            "SELECT metadata->>'congressional_district_geoid' AS geoid, "
            "metadata->>'recipient_organization_id' AS org_id "
            "FROM core.document WHERE document_type = %s "
            "AND source_key = 'CONT_AWD_W31P4Q15A0024_9700_9700'",
            (DOCUMENT_TYPE,),
        ).fetchone()
        assert doc["geoid"] == "5111"
        assert doc["org_id"] is not None
        assert (
            conn.execute(
                "SELECT count(*) AS n FROM core.document WHERE document_type = %s",
                (DOCUMENT_TYPE,),
            ).fetchone()["n"]
            == 2
        )

    # Second run is 100% idempotent.
    c2 = UsaspendingConnector(
        fiscal_year=2025, limit=2, client=_FakeUsaspendingClient(SAMPLE_BYTES)
    )
    run_connector(c2)
    assert c2.result["organizations_created"] == 0
    assert c2.result["documents_inserted"] == 0
    assert c2.result["documents_updated"] == 2
