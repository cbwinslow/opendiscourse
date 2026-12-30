"""Unit and DB tests for the GovInfo committee hearings Connector (Phase 8C)."""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.govinfo_hearings import (
    DOCUMENT_TYPE,
    GovInfoHearingsConnector,
    backfill_year,
    build_bundle,
    parse_mods,
)
from opendiscourse_research.providers.govinfo_hearings import (
    HEARINGS,
    GovInfoHearingsClient,
    PackageUnavailable,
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


class _YearClient(_FakeClient):
    """A year with a scan (error page instead of a text), a hearing GovInfo lists but does not serve, and ordinary ones."""

    collection = HEARINGS
    names = ("CHRG-998hhrg1", "CHRG-998hhrg2", "CHRG-998hhrg3", "CHRG-998jhrg")

    def sitemap(self, year: int) -> bytes | None:
        if year == 1959:
            return None
        return ("<urlset>" + "".join(f"<url><loc>https://www.govinfo.gov/app/details/{name}</loc></url>" for name in self.names) + "</urlset>").encode()

    def fetch_package(self, package: str) -> tuple[bytes, bytes | None]:
        if package == "CHRG-998jhrg":
            raise PackageUnavailable(package)
        return super().fetch_package(package)


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_a_full_year_loads_what_is_missing_and_one_bad_hearing_does_not_stop_it(tmp_path: Path) -> None:
    client = _YearClient()
    first = backfill_year(1961, batch=2, client=client, retain_dir=tmp_path)  # type: ignore[arg-type]
    assert (first["listed"], first["loaded"], first["without_text"], first["unavailable"]) == (4, 3, 2, ["CHRG-998jhrg"])
    client.calls.clear()
    again = backfill_year(1961, batch=2, client=client, retain_dir=tmp_path)  # type: ignore[arg-type]
    assert again["held_before"] == 3 and again["loaded"] == 0 and client.calls == []
    assert backfill_year(1959, client=client, retain_dir=tmp_path)["listed"] == 0, "a year GovInfo has no list for"  # type: ignore[arg-type]
    with connect() as conn:
        kept = conn.execute("SELECT metadata->'packages' AS packages FROM ingest.artifact WHERE artifact_key = 'govinfo-list/CHRG/1961'").fetchone()
    assert kept["packages"] == list(client.names)


def test_an_error_page_is_not_a_text() -> None:
    error = b"<!DOCTYPE html><html><body>The page you requested cannot be found.</body></html>"
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=MODS if "mods" in request.url.path else error))
    client = GovInfoHearingsClient(client=httpx.Client(transport=transport), pace_seconds=0)
    assert client.fetch_package("CHRG-998hhrg1") == (MODS, None)


def test_years_before_the_publisher_starts_are_refused() -> None:
    with pytest.raises(ValueError, match="1957"):
        GovInfoHearingsConnector(year=1956, client=_FakeClient())
