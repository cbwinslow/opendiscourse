"""Laws as passed: no text is lost, margin notes stay out of the sentence, and a file is replaced as a whole."""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.bulk import register_local
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.law_text import read_date, read_laws
from opendiscourse_research.ingestion.laws import CORRECTIONS_PATH, LawsConnector, correct_numbers
from opendiscourse_research.providers.govinfo import (
    GovInfoError,
    GovInfoLaws,
    LawPackage,
)

LAW = """<pLaw xmlns="http://schemas.gpo.gov/xml/uslm"><meta><type>Public Law</type><docNumber>{number}</docNumber><congress>98</congress><rights>free</rights>
<approvedDate>1983-10-13</approvedDate><citableAs>Public Law 98-{number}</citableAs><title>An act</title></meta>
<main><longTitle><docTitle>An Act</docTitle></longTitle><section><num value="1">SEC. 1.</num><heading>Short title.</heading>
<content>None of the<sidenote><p>42 USC 1.</p></sidenote> funds under <ref href="/us/usc/t42/s1">section 1</ref> {words}<page identifier="/us/stat/97/816">816</page>:
<quotedContent><section><num value="9">Sec. 9.</num><content>Quoted.</content></section></quotedContent></content></section>
<action>Approved.</action></main><legislativeHistory><p>May 12, passed.</p></legislativeHistory></pLaw>"""


def _law(number: int = 1, words: str = "is taxed") -> str:
    return LAW.replace("{number}", str(number)).replace("{words}", words)


def _volume(*laws: str) -> bytes:
    return ('<statutesAtLarge xmlns="http://schemas.gpo.gov/xml/uslm"><preface><p>List of laws</p></preface><main><page identifier="/us/stat/97/815">815</page>'
            "<collection><component>" + "</component><component>".join(laws) + "</component></collection></main><backMatter><p>Index</p></backMatter></statutesAtLarge>").encode()


def test_pieces_margin_notes_and_references() -> None:
    content = read_laws(_volume(_law()))
    assert content.characters == content.kept + sum(content.left_out.values())
    assert [one.kind for one in content.documents] == ["preface", "law", "backMatter"]
    law = content.documents[1]
    assert (law.law_number, law.page, [one.kind for one in law.pieces]) == ("98-1", "815", ["text", "section", "text", "history"])
    section = law.pieces[1]
    assert (section.number, section.heading, section.margin_notes, section.references) == ("1", "Short title.", "42 USC 1.", [("/us/usc/t42/s1", "section 1", False)])
    assert section.body.startswith("None of the funds under section 1 is taxed") and section.body.endswith("Sec. 9. Quoted.")


def test_notes_page_numbers_and_references_in_a_heading() -> None:
    heading = 'Changes<sidenote><p>5 USC 552.</p></sidenote> to <ref href="/us/usc/t5/s552">section 552</ref><page identifier="/us/stat/97/817">817</page> of title 5.'
    content = read_laws(_volume(_law().replace("Short title.", heading)))
    section = content.documents[1].pieces[1]
    assert (section.heading, section.references[0]) == ("Changes to section 552 of title 5.", ("/us/usc/t5/s552", "section 552", False))
    assert section.margin_notes == "5 USC 552.\n42 USC 1." and section.body.startswith("None of the funds")
    assert content.characters == content.kept + sum(content.left_out.values())


@pytest.mark.parametrize(("printed", "day"), [("1983-11-30", date(1983, 11, 30)), ("February 8, 2019", date(2019, 2, 8)), ("Sept. 24, 1862", date(1862, 9, 24)), ("1789", None), (None, None)])
def test_dates_as_printed(printed: str | None, day: date | None) -> None:
    assert read_date(printed) == day


def test_the_listing_names_file_and_pictures() -> None:
    def send(_method: str, url: str) -> httpx.Response:
        one = {"folder": False, "formattedLastModifiedTime": "22-Sep-2025 21:29"}
        files = [{**one, "name": "STATUTE-61.xml", "link": "x", "size": 5}, {**one, "name": "STATUTE-61-graphics.zip", "link": "p", "size": 7}] if url.endswith("/61") else [{**one, "name": "other.xml", "link": "x", "size": 1}]
        return httpx.Response(200, json={"files": files}, request=httpx.Request("GET", url))

    client = GovInfoLaws(send=send, pace_seconds=0)
    assert client.volume(61) == LawPackage("STATUTE-61", "x", 5, "22-Sep-2025 21:29", volume=61, pictures=("p", 7))
    with pytest.raises(GovInfoError, match="STATUTE-62.xml is not listed"):
        client.volume(62)


def test_a_reviewed_number_replaces_a_wrong_one(tmp_path: Path) -> None:
    """GovInfo prints Public Law 103-300 as 103-800, and one volume can hold several such laws."""
    laws = [_law(1), _law(3).replace("An act", "A bridge"), _law(3).replace("An act", "A road")]
    content = read_laws(_volume(*laws))
    listed = tmp_path / "numbers.yaml"
    listed.write_text("""corrections:
  - {file: STATUTE-97, type: Public Law, published: 98-3, number: 98-2, title_has: bridge}
  - {file: STATUTE-97, type: Public Law, published: 98-9, number: 98-8, title_has: bridge}
  - {file: STATUTE-98, type: Public Law, published: 98-1, number: 98-7, title_has: act}
""")
    assert correct_numbers("STATUTE-97", [(None, content)], listed) == ["Public Law 98-8"]
    found = [(one.law_number, one.first("docNumber")) for one in content.documents if one.kind == "law"]
    assert found == [("98-1", "1"), ("98-2", "3"), ("98-3", "3")]


def test_the_reviewed_numbers_are_complete() -> None:
    entries = yaml.safe_load(CORRECTIONS_PATH.read_text(encoding="utf-8"))["corrections"]
    assert len({(one["type"], one["number"]) for one in entries}) == len(entries)
    assert all(one["evidence"] in ("bill", "place", "title") and ("bill" in one) == (one["evidence"] == "bill") and one["published"] != one["number"] for one in entries)


class _Files:
    """Downloads from memory."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.count, self.content = folder, 0, {"STATUTE-97.xml": _volume(_law(1), _law(2)), "STATUTE-97-graphics.zip": b"picture"}

    def download(self, spec: Any, *, overwrite: bool = False) -> Path:
        self.count += 1
        path = self.folder / f"{self.count}-{spec.filename}"
        if spec.filename.startswith("PLAW"):
            with zipfile.ZipFile(path, "w") as archive:
                for number in (10, 2):
                    archive.writestr(f"PLAW-98publ{number}.xml", _law(number))
        else:
            path.write_bytes(self.content[spec.filename])
        return register_local(spec, path)

    def load(self, package: LawPackage) -> dict[str, Any]:
        connector = LawsConnector(package, downloader=self.download)
        run_connector(connector)
        return connector.result


VOLUME = LawPackage("STATUTE-97", "https://example.gov/STATUTE-97.xml", 1, "Mon", volume=97, pictures=("https://example.gov/STATUTE-97-graphics.zip", 1))
SINGLE = LawPackage("PLAW-98-public", "https://example.gov/PLAW-98-public.zip", 1, "Mon", congress=98)


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Files]:
    monkeypatch.setattr(settings, "data_root", tmp_path / "data")
    with cloned_database():
        sync_inventory()
        yield _Files(tmp_path)


def _query(statement: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(statement).fetchall()]


@pytest.mark.db
def test_a_law_in_both_collections_is_shown_once_from_the_bound_volume(files: _Files) -> None:
    files.load(SINGLE)
    files.load(VOLUME)
    assert _query("SELECT law_number, file, citation FROM core.public_law ORDER BY 1") == [("98-1", "STATUTE-97", "97 Stat. 815"), ("98-10", "PLAW-98-public", None), ("98-2", "STATUTE-97", "97 Stat. 816")]
    assert _query("SELECT count(*) FROM core.law_reference WHERE target LIKE '/us/usc/t42/%'") == [(4,)]


@pytest.mark.db
def test_an_unchanged_file_is_not_fetched_again_and_a_new_one_replaces_it(files: _Files) -> None:
    assert files.load(VOLUME)["saved"] and not files.load(VOLUME)["saved"]
    assert files.count == 2
    files.content["STATUTE-97.xml"] = _volume(_law(1, "is free"))
    assert files.load(replace(VOLUME, last_modified="Tue"))["saved"]
    assert _query("SELECT count(*), bool_and(body LIKE '%is free%') FROM core.law_piece WHERE kind = 'section'") == [(1, True)]


@pytest.mark.db
def test_a_damaged_new_file_leaves_the_loaded_one(files: _Files) -> None:
    files.load(VOLUME)
    files.content["STATUTE-97.xml"] = b"<statutesAtLarge><p>cut"
    with pytest.raises(ValueError, match="STATUTE-97"):
        files.load(replace(VOLUME, last_modified="Tue"))
    assert _query("SELECT count(*) FROM core.law_document WHERE kind = 'law'") == [(2,)]
