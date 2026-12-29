"""Code of Federal Regulations: no text is lost, equal text is stored once, and a run resumes and refreshes."""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.bulk import register_local
from opendiscourse_research.ingestion.cfr import CfrConnector
from opendiscourse_research.ingestion.cfr_text import part_of, read_volume
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers.govinfo import RemoteZip

VOLUME = """<CFRDOC><AMDDATE>Dec. 20, 2024</AMDDATE><FMTR><TITLEPG><REVISED>Revised as of January 1, 2025</REVISED></TITLEPG></FMTR>
<TITLE><CHAPTER><PART><EAR>Pt. 1</EAR><HD SOURCE="HED">PART 1—GENERAL</HD><CONTENTS><SUBJECT>Scope.</SUBJECT></CONTENTS>
<AUTH><HD>Authority:</HD><P>5 U.S.C. 301.</P></AUTH><SOURCE><HD>Source:</HD><P>89 FR 1.</P></SOURCE>
<SUBPART><HD>Subpart A—First</HD>
<SECTION><SECTNO>§ 1.1</SECTNO><SUBJECT>Scope.</SUBJECT><P>(a) <E T="03">All</E> persons.</P>{extra}
<GPOTABLE><ROW><ENT>Lead</ENT><ENT>0.15</ENT></ROW></GPOTABLE><CITA>[89 FR 2]</CITA>
<SECTION><SECTNO>§ 1.2</SECTNO><SUBJECT>Inside.</SUBJECT><P>Nested.</P></SECTION><P>After.</P></SECTION>
<SECTION><SECTNO>§ 1.3</SECTNO><RESERVED>[Reserved]</RESERVED></SECTION></SUBPART>
<APPENDIX><HD>Appendix A to Part 1</HD><GPH><GID>ER01.001</GID></GPH></APPENDIX></PART></CHAPTER></TITLE>
<BMTR><P>Index</P></BMTR></CFRDOC>"""


def _volume(extra: str = "") -> bytes:
    return VOLUME.replace("{extra}", extra).encode()


def test_every_character_is_stored_or_counted() -> None:
    volume = read_volume(_volume())
    units = {unit.number or unit.heading: unit for unit in volume.units}
    assert volume.characters == volume.kept + sum(volume.left_out.values())
    assert set(volume.left_out) == {"FMTR", "EAR", "CONTENTS", "BMTR"}
    assert units["1.1"].body == "(a) All persons.\nLead | 0.15\nAfter."
    assert (units["1.1"].source_note, units["1.1"].part, units["1.2"].body) == ("[89 FR 2]", "1", "Nested.")
    assert units["1.3"].reserved and units["1.3"].body == ""
    assert (units["1"].authority, units["1"].source_note) == ("Authority:5 U.S.C. 301.", "Source:89 FR 1.")
    assert units["Appendix A to Part 1"].body == "[image ER01.001]"


@pytest.mark.parametrize(("subject", "number", "heading"), [
    ("§ 1.4 Burial allowance.", "1.4", "Burial allowance."), ("1.10 Purpose.", "1.10", "Purpose."),
    ("Table 1 to Subpart A of Part 1", None, "Table 1 to Subpart A of Part 1"), ("2.5 percent rule.", None, "2.5 percent rule."),
])
def test_a_number_printed_in_the_heading_is_read(subject: str, number: str | None, heading: str) -> None:
    """GovInfo leaves the number of some sections empty; only a number of the same part is taken from the heading."""
    volume = read_volume(_volume(f"<SECTION><SECTNO/><SUBJECT>{subject}</SUBJECT><P>Text.</P></SECTION>"))
    assert [(unit.number, unit.heading, unit.part) for unit in volume.units if unit.body == "Text."] == [(number, heading, "1")]
    assert volume.characters == volume.kept + sum(volume.left_out.values())


def test_presidential_documents_are_kept_apart() -> None:
    volume = read_volume(b"<CFRDOC><PROC><PRNO>1</PRNO></PROC><HD>First</HD><FP>Words.</FP><PROC><PRNO>2</PRNO></PROC><FP>More.</FP></CFRDOC>")
    assert [unit.body for unit in volume.units if unit.kind == "document"] == ["1\nFirst\nWords.", "2\nMore."]


@pytest.mark.parametrize(("number", "part"), [("1.100", "1"), ("101-9.4", "101-9"), ("52.212-4", "52"), ("60a.1", "60a"), (None, None)])
def test_the_part_follows_from_the_number(number: str | None, part: str | None) -> None:
    assert part_of(number) == part


class _GovInfo:
    """Two editions with one volume each."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.downloads, self.stamp = folder, 0, "Mon"
        self.files = {2024: {"title-1/CFR-2024-title1-vol1.xml": _volume()}, 2025: {"title-1/CFR-2025-title1-vol1.xml": _volume("<P>(b) New.</P>")}}
        self.listed_only: set[str] = set()

    def editions(self) -> list[int]:
        return sorted(self.files)

    def zip_info(self, edition: int) -> RemoteZip:
        return RemoteZip(edition, "cfr", f"https://example.gov/{edition}.zip", 1, self.stamp)

    def volumes(self, edition: int) -> frozenset[str]:
        return frozenset({Path(name).name for name in self.files[edition]} | self.listed_only)

    def download(self, spec: Any, *, overwrite: bool = False) -> Path:
        self.downloads += 1
        path = self.folder / f"{self.downloads}.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, content in self.files[int(spec.filename[4:8])].items():
                archive.writestr(name, content)
        return register_local(spec, path)

    def load(self, edition: int) -> dict[str, Any]:
        connector = CfrConnector(edition, client=self, downloader=self.download)  # type: ignore[arg-type]
        run_connector(connector)
        return connector.result


@pytest.fixture
def govinfo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_GovInfo]:
    monkeypatch.setattr(settings, "data_root", tmp_path / "data")
    with cloned_database():
        sync_inventory()
        yield _GovInfo(tmp_path)


def _query(statement: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(statement).fetchall()]


@pytest.mark.db
def test_equal_text_is_stored_once_and_a_change_shows_in_the_history(govinfo: _GovInfo) -> None:
    assert govinfo.load(2024)["complete"] and govinfo.load(2025)["complete"]
    assert _query("SELECT first_edition, last_edition FROM core.cfr_section_history WHERE number = '1.2'") == [(2024, 2025)]
    assert _query("SELECT first_edition, last_edition FROM core.cfr_section_history WHERE number = '1.1' ORDER BY 1") == [(2024, 2024), (2025, 2025)]
    assert _query("SELECT count(*) - count(DISTINCT sha256) FROM core.cfr_text") == [(0,)]


@pytest.mark.db
def test_an_unchanged_edition_is_not_fetched_again_and_a_new_one_replaces_it(govinfo: _GovInfo) -> None:
    govinfo.load(2025)
    assert govinfo.load(2025)["volumes_saved"] == 0 and govinfo.downloads == 1
    govinfo.stamp, govinfo.files[2025] = "Tue", {"title-1/CFR-2025-title1-vol2.xml": _volume()}
    result = govinfo.load(2025)
    assert (result["volumes_stored"], result["volumes_saved"], result["complete"], govinfo.downloads) == (1, 1, True, 2)
    assert _query("SELECT volume FROM core.cfr_volume") == [(2,)]
    assert _query("SELECT count(*) FROM core.cfr_text WHERE body LIKE '%New.%'") == [(0,)]


@pytest.mark.db
def test_a_damaged_or_missing_volume_is_reported_and_the_rest_is_kept(govinfo: _GovInfo) -> None:
    govinfo.files[2025]["title-2/CFR-2025-title2-vol1.xml"] = b"<CFRDOC><P>cut"
    govinfo.listed_only = {"CFR-2025-title3-vol1.xml"}
    result = govinfo.load(2025)
    assert (result["complete"], result["volumes_stored"], len(result["failed"]), result["listed_but_not_in_zip"]) == (False, 1, 1, ["CFR-2025-title3-vol1.xml"])
    assert _query("SELECT status FROM ingest.run ORDER BY started_at DESC LIMIT 1") == [("partial",)]


@pytest.mark.db
@pytest.mark.parametrize(("content", "complete"), [(_volume("<P>(b) New.</P>"), True), (_volume("<P>(b) Other.</P>"), False)])
def test_a_file_without_a_volume_number_may_only_repeat_another(govinfo: _GovInfo, content: bytes, complete: bool) -> None:
    """GovInfo's edition of 1997 holds volume 7 of title 21 a second time as ``CFR-1997-title21-vol.xml``."""
    nameless = "CFR-2025-title1-vol.xml"
    govinfo.files[2025][f"title-1/{nameless}"] = content
    result = govinfo.load(2025)
    assert (result["complete"], result["volumes_stored"]) == (complete, 1)
    assert (result["repeated_files"], result["unknown_files"]) == (([nameless], []) if complete else ([], [nameless]))
    assert _query("SELECT rows_parsed FROM ingest.run_target WHERE target = 'core.cfr_volume'") == [(1 if complete else 2,)]


def test_an_unpublished_year_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="2024 to 2025"):
        CfrConnector(1990, client=_GovInfo(tmp_path)).discover(None)  # type: ignore[arg-type]
