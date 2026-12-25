# ruff: noqa: F811
"""Older area tables: sequence files, two spellings of a missing figure, Puerto Rico's own tables, proof before commit."""

from __future__ import annotations

import shutil
import zipfile
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import pytest

pytest.importorskip("duckdb", reason="needs the ingest extra")

from test_acs_areas import _package as later_package
from test_acs_areas import (
    _rows,
    database,  # noqa: F401 (a fixture)
)

from opendiscourse_research.artifact_storage import retained_path
from opendiscourse_research.files import DamagedFileError, combine, members
from opendiscourse_research.ingestion import acs_areas as aa
from opendiscourse_research.ingestion import acs_sequences as sq
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.repositories.legislation import register_artifact

STATES = ["us", "pr", *(a + b for a, b in zip("aaaaccccddfghhiiiikklmmmmmmmmnnnnnnnnoooprsssttuvvwwww", "klrzaotecelaiadlnsyaadeinostcdehjmvyhkrraicdnxttaiavy", strict=False))]
STATES = [*dict.fromkeys(STATES)][:52] + ["zz"]  # 53 different two-letter names; only the first three hold rows
LIST = """File ID,Table ID,Sequence Number,Line Number,Start Position,Total Cells in Table,Total Cells in Sequence,Table Title,Subject Area
ACSSF,B01002,1,.,7,2 CELLS,.,MEDIAN AGE,Age-Sex
ACSSF,B01002,1,.,.,,.,Universe:  Total population,
ACSSF,B01002,1,0.5,.,,.,Median age --,
ACSSF,B01002,1,1,.,,.,Total:,
ACSSF,B01002,1,2,.,,.,Male,
ACSSF,B05002,1,.,9,1 CELL,.,PLACE OF BIRTH,Foreign Birth
ACSSF,B05002,1,.,.,,.,Universe:  Total population,
ACSSF,B05002,1,1,.,,.,Total:,
ACSSF,B24010,1,.,10,1 CELL,.,SEX BY OCCUPATION,Work
ACSSF,B24010,1,.,.,,.,Universe:  Employed people,
ACSSF,B24010,1,1,.,,.,Total:,
ACSSF,C05001,1,.,11,1 CELL,.,PLACE OF BIRTH BY AGE,Foreign Birth
ACSSF,C05001,1,.,.,,.,Universe:  Total population,
ACSSF,C05001,1,1,.,,.,Total:,
ACSSF,B24010,2,.,7,2 CELLS,.,SEX BY OCCUPATION,Work
ACSSF,B24010,2,.,.,,.,Universe:  Employed people,
ACSSF,B24010,2,2,.,,.,Male:,
ACSSF,B24010,2,3,.,,.,Female:,
ACSSF,C05001,3,.,7,1 CELL,.,PLACE OF BIRTH BY AGE,Foreign Birth
ACSSF,C05001,3,.,.,,.,Universe:  Total population,
ACSSF,C05001,3,1,.,,.,Total:,
ACSSF,B05002,3,.,8,1 CELL,.,PLACE OF BIRTH,Foreign Birth
ACSSF,B05002,3,.,.,,.,Universe:  Total population,
ACSSF,B05002,3,1,.,,.,Total:,
"""
ABSENT = frozenset({("C05001", 3)})
#: state, record -> cells of sequences 1, 2 and 3, estimates then margins
NUMBERS = {
    ("us", "0000001"): (("36.8,35.4,307006556,140602470,11", "0.1,.,0,137182,1"), ("73606852,66995618", "87227,86730"), None),
    ("us", "0000187"): ((".,.,,70,", ".,.,,9,"), ("40,30", "5,6"), None),
    ("ak", "0000001"): (("32.8,31.9,698473,333464,12", "0.2,0.3,0,5937,2"), ("175692,157772", "4063,3628"), None),
    ("pr", "0000001"): ((",,,1202367,", ",,,10592,"), ("639977,562390", "8798,8148"), ("3967288", "0")),
}
PLACES = {("us", "0000001"): ("010", "00", "", "United States"), ("us", "0000187"): ("310", "00", "10180", "Abilene, TX Metro Area"),
          ("ak", "0000001"): ("040", "00", "02", "Alaska"), ("pr", "0000001"): ("040", "00", "72", "Puerto Rico; Añasco")}


def _place(state: str, record: str, comma: bool) -> str:
    level, component, code, name = PLACES[state, record]
    known = {"fileid": "ACSSF", "stusab": state.upper(), "sumlevel": level, "component": component, "logrecno": record,
             "state": code if level == "040" else "", "geo_id": f"{level}{component}US{code}", "name": name}
    cells = [(known.get(n, "") if n != "blank" else "", w) for n, w in sq.PLACE_LAYOUT]
    return ",".join(f'"{c}"' if "," in c else c for c, _ in cells) if comma else "".join(c.ljust(w) for c, w in cells).rstrip()


def _older(folder: Path, year: int = 2009, *, numbers: dict[tuple[str, str], tuple[tuple[str, str] | None, ...]] | None = None, table_list: str = LIST, drop: tuple[str, str] | None = None) -> None:
    folder.mkdir(exist_ok=True)
    numbers = numbers or NUMBERS
    names = sq.SequenceTablesConnector(year, window=1)._wanted()
    with zipfile.ZipFile(folder / names["data"], "w") as out:
        for state in STATES:
            rows = [key for key in PLACES if key[0] == state]
            for comma in (False, True) if year > 2009 else (False,):
                text = "".join(_place(*key, comma) + "\n" for key in rows)
                out.writestr(f"g{year}1{state}.{'csv' if comma else 'txt'}", text.encode("cp1252"))
            for at in range(3):
                for kind in (0, 1):
                    text = "".join(f"ACSSF,{year}{'em'[kind]}1,{state},000,{at + 1:04d},{key[1]},{numbers[key][at][kind]}\n" for key in rows if numbers[key][at])  # type: ignore[index]
                    if year > 2009:  # a line for every place, empty where nothing was published
                        width = max(one[at][kind].count(",") for one in numbers.values() if one[at])  # type: ignore[index]
                        text += "".join(f"ACSSF,{year}{'em'[kind]}1,{state},000,{at + 1:04d},{key[1]},{',' * width}\n" for key in rows if not numbers[key][at] and key != drop)
                    out.writestr(f"{'em'[kind]}{year}1{state}{at + 1:04d}000.txt", text)
    (folder / names["descriptions"]).write_text(table_list, encoding="cp1252")
    for name in {*names.values()}:
        digest = sha256((folder / name).read_bytes()).hexdigest()
        kept = retained_path(folder / name, digest)
        shutil.copy(folder / name, kept)
        url = f"https://www2.census.gov/programs-surveys/acs/summary_file/{year}/{name}"
        register_artifact("census.acs_1", url, str(kept), f"acs1_areas:{year}:/{year}/{name}", status="downloaded", checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


def _load(year: int = 2009, **options: object) -> dict[str, object]:
    connector = aa.connector_for(year, 1, **options)
    run_connector(connector)
    return connector.result


def test_the_table_list_is_cut_the_way_the_files_are() -> None:
    tables = sq.table_list(LIST.encode(), ABSENT)
    assert {name: [[(p.sequence, p.start, p.cells) for p in parts] for parts in one.editions] for name, one in tables.items()} == {
        "B01002": [[(1, 6, 2)]], "B05002": [[(1, 8, 1)], [(3, 6, 1)]], "B24010": [[(1, 9, 1), (2, 6, 2)]], "C05001": [[(1, 10, 1)]]}
    assert [line[3] for line in tables["B01002"].lines] == [None, "B01002_001", "B01002_002"]
    assert [line[3] for line in tables["B24010"].lines] == ["B24010_001", "B24010_002", "B24010_003"]
    assert (tables["B05002"].lines[0][5:7], tables["B05002"].subject, len(tables["B05002"].lines)) == (["PLACE OF BIRTH", "Total population"], "Foreign Birth", 1)
    for old, new, message in (("1,2,.,,.,Male,", "1,3,.,,.,Male,", "do not fit"), ("9,1 CELL,.,PLACE", "9,2 CELLS,.,PLACE", "B24010 overlaps"),
                              ("ACSSF,B05002,1,.,9", "ACSSF,B05002,1,.,7", "overlaps"), ("Line Number", "Line", "other columns"), ("ACSSF,B24010,2,2", "ACSSF,B24010,1,2", "without its heading"),
                              ("Total population,\nACSSF,B05002,3,1,.,,.,Total:", "Total population,\nACSSF,B05002,3,1,.,,.,Men:", "two different tables")):
        with pytest.raises(DamagedFileError, match=message):
            sq.table_list(LIST.replace(old, new, 1).encode(), ABSENT)


def test_the_list_of_2011_has_other_headings() -> None:
    other = LIST.replace("File ID,Table ID,Sequence Number,Line Number,Start Position", "fileid,Table ID,seq,Line Number Decimal M Lines,position")
    assert other != LIST and sq.table_list(other.encode(), ABSENT) == sq.table_list(LIST.encode(), ABSENT)


def test_which_reader_takes_which_release() -> None:
    assert type(aa.connector_for(2019, 1)) is sq.SequenceTablesConnector and type(aa.connector_for(2021, 1)) is aa.AreaTablesConnector
    assert type(aa.connector_for(2022)) is aa.AreaTablesConnector
    for year, window in ((2020, 1), (2020, 5), (2008, 1)):
        with pytest.raises(ValueError, match="this reader covers"):
            aa.connector_for(year, window)


def test_combine_joins_members_and_adds_a_missing_line_break(tmp_path: Path) -> None:
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as out:
        for name, text in (("1", "a\n"), ("2", ""), ("3", "b"), ("4", "c\n")):
            out.writestr(name, text)
    assert combine(members(tmp_path / "a.zip"), tmp_path / "all").read_bytes() == b"a\nb\nc\n"


@pytest.fixture
def small_list(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The made-up list leaves C05001 out of the files, as the real one of 2009 does for Puerto Rico."""
    monkeypatch.setattr(sq, "LISTED_ONLY", {(year, 1): ABSENT for year in (2009, 2013)})
    yield


@pytest.mark.db
@pytest.mark.parametrize("year", [2009, 2013])  # place list with fixed widths, and with commas
def test_older_figures_are_kept_as_published(database: bool, small_list: None, tmp_path: Path, year: int) -> None:
    _older(tmp_path / "in", year)
    result = _load(year)
    assert (result["tables_loaded"], result["rows_loaded"], result["areas"], result["tables_listed_without_a_file"], result["compressed"]) == (4, 12, 4, [], database)
    assert _rows("SELECT table_id, geo_id, estimates, margins FROM fact.acs_area_row ORDER BY table_id, geo_id") == [
        ("B01002", "0100000US", [36.8, 35.4], [0.1, None]),
        ("B01002", "0400000US02", [32.8, 31.9], [0.2, 0.3]),
        ("B01002", "3100000US10180", [None, None], [None, None]),  # published for the place, but no figure could be computed
        ("B05002", "0100000US", [307006556], [0]),
        ("B05002", "0400000US02", [698473], [0]),
        ("B05002", "0400000US72", [3967288], [0]),  # from Puerto Rico's own sequence
        ("B24010", "0100000US", [140602470, 73606852, 66995618], [137182, 87227, 86730]),
        ("B24010", "0400000US02", [333464, 175692, 157772], [5937, 4063, 3628]),
        ("B24010", "0400000US72", [1202367, 639977, 562390], [10592, 8798, 8148]),
        ("B24010", "3100000US10180", [70, 40, 30], [9, 5, 6]),
        ("C05001", "0100000US", [11], [1]),
        ("C05001", "0400000US02", [12], [2]),
    ]
    assert _rows("SELECT geo_id, published_geo_id, logrecno, name FROM fact.acs_area WHERE geo_id LIKE '%72'") == [("0400000US72", "04000US72", "0000001", "Puerto Rico; Añasco")]
    assert _rows("SELECT subject, universe, source_member FROM fact.acs_area_table WHERE table_id = 'B24010'") == [
        ("Work", "Employed people", f"[em]{year}1*0001000.txt, [em]{year}1*0002000.txt")]
    assert _rows("SELECT line::text, position, label, indent, value_type FROM fact.acs_area_field JOIN fact.acs_area_table USING (table_key) WHERE table_id = 'B01002' ORDER BY line") == [
        ("0.5", None, "Median age --", None, None), ("1", 1, "Total:", None, None), ("2", 2, "Male", None, None)]
    assert _load(year)["tables_loaded"] == 0


@pytest.mark.db
def test_a_place_reads_the_same_before_and_after_the_change_of_format(database: bool, small_list: None, tmp_path: Path) -> None:
    _older(tmp_path / "old")
    _load()
    later_package(tmp_path / "new", window=1)
    aa_result = aa.connector_for(2022, 1)
    run_connector(aa_result)
    assert _rows("SELECT release_year FROM fact.acs_area WHERE geo_id = '0100000US' ORDER BY 1") == [(2009,), (2022,)]


@pytest.mark.db
@pytest.mark.parametrize(("cells", "message"), [
    ((("36.8,,307006556,140602470,11", "0.1,.,0,137182,1"), NUMBERS["us", "0000001"][1], None), "missing value"),
    ((("36.8,x,307006556,140602470,11", "0.1,.,0,137182,1"), NUMBERS["us", "0000001"][1], None), "not a number"),
])
def test_unexpected_cells_stop_the_load(database: bool, small_list: None, tmp_path: Path, cells: tuple[tuple[str, str] | None, ...], message: str) -> None:
    _older(tmp_path / "in", numbers={**NUMBERS, ("us", "0000001"): cells})
    with pytest.raises(DamagedFileError, match=message):
        _load()
    assert _rows("SELECT count(*) FROM fact.acs_area_value") == [(0,)]


@pytest.mark.db
def test_the_proof_catches_a_wrong_column(database: bool, small_list: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Were the load to shift a figure by one column, the independent reading of the files would not agree."""
    _older(tmp_path / "in")
    real = aa.pg_array
    monkeypatch.setattr(sq, "pg_array", lambda cells: real(cells[::-1]))
    with pytest.raises(RuntimeError, match="stored values differ"):
        _load()
    assert _rows("SELECT count(*) FROM fact.acs_area_value") == [(0,)]


@pytest.mark.db
def test_a_repeated_edition_is_read_once(database: bool, small_list: None, tmp_path: Path) -> None:
    """In 2010 the second copy of a table repeats the first, place for place."""
    repeat = {key: (*rows[:2], (rows[0][0].split(",")[2], rows[0][1].split(",")[2])) if rows[0] and key[0] != "pr" else (*rows[:2], None) for key, rows in NUMBERS.items()}
    _older(tmp_path / "in", numbers=repeat)
    assert _load()["tables_loaded"] == 4
    assert _rows("SELECT geo_id, estimates, margins FROM fact.acs_area_row WHERE table_id = 'B05002' ORDER BY 1") == [
        ("0100000US", [307006556], [0]), ("0400000US02", [698473], [0])]


@pytest.mark.db
def test_a_place_in_both_editions_stops_the_load(database: bool, small_list: None, tmp_path: Path) -> None:
    """Puerto Rico's sequences add rows; were the nation in them too, one of the two rows would be lost."""
    _older(tmp_path / "in", numbers={**NUMBERS, ("ak", "0000001"): (*NUMBERS["ak", "0000001"][:2], ("5", "1"))})
    with pytest.raises(DamagedFileError, match="has two rows"):
        _load()


@pytest.mark.db
def test_a_file_that_was_cut_short_stops_the_load(database: bool, small_list: None, tmp_path: Path) -> None:
    """From 2010 on a line is missing only when the file is damaged; without the check the place would just look unpublished."""
    _older(tmp_path / "in", 2013, drop=("us", "0000187"))
    with pytest.raises(DamagedFileError, match="3 lines for 4 listed places"):
        _load(2013)


def test_every_place_field_has_a_column() -> None:
    fields = {sq._RENAMED.get(name, name) for name, _ in sq.PLACE_LAYOUT} - {"blank"}
    assert fields <= {*sq.AREA_COLUMNS, *sq.OLDER_COLUMNS}
