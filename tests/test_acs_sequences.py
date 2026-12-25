# ruff: noqa: F811
"""Older area tables: sequence files, two spellings of a missing figure, Puerto Rico's own tables, proof before commit."""

from __future__ import annotations

import io
import random
import shutil
import tarfile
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
from opendiscourse_research.config import settings
from opendiscourse_research.files import DamagedFileError, Package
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
    assert type(aa.connector_for(2019, 1)) is type(aa.connector_for(2007, 1)) is sq.SequenceTablesConnector and type(aa.connector_for(2021, 1)) is aa.AreaTablesConnector
    assert type(aa.connector_for(2022)) is aa.AreaTablesConnector and type(aa.connector_for(2020)) is sq.SequenceTablesConnector
    for year, window in ((2020, 1), (2008, 5), (2006, 1)):
        with pytest.raises(ValueError, match="this reader covers"):
            aa.connector_for(year, window)


def _zip(files: dict[str, bytes], *, how: int = zipfile.ZIP_DEFLATED) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", how) as zipped:
        for name, data in files.items():
            zipped.writestr(name, data)
    return out.getvalue()


def _tar(files: dict[str, bytes], mode: str) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode=mode) as tar:
        for name, data in files.items():
            item = tarfile.TarInfo(name)
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))
    return out.getvalue()


def _packed(files: dict[str, bytes], how: str) -> bytes:
    """The same files the way the publisher packed them in one year or another; states sit in archives of their own."""
    if how == "zip":
        return _zip(files)
    if how == "tar.gz":  # in no order, as in 2010
        return _tar({f"group1/{name}": files[name] for name in sorted(files, key=lambda name: sha256(name.encode()).hexdigest())}, "w:gz")
    half = len(files) // 2
    states = {f"{n}.zip": _zip(dict(part)) for n, part in enumerate((list(files.items())[:half], list(files.items())[half:]))}
    return _tar(states, "w") if how == "tar" else _zip(states, how=zipfile.ZIP_STORED if how == "stored" else zipfile.ZIP_DEFLATED)


@pytest.mark.parametrize("how", ["zip", "tar.gz", "tar", "stored", "deflated"])
def test_every_packaging_gives_the_same_files(tmp_path: Path, how: str) -> None:
    files = {"1": b"a\n", "2": b"", "3": b"b", "4": b"c\n"}
    for name, content in (("one", files), ("two", {"1": b"again\n"})):
        (tmp_path / name).write_bytes(_packed(content, how))
    package = Package([tmp_path / "one", tmp_path / "two"], tmp_path)
    assert sorted(package) == ["1", "2", "3", "4"] and (package.count("1"), package.count("4"), package.count("x")) == (2, 1, 0)
    assert package.combine(["1", "2", "3", "4"], tmp_path / "all").read_bytes() == b"a\nagain\nb\nc\n"
    package.close()


@pytest.mark.parametrize("how", ["zip", "tar.gz", "tar", "stored"])
def test_a_damaged_package_is_refused(tmp_path: Path, how: str) -> None:
    """Cut anywhere, also right after an inner archive, where what is left still opens as a ZIP."""
    whole = _packed({str(n): random.Random(n).randbytes(5000) for n in range(40)}, how)
    for share in (0.2, 0.5, 0.7, 0.9):
        (tmp_path / "short").write_bytes(whole[: int(len(whole) * share)])
        with pytest.raises(DamagedFileError):
            Package([tmp_path / "short"], tmp_path)


@pytest.fixture
def small_list(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The made-up list leaves C05001 out of the files, as the real one of 2009 does for Puerto Rico."""
    monkeypatch.setattr(sq, "LISTED_ONLY", {(year, 1): ABSENT for year in (2009, 2013)} | {(year, 5): ABSENT for year in range(2009, 2021)})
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
    fields = {sq._RENAMED.get(name, name) for name, _ in sq.PLACE_LAYOUT} - {"blank", "statece"}
    assert fields <= {*sq.AREA_COLUMNS, *sq.OLDER_COLUMNS}


@pytest.mark.parametrize(("code", "fine"), [("02", True), ("", True), ("03", False)])
def test_the_second_state_code_of_2020_has_to_repeat_the_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: str, fine: bool) -> None:
    monkeypatch.setattr(sq, "_STATES", 1)
    cells = _place("ak", "0000001", True).split(",")
    cells[[name for name, _ in sq.PLACE_LAYOUT].index("statece")] = code
    with zipfile.ZipFile(tmp_path / "places.zip", "w") as out:
        out.writestr("g20205ak.csv", ",".join(cells) + "\n")
    package = Package([tmp_path / "places.zip"], tmp_path)
    if fine:
        [row] = sq.place_rows(package)
        assert row["state"] == "02" and "statece" not in row
    else:
        with pytest.raises(DamagedFileError, match="unexpected content"):
            list(sq.place_rows(package))
    package.close()


def _five_year(folder: Path, year: int, how: str, *, tracts: set[str] = frozenset({"ak"}), other_places: bool = False) -> None:  # type: ignore[assignment]
    """The one-year numbers as a five-year release: the places of some states stand in the second archive."""
    folder.mkdir(exist_ok=True)
    main: dict[str, bytes] = {}
    second: dict[str, bytes] = {}
    lists: dict[str, bytes] = {}
    for state in STATES:
        rows = [key for key in PLACES if key[0] == state]
        for comma in (False, True) if year > 2009 else (False,):
            lists[f"g{year}5{state}.{'csv' if comma else 'txt'}"] = "".join(_place(*key, comma) + "\n" for key in rows).encode("cp1252")
        for at in range(3):
            for kind in (0, 1):
                lines = []
                for key in rows:
                    width = max(one[at][kind].count(",") for one in NUMBERS.values() if one[at])  # type: ignore[index]
                    if NUMBERS[key][at] or year > 2009:
                        lines.append(f"ACSSF,{year}{'em'[kind]}5,{state},000,{at + 1:04d},{key[1]},{NUMBERS[key][at][kind] if NUMBERS[key][at] else ',' * width}\n")  # type: ignore[index]
                name, text = f"{'em'[kind]}{year}5{state}{at + 1:04d}000.txt", "".join(lines).encode()
                main[name], second[name] = (b"", text) if state in tracts else (text, b"")
    wanted = sq.SequenceTablesConnector(year)._wanted()
    if year == 2009:
        main |= lists
    else:
        (folder / wanted["places"]).write_bytes(_zip({**lists, "ak.xlsx": b"not read"}))
        if year > 2012:
            main |= lists
            second |= {**lists, "g20135us.csv": b"other\n"} if other_places else lists
    (folder / wanted["data"]).write_bytes(_packed(main, how))
    (folder / wanted["tracts"]).write_bytes(_packed(second, how))
    text = LIST.replace("File ID,Table ID,Sequence Number,Line Number,Start Position", '"fileid","Table ID","seq","Line Number Decimal M Lines","position"') if year in (2011, 2012) else LIST
    (folder / wanted["descriptions"]).write_text(text, encoding="cp1252")
    for name in {*wanted.values()}:
        digest = sha256((folder / name).read_bytes()).hexdigest()
        kept = retained_path(folder / name, digest)
        shutil.copy(folder / name, kept)
        register_artifact("census.acs_5_bulk", f"https://www2.census.gov/programs-surveys/acs/summary_file/{year}/{name}", str(kept), f"acs5_areas:{year}:/{year}/{name}",
                          status="downloaded", checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


@pytest.mark.db
@pytest.mark.parametrize(("year", "how"), [(2009, "deflated"), (2011, "tar.gz"), (2017, "tar"), (2020, "stored")])
def test_a_five_year_release_joins_its_two_archives(database: bool, small_list: None, tmp_path: Path, year: int, how: str) -> None:
    _five_year(tmp_path / "in", year, how)
    connector = aa.connector_for(year)
    run_connector(connector)
    assert (connector.result["tables_loaded"], connector.result["rows_loaded"], connector.result["areas"]) == (4, 12, 4)
    assert _rows("SELECT geo_id, estimates FROM fact.acs_area_row WHERE table_id = 'B05002' ORDER BY 1") == [
        ("0100000US", [307006556]), ("0400000US02", [698473]), ("0400000US72", [3967288])]
    assert _rows("SELECT count(DISTINCT source_artifact_id) AS a, count(DISTINCT second_artifact_id) AS b, bool_or(source_artifact_id = second_artifact_id) AS c FROM fact.acs_area_table") == [(1, 1, False)]
    assert not [path for path in (Path(settings.data_root) / "runtime").iterdir()]  # nothing left behind
    again = aa.connector_for(year)
    run_connector(again)
    assert again.result["tables_loaded"] == 0


@pytest.mark.db
def test_a_new_second_archive_loads_the_release_again(database: bool, small_list: None, tmp_path: Path) -> None:
    _five_year(tmp_path / "in", 2020, "stored")
    run_connector(aa.connector_for(2020))
    _five_year(tmp_path / "in", 2020, "zip")  # packed differently, so another file
    again = aa.connector_for(2020)
    run_connector(again)
    assert (again.result["tables_loaded"], _rows("SELECT count(*) FROM fact.acs_area_table")) == (4, [(4,)])


@pytest.mark.db
def test_archives_with_different_place_lists_stop_the_load(database: bool, small_list: None, tmp_path: Path) -> None:
    _five_year(tmp_path / "in", 2013, "tar.gz", other_places=True)
    with pytest.raises(DamagedFileError, match="different place lists of us"):
        run_connector(aa.connector_for(2013))


class _Sheet:
    def __init__(self, rows: list[list[object]]) -> None:
        self.rows, self.nrows = rows, len(rows)

    def sheet_by_index(self, _: int) -> _Sheet:
        return self

    def row_values(self, number: int) -> list[object]:
        return self.rows[number]


def _sheet(monkeypatch: pytest.MonkeyPatch, rows: list[list[object]]) -> None:
    xlrd = pytest.importorskip("xlrd")
    monkeypatch.setattr(xlrd, "open_workbook", lambda _: _Sheet([["heading"] * 9, *rows]))


def _workbook(text: str = LIST) -> list[list[object]]:
    """The small list as the workbook of 2007 has it: numbers as numbers, nothing printed as 0."""
    rows: list[list[object]] = []
    for line in text.splitlines()[1:]:
        file, table, sequence, number, start, cells, _, label, topic = line.split(",")
        rows.append([file, table, float(sequence), 0.0 if number == "." else float(number), 0.0 if start == "." else float(start), cells, 0.0, label, topic])
    return rows


def test_the_workbook_list_reads_like_the_text_list(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _sheet(monkeypatch, _workbook())
    assert sq.table_list(sq.workbook_list(tmp_path, 2007), ABSENT) == sq.table_list(LIST.encode(), ABSENT)


def test_a_continued_table_may_give_its_first_line_with_the_position(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _sheet(monkeypatch, [["ACSSF", "B24010", 1.0, 0.0, 7.0, "1 CELL", 0.0, "SEX BY OCCUPATION", "Work"], ["ACSSF", "B24010", 1.0, 0.0, 0.0, "", 0.0, "Universe:  Employed", ""],
                         ["ACSSF", "B24010", 1.0, 1.0, 0.0, "", 0.0, "Total:", ""], ["ACSSF", "B24010", 2.0, 2.0, 7.0, "2 CELLS", 2.0, "Male:", "Work"],
                         ["ACSSF", "B24010", 2.0, 3.0, 0.0, "", 0.0, "Female:", ""]])
    table = sq.table_list(sq.workbook_list(tmp_path, 2007))["B24010"]
    assert [(part.sequence, part.start, part.cells) for part in table.editions[0]] == [(1, 6, 1), (2, 6, 2)]
    assert [(line[3], line[4], line[5]) for line in table.lines if line[3]] == [(f"B24010_00{n}", label, "SEX BY OCCUPATION") for n, label in enumerate(("Total:", "Male:", "Female:"), 1)]


@pytest.mark.parametrize("table", ["B23020", "B25010"])
def test_the_misnumbered_tables_of_2008_get_three_columns(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, table: str) -> None:
    _sheet(monkeypatch, [["ACSSF", table, 1.0, "", 7.0, "3 CELLS", "", "MEAN", "Work"], *(["ACSSF", table, 1.0, n, "", "", "", label, ""] for n, label in ((1.0, "Total:"), (3.0, "Male"), (4.0, "Female")))])
    assert [line[3:5] for line in sq.table_list(sq.workbook_list(tmp_path, 2008))[table].lines if line[3]] == [[f"{table}_001", "Total:"], [f"{table}_002", "Male"], [f"{table}_003", "Female"]]
    with pytest.raises(DamagedFileError, match="do not fit"):
        sq.table_list(sq.workbook_list(tmp_path, 2007))


def test_the_quality_figures_of_2007_stand_under_their_columns() -> None:
    def line(state: str, *figures: str) -> bytes:
        return ",".join(["ACSSF", "2007e1", state, "000", "0141", "0000001", *figures]).encode()

    rest = [str(n) for n in range(21)]
    nation = line("us", *(str(n) for n in range(37)))
    assert sq.straighten_quality_2007(nation) == nation
    assert sq.straighten_quality_2007(line("wy", *"abcdefgh", *[""] * 9, *rest)) == line("wy", *"abcdefgh", *[""] * 8, *rest)
    assert sq.straighten_quality_2007(line("pr", *"abcdfgh", *[""] * 9, *rest)) == line("pr", *"abcd", "", *"fgh", *[""] * 8, *rest)
    assert sq.straighten_quality_2007(line("pr", "a", "b", *[""] * 15, *rest[:19])) == line("pr", "a", "b", *[""] * 14, *rest[:19])
    for odd in (line("wy", *(str(n) for n in range(38))), line("wy", *"abc"), line("pr", *(str(n) for n in range(37)))):
        with pytest.raises(DamagedFileError, match="another shape"):
            sq.straighten_quality_2007(odd)


def _by_state(folder: Path, monkeypatch: pytest.MonkeyPatch, *, year: int = 2008, leave_out: str = "", extra: str = "") -> None:
    """A release of 2007 or 2008: an archive of small ZIP files and a place list for each state."""
    _sheet(monkeypatch, _workbook())
    folder.mkdir(exist_ok=True)
    files: dict[str, bytes] = {"merge_5_6.xls" if year == 2008 else "merge_5_6_final.xls": b"read through the stand-in"}
    for state in STATES:
        rows = [key for key in PLACES if key[0] == state]
        parts = {}
        for at in range(3):
            inner = {}
            for kind, letter in enumerate("ems"):
                text = "".join(f"ACSSF,{year}{letter}1,{state},000,{at + 1:04d},{key[1]},{NUMBERS[key][at][min(kind, 1)]}{extra}\n" for key in rows if NUMBERS[key][at])  # type: ignore[index]
                inner[f"tab4/data//{letter}{year}1{state}{at + 1:04d}000.txt"] = text.encode()
            parts[f"prt03/{year}1{state}{at + 1:04d}000.zip"] = _zip(inner)
        files[f"all_{state}.zip"] = _zip(parts)
        text = ""
        for key in rows:
            level, component, code, name = PLACES[key]
            known = {"fileid": "ACSSF", "stusab": state.upper(), "sumlevel": level, "component": component, "logrecno": key[1], "state": code if level == "040" else "", "geo_id": f"{level}{component}US{code}", "name": name}
            text += "".join((known.get(n, "") if n != "blank" else "").ljust(w) for n, w in sq.PLACE_LAYOUT_BEFORE_2009).rstrip() + "\n"
        files[f"g{year}1{state}.txt"] = text.encode("cp1252")
    for name, data in files.items():
        if name == leave_out:
            continue
        digest = sha256(data).hexdigest()
        kept = retained_path(folder / name, digest)
        kept.write_bytes(data)
        register_artifact("census.acs_1", f"https://www2.census.gov/{year}/{name}", str(kept), f"acs1_areas:{year}:/{year}/{name}", status="downloaded", checksum_sha256=digest, bytes_downloaded=len(data))


@pytest.mark.db
def test_a_release_in_state_files_is_loaded_and_loaded_once(database: bool, small_list: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sq.LISTED_ONLY, (2008, 1), ABSENT)
    _by_state(tmp_path / "2008", monkeypatch)
    _older(tmp_path / "2009")
    first = _load(2008)
    _load(2009)
    figures = "SELECT t.table_id, a.geo_id, v.estimates, v.margins FROM fact.acs_area_value v JOIN fact.acs_area_table t USING (table_key) JOIN fact.acs_area a USING (area_no) WHERE t.release_year = {} ORDER BY 1, 2"
    assert _rows(figures.format(2008)) == _rows(figures.format(2009)) != []
    lists = "SELECT artifact_id, artifact_version FROM ingest.artifact WHERE artifact_key = 'acs1_file_list:2008'"
    held = _rows(lists)
    assert len(held) == 1 and _rows("SELECT DISTINCT source_artifact_id FROM fact.acs_area_table WHERE release_year = 2008") == [held[0][:1]] and first["tables_loaded"] == 4
    assert _load(2008)["tables_loaded"] == 0 and _rows(lists) == held  # the same files: nothing to do, no second record


@pytest.mark.db
@pytest.mark.parametrize("missing", ["all_ak.zip", "g20081ak.txt", "merge_5_6.xls"])
def test_a_missing_state_file_is_named_before_anything_is_loaded(database: bool, small_list: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str) -> None:
    _by_state(tmp_path / "2008", monkeypatch, leave_out=missing)
    with pytest.raises(FileNotFoundError, match="download-census acs1_areas --year 2008"):
        _load(2008)


@pytest.mark.db
def test_a_column_nobody_describes_stops_the_load(database: bool, small_list: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sq.LISTED_ONLY, (2008, 1), ABSENT)
    _by_state(tmp_path / "2008", monkeypatch, extra=",5")
    with pytest.raises(DamagedFileError, match="are described"):
        _load(2008)
    assert _rows("SELECT count(*) FROM fact.acs_area_value") == [(0,)]


@pytest.mark.db
def test_a_line_may_end_after_a_table_but_not_inside_one(database: bool, small_list: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sq.LISTED_ONLY, (2008, 1), ABSENT)
    place = ("us", "0000187")
    monkeypatch.setitem(NUMBERS, place, (("36.5,35.5", "0.5,."), (",", ","), None))  # the line ends after B01002
    _by_state(tmp_path / "2008", monkeypatch)
    _load(2008)
    held = _rows("SELECT t.table_id, v.estimates, v.margins FROM fact.acs_area_value v JOIN fact.acs_area_table t USING (table_key) JOIN fact.acs_area a USING (area_no) WHERE a.logrecno = '0000187'")
    assert held == [("B01002", [36.5, 35.5], [0.5, None])]


@pytest.mark.db
def test_a_line_that_ends_inside_a_table_stops_the_load(database: bool, small_list: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sq.LISTED_ONLY, (2008, 1), ABSENT)
    monkeypatch.setitem(NUMBERS, ("us", "0000187"), (("36.5", "0.5"), (",", ","), None))  # B01002 has two columns
    _by_state(tmp_path / "2008", monkeypatch)
    with pytest.raises(DamagedFileError, match="missing value"):
        _load(2008)
