"""Unit and DB tests for the GovInfo committee hearings Connector (Phase 8C)."""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.govinfo_hearings import (
    DOCUMENT_TYPE,
    GovInfoHearingsConnector,
    build_bundle,
    parse_mods,
)

MODS = b"""<?xml version="1.0"?>
<mods xmlns="http://www.loc.gov/mods/v3" version="3.3">
  <titleInfo><title>THE NEXT GENERATION: EMPOWERING NUCLEAR ENERGY</title></titleInfo>
  <originInfo><dateIssued encoding="w3cdtf">2024-01-18</dateIssued></originInfo>
  <location>
    <url displayLabel="Content Detail">https://www.govinfo.gov/app/details/CHRG-998hhrg1</url>
    <url displayLabel="HTML rendition">https://www.govinfo.gov/content/pkg/CHRG-998hhrg1/html/CHRG-998hhrg1.htm</url>
    <url displayLabel="PDF rendition">https://www.govinfo.gov/content/pkg/CHRG-998hhrg1/pdf/CHRG-998hhrg1.pdf</url>
  </location>
  <recordInfo><recordIdentifier source="DGPO">CHRG-998hhrg1</recordIdentifier></recordInfo>
  <extension><docClass>HHRG</docClass><chamber>HOUSE</chamber><congress>998</congress>
    <session>2</session><heldDate>2024-01-18</heldDate>
    <preferredCitation>Serial No. 998-1</preferredCitation></extension>
  <extension>
    <witness>Dr. Jane Doe, Assistant Secretary, Department of Energy</witness>
    <witness>John Roe, Executive Director, Example Association</witness>
    <congCommittee authorityId="hsgo00" chamber="H" congress="998" type="S">
      <name type="authority-standard">Committee on Oversight and Accountability</name>
      <name type="authority-short">Oversight and Accountability</name>
      <subCommittee><name type="parsed">Subcommittee on Energy Policy</name></subCommittee>
    </congCommittee>
    <congMember bioGuideId="B000825" chamber="H" congress="998" party="R" role="COMMMEMBER" state="CO">
      <name type="parsed">Lauren Boebert of Colorado</name></congMember>
    <congMember chamber="H" role="COMMMEMBER"><name type="parsed">No Id Person</name></congMember>
  </extension>
</mods>"""
HTML = b"<html><title>HEARING</title><body><pre>text of the hearing</pre></body></html>"


def test_parse_mods_extracts_identifiers_roster_and_witness_strings() -> None:
    rec = parse_mods(MODS, HTML)
    assert rec.package_id == "CHRG-998hhrg1"
    assert rec.title.startswith("THE NEXT GENERATION")
    assert (rec.congress, rec.session, rec.chamber) == (998, 2, "HOUSE")
    assert rec.date_issued == "2024-01-18" and rec.held_date == "2024-01-18"
    assert rec.committees[0]["authority_id"] == "hsgo00"
    assert rec.committees[0]["subcommittees"] == ["Subcommittee on Energy Policy"]
    # only members that carry an official BioGuide id are kept; names are never used
    assert [m["bioguide_id"] for m in rec.members] == ["B000825"]
    assert rec.witnesses[0].startswith("Dr. Jane Doe")
    assert rec.text_available and rec.text_sha256 and rec.text_bytes == len(HTML)
    assert rec.pdf_url and rec.html_url and rec.detail_url


def test_parse_rejects_non_hearing_and_malformed_mods() -> None:
    with pytest.raises(ValueError):
        parse_mods(b"<mods xmlns='http://www.loc.gov/mods/v3'/>", None)
    with pytest.raises(ValueError):
        parse_mods(b"<mods", None)
    assert parse_mods(MODS, None).text_available is False


def test_bundle_is_deterministic_and_skips_missing_text() -> None:
    items = {"CHRG-998hhrg1": (MODS, HTML), "CHRG-998hhrg2": (MODS, None)}
    assert build_bundle(items) == build_bundle(dict(reversed(list(items.items()))))
    with zipfile.ZipFile(BytesIO(build_bundle(items))) as z:
        assert sorted(z.namelist()) == [
            "CHRG-998hhrg1/CHRG-998hhrg1.htm",
            "CHRG-998hhrg1/mods.xml",
            "CHRG-998hhrg2/mods.xml",
        ]


class _FakeClient:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def sitemap_url(self, year: int) -> str:
        return f"https://example.invalid/CHRG_{year}_sitemap.xml"

    def estimate_bytes(self, limit: int) -> int:
        return limit * 1024

    def list_packages(self, year: int) -> list[str]:
        return ["CHRG-998hhrg1", "CHRG-998hhrg2"]

    def fetch_package(self, package: str) -> tuple[bytes, bytes | None]:
        self.calls.append(package)
        mods = MODS.replace(b"CHRG-998hhrg1", package.encode())
        return mods, (HTML if package.endswith("1") else None)

    def close(self) -> None:
        pass


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        try:
            yield
        finally:
            _clean()


def _clean() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM core.document WHERE document_type = %s", (DOCUMENT_TYPE,))
        conn.execute(
            "DELETE FROM ingest.run_target WHERE run_id IN (SELECT run_id FROM ingest.run "
            "WHERE dataset_id = 'govinfo.hearings')"
        )
        conn.execute("DELETE FROM ingest.run WHERE dataset_id = 'govinfo.hearings'")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'govinfo.hearings'")
        conn.commit()


@pytest.fixture
def _fresh(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "lake" / "raw"))
    _clean()
    yield
    _clean()


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_connector_loads_hearings_idempotently_with_provenance() -> None:
    first = GovInfoHearingsConnector(year=2024, limit=2, client=_FakeClient())
    run_connector(first)
    second = GovInfoHearingsConnector(year=2024, limit=2, client=_FakeClient())
    run_connector(second)
    assert first.result["documents_inserted"] == 2 and first.result["without_text"] == 1
    assert second.result["documents_inserted"] == 0 and second.result["documents_updated"] == 2
    with connect() as conn:
        n = conn.execute(
            "SELECT count(*) AS n FROM core.document WHERE document_type = %s", (DOCUMENT_TYPE,)
        ).fetchone()["n"]
        doc = conn.execute(
            "SELECT metadata, artifact_id, congress FROM core.document "
            "WHERE document_type = %s AND source_key = 'CHRG-998hhrg1'",
            (DOCUMENT_TYPE,),
        ).fetchone()
        arts = conn.execute(
            "SELECT count(*) AS n FROM ingest.artifact WHERE dataset_id = 'govinfo.hearings' "
            "AND status = 'loaded'"
        ).fetchone()["n"]
    assert n == 2 and arts >= 1
    assert doc["congress"] == 998 and doc["artifact_id"] is not None
    assert doc["metadata"]["roster_members"][0]["bioguide_id"] == "B000825"
    assert doc["metadata"]["witnesses_raw"][1].startswith("John Roe")


def test_limit_bounds_are_enforced() -> None:
    with pytest.raises(ValueError):
        GovInfoHearingsConnector(limit=0, client=_FakeClient())
    with pytest.raises(ValueError):
        GovInfoHearingsConnector(limit=10_000, client=_FakeClient())


def test_full_year_lifts_the_pilot_cap_and_keys_the_bundle_separately() -> None:
    full = GovInfoHearingsConnector(year=2024, full_year=True, client=_FakeClient())
    pilot = GovInfoHearingsConnector(year=2024, limit=25, client=_FakeClient())
    assert full.limit > 200 and full._key.endswith("-full")
    assert full._path != pilot._path and pilot._key.endswith("limit-25")
