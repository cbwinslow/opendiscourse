"""Tests for the GovInfo package-collection Connector (CRPT, PLAW, CDOC)."""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.data_checks import load_checks
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.govinfo_collection import (
    GovInfoCollectionConnector,
    backfill,
    build_bundle,
    parse_mods,
)
from opendiscourse_research.providers.govinfo_collection import (
    COLLECTIONS,
    GovInfoCollectionClient,
    PackageUnavailable,
    packages_in,
)

PLAW_MODS = b"""<?xml version="1.0"?>
<mods xmlns="http://www.loc.gov/mods/v3" version="3.3">
  <titleInfo><title>A bill to rename a post office.</title></titleInfo>
  <originInfo><dateIssued encoding="w3cdtf">2024-10-01</dateIssued></originInfo>
  <location><url displayLabel="Content Detail">https://www.govinfo.gov/app/details/PLAW-998publ1</url></location>
  <recordInfo><recordIdentifier source="DGPO">PLAW-998publ1</recordIdentifier></recordInfo>
  <extension>
    <congress>998</congress><session>2</session><docClass>PUBLIC</docClass><number>1</number>
    <associatedBills>S. 3639, 998th Congress</associatedBills>
    <bill congress="998" context="side note" number="3639" priority="primary" type="S"></bill>
    <bill congress="998" context="legislative history" number="3639" priority="primary" type="S"></bill>
    <bill congress="998" context="side note" number="3639" priority="primary" type="S"></bill>
    <legislativeHistory>LEGISLATIVE HISTORY--S. 3639:&amp;lt;br/&amp;gt;Sept. 5, passed Senate.&amp;lt;br/&amp;gt;</legislativeHistory>
    <statuteAtLarge volume="138"><pages pages="3"></pages></statuteAtLarge>
    <congMember bioGuideId="B000825" role="SPONSOR" party="R" state="CO"/>
    <congMember role="SPONSOR"/>
  </extension>
</mods>"""
TEXT = b"<html><body><pre>Public Law 998-1. Be it enacted by the Senate and House of Representatives.</pre></body></html>"


def test_parse_mods_extracts_law_number_bills_history_and_statute_cite() -> None:
    rec = parse_mods(PLAW_MODS, TEXT, "PLAW")
    assert (rec.package_id, rec.congress, rec.session, rec.doc_class, rec.number) == ("PLAW-998publ1", 998, 2, "PUBLIC", "1")
    assert rec.date_issued == "2024-10-01"
    # duplicate bill rows collapse; context is kept so side-note and history stay distinguishable
    assert [(b["type"], b["number"], b["context"]) for b in rec.bills] == [("S", "3639", "side note"), ("S", "3639", "legislative history")]
    assert rec.associated_bills == ("S. 3639, 998th Congress",)
    assert rec.legislative_history and "<br" not in rec.legislative_history and "passed Senate" in rec.legislative_history
    assert (rec.statute_volume, rec.statute_pages) == ("138", "3")
    assert [m["bioguide_id"] for m in rec.members] == ["B000825"]
    assert rec.text_bytes == len(TEXT) and rec.text_sha256


def test_parse_rejects_wrong_collection_and_malformed_mods() -> None:
    with pytest.raises(ValueError):
        parse_mods(PLAW_MODS, None, "CRPT")
    with pytest.raises(ValueError):
        parse_mods(b"<mods", None, "PLAW")
    assert parse_mods(PLAW_MODS, None, "PLAW").text_bytes == 0


def test_bundle_is_deterministic_and_skips_missing_text() -> None:
    items = {"PLAW-998publ1": (PLAW_MODS, TEXT), "PLAW-998publ2": (PLAW_MODS, None)}
    assert build_bundle(items, "{package}.htm") == build_bundle(dict(reversed(list(items.items()))), "{package}.htm")
    with zipfile.ZipFile(BytesIO(build_bundle(items, "{package}.htm"))) as z:
        assert sorted(z.namelist()) == ["PLAW-998publ1/PLAW-998publ1.htm", "PLAW-998publ1/mods.xml", "PLAW-998publ2/mods.xml"]


def test_client_drops_govinfo_200_error_pages_and_rejects_bad_ids() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "metadata" in request.url.path:
            return httpx.Response(200, content=PLAW_MODS)
        return httpx.Response(200, content=b"<html>Error occurred. The page you requested cannot be found.</html>")

    client = GovInfoCollectionClient("PLAW", client=httpx.Client(transport=httpx.MockTransport(handler)), pace_seconds=0)
    mods, text = client.fetch_package("PLAW-998publ1")
    assert mods == PLAW_MODS and text is None
    with pytest.raises(ValueError):
        client.fetch_package("CRPT-998hrpt1")
    with pytest.raises(ValueError):
        GovInfoCollectionClient("NOPE")


def test_client_raises_when_mods_is_an_error_page() -> None:
    page = b"<html>Error occurred. The page you requested cannot be found.</html>"
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=page))
    client = GovInfoCollectionClient("PLAW", client=httpx.Client(transport=transport), pace_seconds=0)
    with pytest.raises(PackageUnavailable, match="PLAW-998publ1"):
        client.fetch_package("PLAW-998publ1")


def test_connector_rejects_years_before_the_publisher_starts() -> None:
    with pytest.raises(ValueError):
        GovInfoCollectionConnector(collection="PLAW", year=1990)
    with pytest.raises(ValueError):
        GovInfoCollectionConnector(collection="PLAW", year=2024, limit=0)


class _FakeClient:
    collection = COLLECTIONS["PLAW"]

    def __init__(self) -> None:
        self.fetched: list[str] = []

    def sitemap(self, year: int) -> bytes | None:
        """The list as GovInfo sends it; none for a year without packages."""
        names = "".join(f"<url><loc>https://www.govinfo.gov/app/details/{name}</loc></url>" for name in self.list_packages(year))
        return f"<urlset>{names}</urlset>".encode() if names else None

    def sitemap_url(self, year: int) -> str:
        return f"https://example.invalid/PLAW_{year}_sitemap.xml"

    def estimate_bytes(self, n: int) -> int:
        return n * 1024

    def list_packages(self, year: int) -> list[str]:
        return ["PLAW-998publ1", "PLAW-998publ2"]

    def fetch_package(self, package: str) -> tuple[bytes, bytes | None]:
        self.fetched.append(package)
        return PLAW_MODS.replace(b"PLAW-998publ1", package.encode()), (TEXT if package.endswith("1") else None)

    def close(self) -> None:
        pass


def _clean() -> None:
    with connect() as conn:
        conn.execute(
            "DELETE FROM core.document_chunk WHERE document_id IN (SELECT document_id FROM core.document "
            "WHERE document_type = 'govinfo_plaw' AND source_key LIKE 'PLAW-998%')"
        )
        conn.execute("DELETE FROM core.document WHERE document_type = 'govinfo_plaw' AND source_key LIKE 'PLAW-998%'")
        conn.execute("DELETE FROM ingest.run_target WHERE run_id IN (SELECT run_id FROM ingest.run WHERE dataset_id = 'govinfo.collection')")
        conn.execute("DELETE FROM ingest.run WHERE dataset_id = 'govinfo.collection'")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'govinfo.collection'")
        conn.commit()


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        try:
            yield
        finally:
            _clean()


@pytest.fixture
def _fresh(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "lake" / "raw"))
    _clean()
    yield
    _clean()


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_backfill_loads_documents_chunks_and_resumes_without_refetching(tmp_path: Path) -> None:
    fake = _FakeClient()
    totals = backfill("PLAW", 2024, 2024, batch=10, client=fake, retain_dir=tmp_path / "keep")  # type: ignore[arg-type]
    assert totals["packages_loaded"] == 2 and totals["chunks"] >= 1
    with connect() as conn:
        rows = conn.execute(
            "SELECT source_key, congress, metadata FROM core.document "
            "WHERE document_type = 'govinfo_plaw' AND source_key LIKE 'PLAW-998%' ORDER BY source_key"
        ).fetchall()
        assert [r["source_key"] for r in rows] == ["PLAW-998publ1", "PLAW-998publ2"]
        assert rows[0]["congress"] == 998 and rows[0]["metadata"]["bills"][0]["number"] == "3639"
        assert rows[1]["metadata"]["text_available"] is False
        art = conn.execute("SELECT status FROM ingest.artifact WHERE dataset_id = 'govinfo.collection'").fetchall()
        assert art and all(a["status"] == "loaded" for a in art)
    assert list((tmp_path / "keep").glob("*.zip"))  # evidence retained
    again = backfill("PLAW", 2024, 2024, batch=10, client=_FakeClient(), retain_dir=tmp_path / "keep")  # type: ignore[arg-type]
    assert again["packages_loaded"] == 0 and again["packages_skipped"] == 2


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_single_connector_run_is_idempotent(tmp_path: Path) -> None:
    for _ in range(2):
        connector = GovInfoCollectionConnector(collection="PLAW", year=2024, client=_FakeClient(), retain_dir=tmp_path / "keep")  # type: ignore[arg-type]
        run_connector(connector)
    with connect() as conn:
        n = conn.execute("SELECT count(*) AS n FROM core.document WHERE document_type = 'govinfo_plaw' AND source_key LIKE 'PLAW-998%'").fetchone()["n"]
        chunks = conn.execute(
            "SELECT count(*) AS n FROM core.document_chunk c JOIN core.document d USING (document_id) "
            "WHERE d.document_type = 'govinfo_plaw' AND d.source_key LIKE 'PLAW-998%'"
        ).fetchone()["n"]
    assert n == 2 and chunks == connector.result["chunks_written"]


class _LaggingClient(_FakeClient):
    """Lists packages whose MODS record is not served yet."""

    def __init__(self, unavailable: set[str], listed: int = 2) -> None:
        super().__init__()
        self.unavailable = unavailable
        self.listed = [f"PLAW-998publ{n}" for n in range(1, listed + 1)]

    def list_packages(self, year: int) -> list[str]:
        return self.listed

    def fetch_package(self, package: str) -> tuple[bytes, bytes | None]:
        if package in self.unavailable:
            raise PackageUnavailable(package)
        return super().fetch_package(package)


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_backfill_reports_unavailable_packages_and_retries_them(tmp_path: Path) -> None:
    def run(client: _FakeClient) -> dict:
        return backfill("PLAW", 2024, 2024, batch=20, client=client, retain_dir=tmp_path / "keep")  # type: ignore[arg-type]

    first = run(_LaggingClient({"PLAW-998publ2"}))
    assert first["packages_loaded"] == 1 and first["packages_unavailable"] == ["PLAW-998publ2"]
    # Only the unavailable package is left, and it still is: reported, not fatal.
    still = run(_LaggingClient({"PLAW-998publ2"}))
    assert still["packages_loaded"] == 0 and still["packages_unavailable"] == ["PLAW-998publ2"]
    healed = run(_FakeClient())
    assert healed["packages_loaded"] == 1 and healed["packages_unavailable"] == []


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_backfill_fails_when_a_whole_batch_is_unavailable(tmp_path: Path) -> None:
    client = _LaggingClient({f"PLAW-998publ{n}" for n in range(1, 13)}, listed=12)
    with pytest.raises(PackageUnavailable):
        backfill("PLAW", 2024, 2024, batch=20, client=client, retain_dir=tmp_path / "keep")  # type: ignore[arg-type]


BILL_MODS = b"""<?xml version="1.0"?>
<mods xmlns="http://www.loc.gov/mods/v3">
 <titleInfo><title>Family and Medical Leave Act</title></titleInfo>
 <originInfo><dateIssued>1993-01-21</dateIssued></originInfo>
 <recordInfo><recordIdentifier>BILLS-103hr99901ih</recordIdentifier></recordInfo>
 <extension><congress>103</congress><docClass>HR</docClass><billNumber>99901</billNumber><billVersion reprint="false">ih</billVersion></extension>
</mods>"""


class _BillClient(_FakeClient):
    collection = COLLECTIONS["BILLS"]

    def list_packages(self, year: int) -> list[str]:
        return ["BILLS-103hr99901ih"] if year == 2012 else []

    def fetch_package(self, package: str) -> tuple[bytes, bytes | None]:
        self.fetched.append(package)
        return BILL_MODS, TEXT


def test_bill_text_needs_its_identity_and_stops_where_bulk_xml_starts() -> None:
    rec = parse_mods(BILL_MODS, TEXT, "BILLS")
    assert (rec.congress, rec.bill_type, rec.bill_number, rec.version_code) == (103, "hr", "99901", "ih")
    bare = re.sub(rb"<extension>.*</extension>", b"", BILL_MODS)
    rec = parse_mods(bare.replace(b"103hr99901ih", b"108hr10v1rh"), TEXT, "BILLS")
    assert (rec.package_id, rec.congress, rec.bill_type, rec.bill_number, rec.version_code) == ("BILLS-108hr10v1rh", 108, "hr", "10", "rh")
    with pytest.raises(ValueError, match="lacks the congress"):
        parse_mods(bare.replace(b"103hr99901ih", b"103unknown"), TEXT, "BILLS")


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_bill_text_links_to_its_bill_by_congress_type_and_number(tmp_path: Path) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number) VALUES ('us', '103', 'hr', '99901'), ('us', '104', 'hr', '99901')")
        conn.commit()
    try:
        result = backfill("BILLS", 2012, 2012, client=_BillClient(), retain_dir=tmp_path / "keep")  # type: ignore[arg-type]
        assert list(result["years"]) == [2012] and result["packages_loaded"] == 1
        with connect() as conn:
            linked = conn.execute(
                "SELECT b.legislative_session AS s, d.document_type AS t, d.version_code AS v FROM core.bill_document bd "
                "JOIN core.bill b USING (bill_id) JOIN core.document d USING (document_id) WHERE b.bill_number = '99901'"
            ).fetchall()
        assert [(r["s"], r["t"], r["v"]) for r in linked] == [("103", "govinfo_bill_html", "ih")]
    finally:
        with connect() as conn:
            conn.execute("DELETE FROM core.bill_document WHERE bill_id IN (SELECT bill_id FROM core.bill WHERE bill_number = '99901')")
            conn.execute("DELETE FROM core.document_chunk WHERE document_id IN (SELECT document_id FROM core.document WHERE document_type = 'govinfo_bill_html')")
            conn.execute("DELETE FROM core.document WHERE document_type = 'govinfo_bill_html'")
            conn.execute("DELETE FROM core.bill WHERE bill_number = '99901'")
            conn.commit()


def test_a_list_with_an_unknown_name_is_refused() -> None:
    listing = b"<urlset><url><loc>https://www.govinfo.gov/app/details/PLAW-118publ1</loc></url><url><loc>https://www.govinfo.gov/app/details/%s</loc></url></urlset>"
    assert packages_in("PLAW", listing % b"PLAW-118publ2") == ["PLAW-118publ1", "PLAW-118publ2"]
    with pytest.raises(ValueError, match="PLAW-118publ2-v1"):
        packages_in("PLAW", listing % b"PLAW-118publ2-v1")


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_the_check_names_what_the_kept_list_has_and_the_database_has_not(tmp_path: Path) -> None:
    [check] = [c for c in load_checks() if c.id == "govinfo-packages-complete"]

    def problems() -> list[tuple[str, str]]:
        with connect() as conn:
            return [tuple(row.values()) for row in conn.execute(check.sql)]

    assert problems() == []
    backfill("PLAW", 2024, 2024, client=_LaggingClient({"PLAW-998publ2"}), retain_dir=tmp_path)  # type: ignore[arg-type]
    assert problems() == [("PLAW-998publ2", "listed by GovInfo for 2024, not loaded")]
    backfill("PLAW", 2024, 2024, client=_FakeClient(), retain_dir=tmp_path)  # type: ignore[arg-type]
    assert problems() == []
    with connect() as conn:  # a year loaded before lists were kept
        conn.execute("DELETE FROM ingest.artifact WHERE artifact_key = 'govinfo-list/PLAW/2024'")
        assert [next(iter(row.values())) for row in conn.execute(check.sql)] == ["list of PLAW 2024"]
        conn.rollback()
    this_year = datetime.now(UTC).year
    backfill("PLAW", this_year, this_year, client=_LaggingClient({"PLAW-998publ3"}, listed=3), retain_dir=tmp_path)  # type: ignore[arg-type]
    assert problems() == [], "GovInfo lists some packages before it serves them"
    with connect() as conn:
        conn.execute("UPDATE ingest.artifact SET discovered_at = now() - interval '20 days' WHERE artifact_key = %s", (f"govinfo-list/PLAW/{this_year}",))
        assert [tuple(row.values())[0] for row in conn.execute(check.sql)] == ["PLAW-998publ3"]
        conn.rollback()


class _LateBills(_BillClient):
    """2013: one text of an older Congress, one that also comes as XML, one without XML, and one listed yesterday."""

    names = (("BILLS-103hr99901ih", 400), ("BILLS-113hr99902ih", 400), ("BILLS-113hr99902eh", 400), ("BILLS-113hr99903ih", 1))

    def sitemap(self, year: int) -> bytes:
        return ("<urlset>" + "".join(
            f"<url><loc>https://www.govinfo.gov/app/details/{name}</loc><lastmod>{(datetime.now(UTC) - timedelta(days=days)).isoformat()}</lastmod></url>"
            for name, days in self.names) + "</urlset>").encode()

    def fetch_package(self, package: str) -> tuple[bytes, bytes | None]:
        self.fetched.append(package)
        congress, number, version = re.fullmatch(r"BILLS-(\d+)hr(\d+)(\w+)", package).groups()
        return BILL_MODS.replace(b"103hr99901ih", package[6:].encode()).replace(b">103<", f">{congress}<".encode()).replace(
            b">99901<", f">{number}<".encode()).replace(b">ih<", f">{version}<".encode()), TEXT


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_later_bill_texts_are_loaded_only_where_there_is_no_xml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from opendiscourse_research.ingestion import govinfo_collection

    client = _LateBills()
    monkeypatch.setattr(govinfo_collection, "MOST_WITHOUT_XML", 1)
    with pytest.raises(ValueError, match=r"2 of 2 listed bill texts .* for \[113\] first"):
        backfill("BILLS", 2013, 2013, client=client, retain_dir=tmp_path)  # type: ignore[arg-type]
    assert client.fetched == []
    [check] = [c for c in load_checks() if c.id == "govinfo-packages-complete"]
    try:
        with connect() as conn:
            artifact = conn.execute("SELECT artifact_id FROM ingest.artifact WHERE artifact_key = 'govinfo-list/BILLS/2013'").fetchone()["artifact_id"]
            conn.execute("INSERT INTO core.bill_text_source_record (source_artifact_id, source_member, congress, session, bill_type, bill_number, version_code, record, record_sha256) "
                         "VALUES (%s, 'BILLS-113hr99902ih.xml', 113, 1, 'hr', '99902', 'ih', '{}', 'x')", (artifact,))
            conn.commit()
            assert govinfo_collection.without_xml(["BILLS-113hr99902ih", "BILLS-113hr99902eh"]) == ["BILLS-113hr99902eh"], "XML of a bill we do not know yet has no document"
            conn.execute("INSERT INTO core.document (document_type, source_key, title, artifact_id) VALUES ('govinfo_bill_text', '1/BILLS-113hr99902ih.xml', 'x', %s)", (artifact,))
            conn.commit()
        backfill("BILLS", 2013, 2013, client=client, retain_dir=tmp_path)  # type: ignore[arg-type]
        assert client.fetched == ["BILLS-103hr99901ih", "BILLS-113hr99902eh"]
        with connect() as conn:
            assert [next(iter(row.values())) for row in conn.execute(check.sql)] == ["BILLS-113hr99903ih"], "the check of a past year does not wait"
    finally:
        with connect() as conn:
            conn.execute("DELETE FROM core.bill_text_source_record WHERE bill_number = '99902'")
            conn.execute("DELETE FROM core.document_chunk WHERE document_id IN (SELECT document_id FROM core.document WHERE document_type = 'govinfo_bill_html')")
            conn.execute("DELETE FROM core.document WHERE document_type = 'govinfo_bill_html' OR source_key = '1/BILLS-113hr99902ih.xml'")
            conn.commit()
