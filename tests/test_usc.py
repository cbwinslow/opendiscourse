"""The U.S. Code: both formats are read without loss, equal texts are stored once, and a title that fails leaves the others alone."""

from __future__ import annotations

import hashlib
import io
import zipfile
import zlib
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.data_checks import load_checks
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.bulk import ArtifactSpec, register_local
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.usc import UscConnector
from opendiscourse_research.ingestion.usc_text import Title, read_edition, read_release
from opendiscourse_research.providers.govinfo import GovInfoError
from opendiscourse_research.providers.uscode import Pages, Release, RemoteFile, UsCode

RELEASE = """<uscDoc xmlns="http://xml.house.gov/schemas/uslm/1.0" xmlns:dc="http://purl.org/dc/elements/1.1/" identifier="/us/usc/t42"><meta><dc:title>Title 42</dc:title><docNumber>42</docNumber></meta>
<main><title identifier="/us/usc/t42"><num value="42">Title 42—</num><heading>HEALTH</heading><chapter identifier="/us/usc/t42/ch1"><num value="1">CHAPTER 1—</num><heading>SERVICE</heading>
<section identifier="/us/usc/t42/s1"><num value="1">§ 1.</num><heading> Right</heading><content><p>Every person {words} under <ref href="/us/usc/t5/s552">section 552 of title 5</ref>.</p></content>
<sourceCredit>(R.S. § 1979.)</sourceCredit><notes><note topic="amendments"><heading>Amendments</heading><p>1996—Inserted words.</p></note></notes></section>
<section status="repealed" identifier="/us/usc/t42/s2"><num value="2">[§ 2.</num><heading> Repealed.]</heading></section></chapter></title></main></uscDoc>"""
EDITION = """<html><head><title>U.S.C. Title 42 <!-- AUTHORITIES-PUBLICATION-YEAR:1994 --> </title></head><body><span>42 U.S.C.</span>
<!-- documentid:42_ currentthrough:19950104 --><!-- itempath:/420 --><!-- field-start:structuralhead --><h1>TITLE 42&mdash;HEALTH</h1><!-- field-end:structuralhead -->
<!-- documentid:42_-ch1 currentthrough:19950104 --><!-- itempath:/420/CHAPTER 1 --><!-- field-start:structuralhead --><h3>CHAPTER 1&mdash;SERVICE</h3><!-- field-end:structuralhead -->
<!-- documentid:42_-ch1-General_Matters currentthrough:19950104 --><!-- itempath:/420/CHAPTER 1/General Matters --><!-- field-start:structuralhead --><h3>General Matters</h3><!-- field-end:structuralhead -->
<!-- documentid:42_1 usckey:42 currentthrough:19950104 --><!-- itempath:/420/CHAPTER 1/General Matters/Sec. 1 --><!-- field-start:head --><h3>&sect;1. Right</h3><!-- field-end:head -->
<!-- field-start:statute --><p>Every person {words}.</p><!-- field-end:statute --><!-- field-start:sourcecredit --><p>(R.S. &sect;1979.)</p><!-- field-end:sourcecredit -->
<!-- field-start:notes --><!-- field-start:amendment-note --><h4>Amendments</h4><p>1996&mdash;Inserted words.</p><!-- field-end:amendment-note --><!-- field-end:notes --></body></html>"""


def _accounted(title: Title) -> bool:
    return title.characters == title.kept + sum(title.left_out.values())


def test_a_release_gives_sections_notes_and_addresses() -> None:
    title = read_release(RELEASE.replace("{words}", "is liable").encode())
    assert _accounted(title)
    first, second = (one for one in title.units if one.kind == "section")
    assert (first.title, first.number, first.identifier, first.heading, title.units[(first.parent or 0) - 1].heading) == ("42", "1", "/us/usc/t42/s1", "Right", "SERVICE")
    assert first.text.body == "Every person is liable under section 552 of title 5."
    assert first.text.references == [("/us/usc/t5/s552", "section 552 of title 5")]
    assert (first.credit.body, [(one.topic, one.heading, one.text.body) for one in first.notes]) == ("(R.S. § 1979.)", [("amendments", "Amendments", "1996—Inserted words.")])
    assert (second.status, second.text.body) == ("repealed", "")


def test_a_yearly_edition_gives_the_same_pieces() -> None:
    title = read_edition(EDITION.replace("{words}", "is liable").encode())
    assert _accounted(title), "comments inside <title> are not text"
    assert title.current_through == date(1995, 1, 4)
    assert [(one.kind, one.number, one.heading) for one in title.units] == [("title", "42", "TITLE 42—HEALTH"), ("chapter", "1", "CHAPTER 1—SERVICE"), ("other", None, "General Matters"), ("section", "1", "§1. Right")]
    section = title.units[-1]
    assert (section.identifier, section.parent, section.text.body, section.credit.body) == ("/us/usc/t42/s1", 3, "Every person is liable.", "(R.S. §1979.)")
    assert [(one.topic, one.heading, one.text.body) for one in section.notes] == [("amendment", "Amendments", "1996—Inserted words.")]


def test_less_than_signs_and_tags_inside_addresses_are_counted_right() -> None:
    title = read_edition(EDITION.replace("{words}", 'uses <500 and < = 70 gallons <a href="#1<sup>1</sup>_1" name="x">1</a>').encode())
    assert _accounted(title)
    assert title.units[-1].text.body == "Every person uses <500 and < = 70 gallons 1."


@pytest.mark.parametrize("cut", ["<!-- field-end:head -->", "<!-- field-end:statute -->"])
def test_a_page_whose_pieces_do_not_close_is_refused(cut: str) -> None:
    with pytest.raises(ValueError):
        read_edition(EDITION.replace(cut, "").encode())


def _client(pages: dict[str, str]) -> UsCode:
    def send(_method: str, url: str) -> httpx.Response:
        return httpx.Response(200 if url in pages else 404, text=pages.get(url, ""), request=httpx.Request("GET", url))

    return UsCode(send=send, pace_seconds=0)


def test_the_current_and_earlier_releases_are_listed() -> None:
    page = 'current through Public Law 119-162 (December 17, 2026), except <a href="download/releasepoints/us/pl/119/162not155/xml_uscAll@119-162not155.zip">'
    prior = '<a class="releasepoint" href="download/119-154.html">Public Law 119-154 (December 2, 2026), affecting titles 16, 34.</a>'
    root = "https://uscode.house.gov"
    found = _client({f"{root}/download.html": page, f"{root}/priorreleasepoints.html": prior}).releases()
    assert found == [Release(119, "162not155", date(2026, 12, 17)), Release(119, "154", date(2026, 12, 2))]
    with pytest.raises(GovInfoError, match="were not found"):
        _client({f"{root}/download.html": "Page Not Found", f"{root}/priorreleasepoints.html": prior}).releases()


NAME = "USCODE-2010-title28"
FOLDER = f"https://www.govinfo.gov/content/pkg/{NAME}/html/"


def _title(record: list[str], zipped: dict[str, bytes], size: int = 5, *, ranges: bool = True) -> Pages:
    """What is found of a title, given the names in its record and the files in its zip."""
    objects = "".join(f"<object><size>{size}</size><messageDigest>{'A' * 64}</messageDigest><originalName>{file}</originalName></object>" for file in record)
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w") as archive:
        for file, content in zipped.items():
            archive.writestr(f"{NAME}/html/{file}.htm", content)
    content = held.getvalue()

    def ranged(url: str, first: int, last: int) -> httpx.Response:
        headers = {"content-range": f"bytes {first}-{last}/{len(content)}"}
        return httpx.Response(206 if ranges else 200, content=content[first : last + 1], headers=headers, request=httpx.Request("GET", url))

    def send(_method: str, url: str) -> httpx.Response:
        return httpx.Response(200, text=f"<premis>{objects}</premis>", request=httpx.Request("GET", url))

    return UsCode(send=send, pace_seconds=0, ranged=ranged).pages(NAME)


def test_the_list_in_the_zip_decides_about_the_appendix() -> None:
    main = RemoteFile(f"{FOLDER}{NAME}.htm", 5, "a" * 64)
    assert _title([f"{NAME}.htm", f"{NAME}.pdf"], {}) == Pages({NAME: main})
    found = _title([f"{NAME}.htm", f"{NAME}.pdf", f"{NAME}-app.htm", f"{NAME}-app.pdf"], {f"{NAME}-app": b"text"})
    assert found == Pages({NAME: main, f"{NAME}-app": RemoteFile(f"{FOLDER}{NAME}-app.htm", 4, None, zlib.crc32(b"text"))})
    unlisted = _title([f"{NAME}.htm", f"{NAME}-app.pdf"], {f"{NAME}-app": b"text"})
    assert unlisted.text.keys() == {NAME, f"{NAME}-app"} and not unlisted.only_pdf
    nameless = _title([f"{NAME}.htm", "USCODE-2010-title-app.htm"], {"USCODE-2010-title-app": b"text"})
    assert nameless.text[f"{NAME}-app"].url == f"{FOLDER}USCODE-2010-title-app.htm"


def test_a_title_without_a_whole_page_is_taken_in_its_largest_pieces() -> None:
    pieces = ["-front", "-toc", "-chap1", "-chap1-front", "-chap1-sec1", "-chap1-dup2", "-chap10", "-app", "-app-rule1"]
    found = _title([f"{NAME}.pdf"], {f"{NAME}{piece}": b"text" for piece in pieces})
    assert [name.removeprefix(NAME) for name in found.text] == ["-front", "-toc", "-chap1", "-chap1-dup2", "-chap10"]
    broken = _title([f"{NAME}.htm", f"{NAME}-app.htm"], {f"{NAME}-app": b"cut", f"{NAME}-app-dup1": b"one", f"{NAME}-app-dup2": b"two"}, size=900)
    assert [name.removeprefix(NAME) for name in broken.text] == ["", "-app", "-app-dup1", "-app-dup2"]


def test_what_is_only_pdf_is_named_and_a_bad_answer_is_an_error() -> None:
    assert _title([f"{NAME}.pdf"], {}) == Pages({}, (NAME,))
    assert _title([f"{NAME}.htm", ".pdf"], {}).only_pdf == (f"{NAME}-unnamed",)
    for record in ([], [f"{NAME}-app.htm"], [f"{NAME}.htm", f"{NAME}-app.htm"], [f"{NAME}.htm", "USCODE-2010-title29.htm"]):
        with pytest.raises(GovInfoError):
            _title(record, {})
    with pytest.raises(GovInfoError, match="did not send bytes"):
        _title([f"{NAME}.pdf"], {}, ranges=False)


def test_the_opening_of_a_title_in_pieces_is_its_title() -> None:
    page = '<html><head><title>U.S.C. Title 9 - ARBITRATION &amp; MORE</title></head><body><span>Front Matter</span><!-- field-start:notes --><!-- field-start:amendment-note --><h4>Amendments</h4><p>1990.</p><!-- field-end:amendment-note --><!-- field-end:notes --></body></html>'
    title = read_edition(page.encode())
    assert [(one.kind, one.identifier, one.heading, [note.text.body for note in one.notes]) for one in title.units] == [("title", "/us/usc/t9", "TITLE 9—ARBITRATION & MORE", ["1990."])]
    assert title.characters == title.kept + sum(title.left_out.values())


def test_repeated_section_numbers_of_an_appendix_get_no_address() -> None:
    act = "<!-- documentid:5a_1 currentthrough:20240103 --><!-- itempath:/051/ACT {n}/Sec. 1 --><!-- field-start:statute --><p>Words {n}</p><!-- field-end:statute -->"
    title = read_edition("".join(act.replace("{n}", str(n)) for n in (1, 2)).encode())
    assert [(one.title, one.number, one.identifier) for one in title.units] == [("5A", "1", None), ("5A", "1", None)]


def test_an_appendix_without_its_title_in_the_paths_and_with_zero_characters() -> None:
    page = "<!-- documentid:28a_ currentthrough:19990105 --><!-- itempath:/281 --><p>Top</p>\x00<!-- documentid:28a_-JUDICIAL_PERSONNEL --><!-- itempath:/JUDICIAL PERSONNEL --><p>Words\x00</p>\n"
    assert [(one.kind, one.identifier, one.text.body) for one in read_edition(page.encode()).units] == [("title", "/us/usc/t28a", "Top"), ("other", None, "Words")]


class _Publisher(UsCode):
    """Both publishers, from memory."""

    def __init__(self, folder: Path) -> None:
        super().__init__(pace_seconds=0)
        self.folder, self.content, self.changed, self.downloads, self.asked = folder, {}, {}, 0, 0
        self.only_pdf: set[str] = set()

    def put(self, name: str, content: bytes, changed: str = "Mon") -> None:
        self.content[name], self.changed[name] = content, changed

    def release_zip(self, release: Release) -> RemoteFile:
        path = self.folder / "release.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("usc42.xml", self.content[release.name])
        self.content["zip"] = path.read_bytes()
        return RemoteFile("https://uscode.house.gov/zip", len(self.content["zip"]), None, self.changed[release.name])

    def titles(self, year: int) -> dict[str, str]:
        return {name: changed for name, changed in self.changed.items() if name.startswith(f"USCODE-{year}") and not name.endswith("-app")}

    def pages(self, name: str) -> Pages:
        self.asked += 1
        files = {file: content for file, content in self.content.items() if file in (name, f"{name}-app")}
        text = {file: RemoteFile(f"https://www.govinfo.gov/{file}", len(content), None if file.endswith("-app") else hashlib.sha256(content).hexdigest(), zlib.crc32(content)) for file, content in files.items() if file not in self.only_pdf}
        return Pages(text, tuple(files.keys() - text.keys()))

    def download(self, spec: ArtifactSpec, *, overwrite: bool = False) -> Path:
        self.downloads += 1
        path = self.folder / f"{self.downloads}-{Path(spec.filename).name}"
        path.write_bytes(self.content["zip" if spec.filename.endswith(".zip") else path.stem.split("-", 1)[1]])
        return register_local(spec, path)

    def load(self, edition: int | Release) -> dict[str, Any]:
        connector = UscConnector(edition, client=self, downloader=self.download)
        run_connector(connector)
        return connector.result


@pytest.fixture
def publisher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Publisher]:
    monkeypatch.setattr(settings, "data_root", tmp_path / "data")
    with cloned_database():
        sync_inventory()
        yield _Publisher(tmp_path)


def _query(statement: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(statement).fetchall()]


def _page(words: str) -> bytes:
    return EDITION.replace("{words}", words).encode()


@pytest.mark.db
def test_an_unchanged_text_is_stored_once_and_a_change_shows_in_the_history(publisher: _Publisher) -> None:
    for year, words in ((1994, "is liable"), (1995, "is liable"), (1996, "is free")):
        publisher.put(f"USCODE-{year}-title42", _page(words))
        assert publisher.load(year)["complete"]
    assert _query("SELECT first_edition, last_edition, editions FROM core.us_code_section_history WHERE identifier = '/us/usc/t42/s1' ORDER BY 1") == [("1994", "1995", 2), ("1996", "1996", 1)]
    assert _query("SELECT count(*) FROM core.usc_text WHERE body LIKE 'Every person%'") == [(2,)]
    assert _query("SELECT as_of FROM core.usc_edition WHERE edition = '1994'") == [(date(1995, 1, 4),)]


@pytest.mark.db
def test_the_newest_release_is_the_current_code(publisher: _Publisher) -> None:
    old, new = Release(119, "99", date(2026, 7, 1)), Release(119, "154", date(2026, 12, 2))
    for release, words in ((new, "is free"), (old, "is liable")):
        publisher.put(release.name, RELEASE.replace("{words}", words).encode())
        assert publisher.load(release)["complete"]
    assert _query("SELECT edition, number, status, body FROM core.us_code_section ORDER BY number") == [("119-154", "1", None, "Every person is free under section 552 of title 5."), ("119-154", "2", "repealed", None)]
    assert _query("SELECT count(*) FROM core.usc_text_reference WHERE target = '/us/usc/t5/s552'") == [(2,)]


@pytest.mark.db
def test_a_rerun_asks_only_for_what_changed_and_drops_texts_nobody_uses(publisher: _Publisher) -> None:
    name = "USCODE-1994-title42"
    publisher.put(name, _page("is liable"))
    publisher.load(1994)
    assert publisher.load(1994)["files_saved"] == 0
    publisher.put(name, _page("is liable"), "Tue")  # another part of the publisher's package changed, not this page
    assert (publisher.load(1994)["files_saved"], publisher.downloads) == (0, 1)
    publisher.put(name, _page("is free"), "Wed")
    assert (publisher.load(1994)["files_saved"], publisher.downloads) == (1, 2)
    assert _query("SELECT body FROM core.usc_text WHERE body LIKE 'Every person%'") == [("Every person is free.",)]


def _damaged(publisher: _Publisher) -> None:
    publisher.put("USCODE-1994-title42", b"<html>cut", "Tue")


def _wrong_checksum(publisher: _Publisher) -> None:
    publisher.put("USCODE-1994-title42", _page("is free"), "Tue")
    right = publisher.pages
    publisher.pages = lambda name: Pages({name: RemoteFile("https://www.govinfo.gov/x", len(publisher.content[name]), "0" * 64)}) if name.endswith("42") else right(name)  # type: ignore[method-assign]


@pytest.mark.db
@pytest.mark.parametrize("spoil", [_damaged, _wrong_checksum])
def test_a_title_that_fails_keeps_its_older_rows_and_the_others_load(publisher: _Publisher, spoil: Callable[[_Publisher], None]) -> None:
    publisher.put("USCODE-1994-title42", _page("is liable"))
    publisher.load(1994)
    spoil(publisher)
    publisher.put("USCODE-1994-title43", _page("is new"))
    for _again in range(2):  # a bad file is not taken for a good one the next time
        result = publisher.load(1994)
        assert (result["complete"], len(result["failed"]), result["files_stored"]) == (False, 1, 2)
    assert _query("SELECT count(*) FROM core.usc_unit JOIN core.usc_text USING (text_id) WHERE body = 'Every person is liable.'") == [(1,)]


@pytest.mark.db
def test_a_title_that_exists_only_as_pdf_is_named(publisher: _Publisher) -> None:
    publisher.put("USCODE-2010-title12", b"")
    publisher.put("USCODE-2010-title42", _page("is liable"))
    publisher.only_pdf = {"USCODE-2010-title12"}
    result = publisher.load(2010)
    assert (result["complete"], result["only_pdf"], result["files_stored"]) == (True, ["USCODE-2010-title12"], 1)
    assert _query("SELECT files_listed, only_pdf FROM core.usc_edition") == [(1, ["USCODE-2010-title12"])]


@pytest.mark.db
def test_an_appendix_is_loaded_beside_its_title_and_asked_for_only_once(publisher: _Publisher) -> None:
    name = "USCODE-2010-title42"
    publisher.put(name, _page("is liable"))
    publisher.content[f"{name}-app"] = _page("is in the appendix")
    assert (publisher.load(2010)["files_stored"], publisher.asked) == (2, 1)
    again = publisher.load(2010)
    assert (again["complete"], again["files_saved"], publisher.asked, publisher.downloads) == (True, 0, 1, 2)
    assert _query("SELECT file FROM core.usc_file ORDER BY 1") == [(name,), (f"{name}-app",)]


@pytest.mark.db
def test_a_title_enacted_later_is_no_gap_of_the_first_year(publisher: _Publisher) -> None:
    """1994 has no year before it, so only a title of the next two years counts as missing there, not title 51 of 2010."""
    for year, titles in {1994: (42,), 1995: (7, 42), 2009: (42,), 2010: (7, 42, 51)}.items():
        for title in titles:
            publisher.put(f"USCODE-{year}-title{title}", _page("is liable"))
        assert publisher.load(year)["complete"]
    sql = next(check.sql for check in load_checks() if check.id == "us-code-titles-absent")
    assert [item for item, _ in _query(sql)] == ["1994 title7", "2009 title7"]
