"""Unit and DB tests for the GovInfo Congressional Record Connector (Phase 8C)."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.govinfo_record import (
    DOCUMENT_TYPE,
    GovInfoRecordConnector,
    parse_issue,
)

ISSUE = "CREC-2024-01-05"
HTML = b"<html><body><pre>Ms. NORTON. Mr. Speaker, I rise today.</pre></body></html>"
MODS = f"""<?xml version="1.0"?>
<mods xmlns="http://www.loc.gov/mods/v3" xmlns:xlink="http://www.w3.org/1999/xlink">
  <relatedItem type="constituent" ID="id-{ISSUE}-pt1-PgE1-2">
    <titleInfo><title>THANKING A STAFFER</title></titleInfo>
    <identifier type="preferred citation">170 Cong. Rec. E1</identifier>
    <location>
      <url displayLabel="Content Detail">https://www.govinfo.gov/app/details/{ISSUE}/{ISSUE}-pt1-PgE1-2</url>
      <url displayLabel="HTML rendition">https://www.govinfo.gov/content/pkg/{ISSUE}/html/{ISSUE}-pt1-PgE1-2.htm</url>
      <url displayLabel="PDF rendition">https://www.govinfo.gov/content/pkg/{ISSUE}/pdf/{ISSUE}-pt1-PgE1-2.pdf</url>
    </location>
    <part type="article"><extent unit="pages"><start>E1</start><end>E2</end></extent></part>
    <extension>
      <granuleClass>EXTENSIONS</granuleClass><accessId>{ISSUE}-pt1-PgE1-2</accessId>
      <subGranuleClass>ALLOTHER</subGranuleClass><chamber>HOUSE</chamber>
      <granuleDate>2024-01-05</granuleDate>
      <congMember bioGuideId="N000147" chamber="H" congress="118" party="D" role="SPEAKING" state="DC">
        <name type="parsed">Ms. NORTON</name></congMember>
      <congMember chamber="H" role="SPEAKING"><name type="parsed">Nobody Id</name></congMember>
      <bill congress="118" context="FIRSTPARAGRAPH" number="5" type="HRES"/>
    </extension>
  </relatedItem>
  <relatedItem type="constituent" ID="id-{ISSUE}-pt1-PgD7">
    <titleInfo><title>Daily Digest</title></titleInfo>
    <extension><granuleClass>DAILYDIGEST</granuleClass><accessId>{ISSUE}-pt1-PgD7</accessId>
    <granuleDate>2024-01-05</granuleDate></extension>
  </relatedItem>
  <relatedItem type="otherFormat"><titleInfo><title>no access id</title></titleInfo></relatedItem>
</mods>""".encode()


def make_zip(mods: bytes | None = MODS) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        if mods is not None:
            z.writestr(f"{ISSUE}/mods.xml", mods)
        z.writestr(f"{ISSUE}/html/{ISSUE}-pt1-PgE1-2.htm", HTML)
    return buf.getvalue()


def test_parse_issue_extracts_granules_speakers_and_bill_references() -> None:
    granules = parse_issue(ISSUE, make_zip())
    assert [g.access_id for g in granules] == [f"{ISSUE}-pt1-PgE1-2", f"{ISSUE}-pt1-PgD7"]
    speech, digest = granules
    assert speech.granule_class == "EXTENSIONS" and speech.chamber == "HOUSE"
    assert (speech.page_start, speech.page_end) == ("E1", "E2")
    assert speech.citation == "170 Cong. Rec. E1" and speech.congress == 118
    # only speakers carrying an official BioGuide id are kept
    assert [s["bioguide_id"] for s in speech.speakers] == ["N000147"]
    assert speech.bills == (
        {"congress": "118", "type": "HRES", "number": "5", "context": "FIRSTPARAGRAPH"},
    )
    assert speech.html_member and speech.html_sha256 and speech.html_bytes == len(HTML)
    assert digest.html_member is None and digest.speakers == ()


def test_parse_issue_rejects_bad_archives() -> None:
    with pytest.raises(ValueError):
        parse_issue(ISSUE, b"not a zip")
    with pytest.raises(ValueError):
        parse_issue(ISSUE, make_zip(mods=None))
    with pytest.raises(ValueError):
        parse_issue(ISSUE, make_zip(mods=b"<mods"))


class _FakeClient:
    def sitemap_url(self, year: int) -> str:
        return f"https://example.invalid/CREC_{year}_sitemap.xml"

    def issue_url(self, issue: str) -> str:
        return f"https://example.invalid/{issue}.zip"

    def estimate_bytes(self, issues: int) -> int:
        return issues * 1024

    def list_issues(self, year: int) -> list[str]:
        return [ISSUE, "CREC-2024-01-08"]

    def fetch_issue(self, issue: str) -> bytes:
        return make_zip().replace(ISSUE.encode(), issue.encode()) if issue != ISSUE else make_zip()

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
        conn.execute(
            "DELETE FROM core.document_chunk WHERE document_id IN "
            "(SELECT document_id FROM core.document WHERE document_type = %s)",
            (DOCUMENT_TYPE,),
        )
        conn.execute("DELETE FROM core.document WHERE document_type = %s", (DOCUMENT_TYPE,))
        conn.execute(
            "DELETE FROM ingest.run_target WHERE run_id IN (SELECT run_id FROM ingest.run "
            "WHERE dataset_id = 'govinfo.congressional_record')"
        )
        conn.execute("DELETE FROM ingest.run WHERE dataset_id = 'govinfo.congressional_record'")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'govinfo.congressional_record'")
        conn.commit()


@pytest.fixture
def _fresh(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "lake" / "raw"))
    _clean()
    yield
    _clean()


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_connector_loads_granules_idempotently_and_retains_the_zip() -> None:
    first = GovInfoRecordConnector(year=2024, limit=1, client=_FakeClient())
    run_connector(first)
    second = GovInfoRecordConnector(year=2024, limit=1, client=_FakeClient())
    run_connector(second)
    assert first.result["documents_inserted"] == 2 and first.result["granules_with_speakers"] == 1
    assert second.result["documents_inserted"] == 0 and second.result["documents_updated"] == 2
    with connect() as conn:
        doc = conn.execute(
            "SELECT d.metadata, d.congress, a.local_path, a.status FROM core.document d "
            "JOIN ingest.artifact a ON a.artifact_id = d.artifact_id "
            "WHERE d.document_type = %s AND d.source_key = %s",
            (DOCUMENT_TYPE, f"{ISSUE}-pt1-PgE1-2"),
        ).fetchone()
    assert doc["congress"] == 118 and Path(doc["local_path"]).is_file()
    assert doc["metadata"]["speakers"][0]["bioguide_id"] == "N000147"
    assert doc["metadata"]["bill_references"][0]["number"] == "5"


def test_limit_bounds_are_enforced() -> None:
    with pytest.raises(ValueError):
        GovInfoRecordConnector(limit=0, client=_FakeClient())
    with pytest.raises(ValueError):
        GovInfoRecordConnector(limit=50, client=_FakeClient())


def _zip_with_pdf() -> bytes:
    buf = io.BytesIO(make_zip())
    with zipfile.ZipFile(buf, "a") as z:
        z.writestr(f"{ISSUE}/pdf/{ISSUE}-pt1-PgE1-2.pdf", b"%PDF" + b"x" * 5000)
    return buf.getvalue()


def test_html_to_text_strips_tags_and_nul_bytes() -> None:
    from opendiscourse_research.ingestion.govinfo_record import html_to_text

    assert html_to_text(b"<html><pre>A &amp; B\x00 line  \n second</pre></html>") == "A & B line\n second"


def test_slim_zip_drops_only_pdfs() -> None:
    from opendiscourse_research.ingestion.govinfo_record import slim_zip

    full = _zip_with_pdf()
    slim = slim_zip(full)
    names = zipfile.ZipFile(io.BytesIO(slim)).namelist()
    assert not any(n.endswith(".pdf") for n in names) and f"{ISSUE}/mods.xml" in names
    assert len(slim) < len(full)
    assert parse_issue(ISSUE, slim, with_text=True)[0].text == "Ms. NORTON. Mr. Speaker, I rise today."


class _PdfClient(_FakeClient):
    def fetch_issue(self, issue: str) -> bytes:
        return _zip_with_pdf()


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_slim_text_backfill_keeps_text_chunks_and_records_original_checksum() -> None:
    import hashlib

    original = hashlib.sha256(_zip_with_pdf()).hexdigest()
    kwargs = {"year": 2024, "limit": 1, "client": _PdfClient(), "issues": [ISSUE], "slim": True, "with_text": True, "max_issues": 6}
    first = GovInfoRecordConnector(**kwargs)
    run_connector(first)
    assert first.result["chunks_written"] == 1
    second = GovInfoRecordConnector(**kwargs)
    run_connector(second)
    assert second.result["documents_inserted"] == 0
    with connect() as conn:
        n = conn.execute(
            "SELECT count(*) AS n FROM core.document_chunk c JOIN core.document d USING (document_id) "
            "WHERE d.document_type = %s AND d.source_key = %s",
            (DOCUMENT_TYPE, f"{ISSUE}-pt1-PgE1-2"),
        ).fetchone()["n"]
        art = conn.execute(
            "SELECT local_path, metadata FROM ingest.artifact WHERE dataset_id = 'govinfo.congressional_record' LIMIT 1"
        ).fetchone()
    assert n == 1  # rerun replaced chunks, did not duplicate
    assert art["metadata"]["retention"] == "text_only_no_pdf" and art["metadata"]["original_sha256"] == original
    assert not any(x.endswith(".pdf") for x in zipfile.ZipFile(art["local_path"]).namelist())


def test_get_retries_dropped_connections_then_succeeds_or_fails_loudly() -> None:
    import httpx

    calls = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.RemoteProtocolError("peer closed connection")
        return httpx.Response(200, content=b"ok")

    from opendiscourse_research.providers.govinfo_record import GovInfoRecordClient

    client = httpx.Client(transport=httpx.MockTransport(flaky))
    assert GovInfoRecordClient(client=client, pace_seconds=0)._get("https://x/y") == b"ok"
    assert calls["n"] == 3

    def dead(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("unreachable")

    dead_client = httpx.Client(transport=httpx.MockTransport(dead))
    try:
        GovInfoRecordClient(client=dead_client, pace_seconds=0, retries=1)._get("https://x/y")
    except httpx.ConnectError:
        pass
    else:  # pragma: no cover
        raise AssertionError("must fail loudly after retries")


def test_access_id_shape_allows_late_dated_granules_but_rejects_junk() -> None:
    from opendiscourse_research.ingestion.govinfo_record import _ACCESS_ID

    assert _ACCESS_ID.match("CREC-1996-01-03-pt2-PgD1534")  # carried in package CREC-1995-12-30
    assert not _ACCESS_ID.match("BILLS-118hr1ih")
    assert not _ACCESS_ID.match("")


def _sitemap(*names: str) -> bytes:
    return ("<urlset>" + "".join(f"<url><loc>https://www.govinfo.gov/app/details/{name}</loc></url>" for name in names) + "</urlset>").encode()


def test_the_list_keeps_both_issues_of_a_day_and_refuses_unknown_names() -> None:
    from opendiscourse_research.providers.govinfo_record import (
        GovInfoRecordClient,
        issues_in,
    )

    assert issues_in(_sitemap("CREC-2018-01-03-v164", "CREC-2018-01-03-v163", "CREC-2022-05-11-i79", ISSUE)) == [
        "CREC-2018-01-03-v163", "CREC-2018-01-03-v164", "CREC-2022-05-11-i79", ISSUE]
    assert issues_in(_sitemap("CREC-2025-03-11", "CREC-2025-03-11-i45", "CREC-2025-03-11-i46")) == ["CREC-2025-03-11"], "listed twice"
    with pytest.raises(ValueError, match="CREC-2030-01-03-x1"):
        issues_in(_sitemap(ISSUE, "CREC-2030-01-03-x1"))
    assert GovInfoRecordClient().issue_url("CREC-2022-05-11-i79").endswith("/CREC-2022-05-11-i79.zip")


class _TwoIssues(_FakeClient):
    """A day with two issues that print the same Daily Digest page; the pages of the second issue are its own otherwise."""

    names = (ISSUE, f"{ISSUE}-i2")

    def __init__(self, second: bytes) -> None:
        self.second, self.fetched = second, []

    def sitemap(self, year: int) -> bytes:
        return _sitemap(*self.names)

    def fetch_issue(self, issue: str) -> bytes:
        self.fetched.append(issue)
        if issue == ISSUE:
            return make_zip()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("mods.xml", MODS.replace(b"PgD7", b"PgS9"))
            z.writestr(f"html/{ISSUE}-pt1-PgE1-2.htm", self.second)
        return buf.getvalue()


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
@pytest.mark.parametrize("longer", [False, True])
def test_both_issues_of_a_day_are_loaded_and_the_fuller_page_stays(tmp_path: Path, longer: bool) -> None:
    from opendiscourse_research.data_checks import load_checks
    from opendiscourse_research.ingestion.govinfo_record import backfill

    [check] = [c for c in load_checks() if c.id == "congressional-record-complete"]
    client = _TwoIssues(HTML.replace(b"today", b"today again") if longer else HTML.replace(b"today", b"TODAY"))
    first = backfill(2024, 2024, client=client, retain_dir=tmp_path)  # type: ignore[arg-type]
    assert first["issues_loaded"] == 2
    assert backfill(2024, 2024, client=client, retain_dir=tmp_path)["issues_skipped"] == 2 and client.fetched == list(client.names)  # type: ignore[arg-type]
    with connect() as conn:
        pages = {r["source_key"]: r["issue"] for r in conn.execute("SELECT source_key, metadata->>'issue' AS issue FROM core.document WHERE document_type = %s", (DOCUMENT_TYPE,))}
        assert pages == {f"{ISSUE}-pt1-PgD7": ISSUE, f"{ISSUE}-pt1-PgS9": f"{ISSUE}-i2", f"{ISSUE}-pt1-PgE1-2": f"{ISSUE}-i2" if longer else ISSUE}
        problems = [tuple(r.values()) for r in conn.execute(check.sql)]
        assert ("2024", "the list of this year is not held") not in problems and ("2023", "the list of this year is not held") in problems
        conn.execute("UPDATE ingest.artifact SET status = 'failed' WHERE artifact_key = %s", (f"govinfo-crec/{ISSUE}-i2",))
        assert (f"{ISSUE}-i2", "listed by GovInfo, not loaded") in [tuple(r.values()) for r in conn.execute(check.sql)]
        conn.rollback()


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_a_fuller_page_without_its_text_does_not_stand_above_the_other_text(tmp_path: Path) -> None:
    from opendiscourse_research.ingestion.govinfo_record import backfill

    client = _TwoIssues(HTML.replace(b"today", b"today again"))
    client.names = (ISSUE,)
    backfill(2024, 2024, client=client, retain_dir=tmp_path)  # type: ignore[arg-type]
    run_connector(GovInfoRecordConnector(year=2024, limit=1, client=client, issues=[f"{ISSUE}-i2"]))
    with connect() as conn:
        page = conn.execute("SELECT metadata->>'issue' AS issue FROM core.document WHERE source_key = %s", (f"{ISSUE}-pt1-PgE1-2",)).fetchone()
    assert page == {"issue": ISSUE}


def _numbered(number: int) -> bytes:
    """An issue whose pages carry the heading GPO prints: volume and number."""
    buf = io.BytesIO(make_zip())
    with zipfile.ZipFile(buf, "a") as z:
        z.writestr("html/heading.htm", f"<pre>[Congressional Record Volume 170, Number {number} (Monday, January 1, 2024)]</pre>")
    return buf.getvalue()


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_a_break_in_the_issue_numbers_is_named_also_when_the_publishers_list_leaves_the_issue_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from opendiscourse_research.data_checks import load_checks
    from opendiscourse_research.ingestion import govinfo_record

    backfill = govinfo_record.backfill
    [check] = [c for c in load_checks() if c.id == "congressional-record-numbers"]
    day, unlisted, last = ISSUE, f"{ISSUE}-i2", f"{ISSUE}-i3"
    year = int(ISSUE[5:9])

    class Numbered(_TwoIssues):
        names = (day, last)

        def fetch_issue(self, issue: str) -> bytes:
            self.fetched.append(issue)
            return _numbered({day: 1, unlisted: 2, last: 3}[issue])

    def problems() -> list[str]:
        with connect() as conn:
            return [str(next(iter(row.values()))) for row in conn.execute(check.sql)]

    assert problems() == []
    backfill(year, year, client=Numbered(b""), retain_dir=tmp_path)  # type: ignore[arg-type]
    assert problems() == ["volume 170 number 2"]
    monkeypatch.setattr(govinfo_record, "UNLISTED", (unlisted, "CREC-1999-01-03-v1"))
    client = Numbered(b"")
    backfill(year, year, client=client, retain_dir=tmp_path)  # type: ignore[arg-type]
    assert client.fetched == [unlisted] and problems() == []
    with connect() as conn:  # an issue loaded before the number was kept
        conn.execute("UPDATE ingest.artifact SET metadata = metadata - 'number' - 'volume' WHERE artifact_key = %s", (f"govinfo-crec/{day}",))
        conn.commit()
    assert day in problems()
    backfill(year, year, client=client, retain_dir=tmp_path)  # type: ignore[arg-type]
    assert client.fetched == [unlisted] and problems() == [], "read from the kept file, not fetched again"
