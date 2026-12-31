"""The decennial census: figures kept exactly, table boundaries proved, one copy of repeated areas, safe reruns."""

from __future__ import annotations

import json
import os
import re
import shutil
import zipfile
from collections.abc import Iterator
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
from db_cluster import cloned_database

pytest.importorskip("duckdb", reason="needs the ingest extra")
pytest.importorskip("openpyxl", reason="needs the ingest extra")
import openpyxl

from opendiscourse_research.artifact_storage import retained_path
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import decennial_areas as da
from opendiscourse_research.ingestion.census_files import products
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.models.decennial_area import (
    AREA_COLUMNS_2020 as AREA_COLUMNS,
)
from opendiscourse_research.repositories import compression
from opendiscourse_research.repositories.legislation import register_artifact

# (table, universe, title, part, order, names, labels)
TABLES = [
    ("H1", "Housing units", "HOUSING UNITS [1]", 1, 1, ["H0010001"], ["Total:"]),
    ("P1", "Total population", "TOTAL POPULATION [1]", 1, 2, ["P0010001"], ["Total"]),
    ("P12AA", "Total population", "SEX [3]", 1, 3, ["P012AA01", "P012AA02", "P012AA03"], ["Total:", "Male:", "Female:"]),
    ("P13", "Total population", "MEDIAN AGE [2]", 2, 1, ["P0130001", "P0130002"], ["Both sexes", "Male"]),
]
US = [("0000001", "0100000US", "010", "United States", 30, 12), ("0000002", "0400000US50", "040", "Vermont", 20, 7), ("0000003", "0500000US50001", "050", "Doña County", 20, 7)]
VT = [("0000001", "0400000US50", "040", "Vermont", 20, 7), ("0000002", "0500000US50001", "050", "Doña County", 20, 7), ("0000003", "1000000US500010001001000", "100", "Block 1000", 5, 0)]
#: Part 1 is H1, P1, P12AA; part 2 has no block, as in the real file.
PARTS = {
    ("us", 1): ["12|30|30|14|16", "7|20|20|9|11", "7|20|20|9|11"], ("vt", 1): ["7|20|20|9|11", "7|20|20|9|11", "0|5|5|5|0"],
    ("us", 2): ["38.8|37.5", "42.9|41.0", ".|."], ("vt", 2): ["42.9|41.0", ".|."],
}


def _workbook(path: Path, tables: list[tuple[object, ...]] = TABLES) -> None:  # type: ignore[assignment]
    book = openpyxl.Workbook()
    matrix = book.active
    matrix.title = "DHC Table Matrix"
    matrix.append(["2020 Census"])
    matrix.append(["Person (P) or Housing (H)", "Table number", "Data dictionary reference name", "Segment", "Max size", "Table contents"])
    sizes = book.create_sheet("DHC Table_Segments")
    sizes.append(["TABLE_ID", "SEGMENT", "RECORDS", "ORDER"])
    for table, universe, title, part, order, names, labels in tables:
        matrix.append(["P ", table, None, None, None, title] if table != "P12AA" else [None] * 5 + [title])  # as printed for PCT9G
        matrix.append(["P ", table, None, None, None, f"Universe: {universe}"])
        for name, label in zip(names, labels, strict=True):  # type: ignore[call-overload]
            matrix.append(["P ", table, name, part, 9, label])
        matrix.append([])
        sizes.append([f"{table}   ", str(part), str(len(names)), str(order)])  # type: ignore[arg-type]
    book.save(path)


def _package(folder: Path, parts: dict[tuple[str, int], list[str]] | None = None, **changes: object) -> None:
    folder.mkdir(exist_ok=True)
    _workbook(folder / da.MATRIX, changes.get("tables", TABLES))  # type: ignore[arg-type]
    for code, areas in (("us", US), ("vt", changes.get("vt", VT))):
        with zipfile.ZipFile(folder / f"{code}2020.dhc.zip", "w") as out:
            lines = []
            for line, geoid, level, name, people, homes in areas:  # type: ignore[attr-defined]
                row = dict.fromkeys(AREA_COLUMNS, "") | {
                    "fileid": "DHCST", "stusab": code.upper(), "sumlev": level, "geovar": "00", "geocomp": "00", "chariter": "000", "cifsn": "00", "logrecno": line,
                    "geoid": geoid, "name": name, "state": geoid.split("US")[1][:2], "pop100": str(people), "hu100": str(homes), "intptlat": "+44.05895361",
                    "arealand": "23873081385"}
                lines.append("|".join(row.values()))
            out.writestr(f"{code}geo2020.dhc", ("\n".join(lines) + "\n").encode("latin-1"))
            for (file, part), figures in (parts or PARTS).items():
                if file == code:
                    out.writestr(f"{code}{part:05d}2020.dhc", "".join(f"DHCST|{code.upper()}|000|{part:02d}|{n:07d}|{text}\n" for n, text in enumerate(figures, 1)))
    for name in (da.MATRIX, "us2020.dhc.zip", "vt2020.dhc.zip"):
        path = folder / name
        digest = sha256(path.read_bytes()).hexdigest()
        kept = retained_path(path, digest)
        shutil.copy(path, kept)
        register_artifact(da.SOURCE_ID, f"https://www2.census.gov/x/{name}", str(kept), f"{da.CENSUSES[2020].product}:2020:/x/{name}", status="downloaded",
                          checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


@pytest.fixture(params=["off", "auto"])
def database(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[bool]:
    """A private database, once with ordinary tables and once compressed; yields whether it is compressed."""
    monkeypatch.setattr(settings, "free_space_floor_gb", 0)
    monkeypatch.setattr(da, "FILES", {"us": 0, "vt": 50})
    monkeypatch.setattr(settings, "table_compression", request.param)
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    with cloned_database():
        with connect() as conn:
            packed = compression.available(conn)
        if request.param == "auto" and not packed:
            assert not os.environ.get("OPENDISCOURSE_REQUIRE_TIMESCALEDB"), "this server should have TimescaleDB"
            pytest.skip("this PostgreSQL server has no TimescaleDB")
        sync_inventory()
        yield packed


def _load(**options: object) -> dict[str, object]:
    connector = da.DecennialAreasConnector(2020, **options)  # type: ignore[arg-type]
    run_connector(connector)
    return connector.result


def _rows(query: str) -> list[tuple[object, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(query)]


STORED = "SELECT t.table_id, a.geoid, v.figures FROM fact.decennial_value v JOIN fact.decennial_table t USING (table_key) JOIN fact.decennial_area a USING (area_no) ORDER BY v.table_key, v.area_no"


def test_the_table_list(tmp_path: Path) -> None:
    path = tmp_path / "m.xlsx"
    _workbook(path)
    tables = da.read_tables(path, 2020)
    assert [(t.key, t.table_id, t.title, t.first, t.total) for t in tables] == [
        (2020001001, "H1", "HOUSING UNITS", 1, "hu100"), (2020001002, "P1", "TOTAL POPULATION", 2, "pop100"),
        (2020001003, "P12AA", "SEX", 3, "pop100"), (2020002001, "P13", "MEDIAN AGE", 1, None)]
    wrong = [*TABLES[:3], (*TABLES[3][:5], ["P0130001", "P0130003"], ["Both sexes", "Male"])]
    _workbook(path, wrong)
    with pytest.raises(DamagedFileError, match="disagree about table P13"):
        da.read_tables(path, 2020)


def test_every_state_is_asked_for() -> None:
    names = {name.rsplit("/", 1)[-1] for name in products()[da.CENSUSES[2020].product].folders[0]["files"]}
    assert names == {f"{code}2020.dhc.zip" for code in da.FILES} | {da.MATRIX} and len(da.FILES) == 53
    with pytest.raises(ValueError, match="censuses of 2000, 2010, 2020"):
        da.DecennialAreasConnector(1990)


@pytest.mark.db
def test_every_figure_is_kept_once(database: bool, tmp_path: Path) -> None:
    _package(tmp_path / "in")
    result = _load()
    assert (result["tables_loaded"], result["areas"], result["areas_printed_twice_and_equal"], result["rows_loaded"], result["compressed"]) == (4, 4, 2, 15, database)
    stored = _rows(STORED)
    assert stored[3] == ("H1", "1000000US500010001001000", [0])
    assert [row[2] for row in stored if row[0] == "P12AA"] == [[30, 14, 16], [20, 9, 11], [20, 9, 11], [5, 5, 0]]
    assert [row for row in stored if row[0] == "P13"] == [("P13", "0100000US", [38.8, 37.5]), ("P13", "0400000US50", [42.9, 41.0]), ("P13", "0500000US50001", [None, None])]
    assert _rows("SELECT area_no, name, pop100, arealand, intptlat::text FROM fact.decennial_area WHERE sumlev IN ('050', '100') ORDER BY 1") == [
        (3, "Doña County", 20, 23873081385, "44.05895361"), (500000003, "Block 1000", 5, 23873081385, "44.05895361")]
    assert _rows("SELECT * FROM fact.decennial_numbers('P012AA02', 2020, '050', '50')") == [("0500000US50001", "Doña County", 9)]
    assert _rows("SELECT table_id, figures FROM fact.decennial_profile('1000000US500010001001000', 2020) ORDER BY table_key") == [("H1", [0]), ("P1", [5]), ("P12AA", [5, 5, 0])]
    if database:
        assert _rows("SELECT count(*) FROM timescaledb_information.chunks WHERE is_compressed AND hypertable_name = 'decennial_value'") == [(4,)]
    with connect() as conn, pytest.raises(Exception, match="no field P0990001"):
        conn.execute("SELECT * FROM fact.decennial_numbers('P0990001', 2020, '050')")


@pytest.mark.db
def test_reruns_continue_reload_and_replace(database: bool, tmp_path: Path) -> None:
    _package(tmp_path / "in")
    assert _load(parts=1)["tables_held"] == 3
    assert _load()["tables_loaded"] == 1
    assert _load()["tables_loaded"] == 0
    before = _rows(STORED)
    assert _load(reload=True)["tables_loaded"] == 4
    assert _rows(STORED) == before
    _package(tmp_path / "new", {**PARTS, ("vt", 1): [*PARTS["vt", 1][:2], "0|5|5|4|1"]})
    assert _load()["tables_loaded"] == 4  # one corrected state file replaces the whole census
    assert _rows("SELECT figure FROM fact.decennial_numbers('P012AA03', 2020, '100')") == [(1,)]


@pytest.mark.db
def test_figures_are_written_compressed_at_once(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The unique key would silently prevent it, so only an ordinary table keeps the key."""
    _package(tmp_path / "in")
    monkeypatch.setattr(da, "compress_range", lambda *_: None)
    assert _load()["tables_loaded"] == 4
    assert _rows("SELECT count(*) FROM pg_constraint WHERE conrelid = 'fact.decennial_value'::regclass AND contype = 'p'") == [(0 if database else 1,)]
    if database:
        assert _rows("SELECT count(*) FROM timescaledb_information.chunks WHERE is_compressed AND hypertable_name = 'decennial_value'") == [(4,)]
        assert _rows("SHOW timescaledb.enable_direct_compress_copy") == [("off",)]  # only the loader's own transactions


@pytest.mark.db
def test_a_difference_undoes_only_its_table(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _package(tmp_path / "in")
    real = da.compress_range

    def spoil(conn: object, layout: compression.Layout, key: int) -> None:
        if key == 2020001003:
            conn.execute("UPDATE fact.decennial_value SET figures[2] = figures[2] + 1 WHERE table_key = %s AND area_no = 3", (key,))  # type: ignore[attr-defined]
        real(conn, layout, key)  # type: ignore[arg-type]

    monkeypatch.setattr(da, "compress_range", spoil)
    with pytest.raises(RuntimeError, match="P12AA: stored figures differ"):
        _load()
    assert _rows("SELECT table_id FROM fact.decennial_table ORDER BY 1") == [("H1",), ("P1",)]
    assert _rows("SELECT count(*) FROM fact.decennial_value WHERE table_key = 2020001003") == [(0,)]
    monkeypatch.setattr(da, "compress_range", real)
    assert _load()["tables_held"] == 4


@pytest.mark.db
@pytest.mark.parametrize(("change", "message"), [
    ({("vt", 1): ["7|20|20|9|11", "7|20|20|9|12", "0|5|5|5|0"]}, "1 areas whose figures differ"),
    ({("us", 1): ["30|12|30|14|16", *PARTS["us", 1][1:]]}, "not the area's printed total"),
    ({("vt", 1): [*PARTS["vt", 1][:2], "0|5|5|5"]}, "(?i)column"),
    ({("vt", 1): [*PARTS["vt", 1][:2], "0|5|5|x|0"]}, "(?i)convert|invalid input"),
    ({("vt", 1): [*PARTS["vt", 1][:2], "0|5|5||0"]}, "(?i)malformed|convert|array"),
    ({("vt", 1): [*PARTS["vt", 1], "0|1|1|1|0"]}, "4 lines|7 lines"),
])
def test_damaged_files_stop_the_load(database: bool, tmp_path: Path, change: dict[tuple[str, int], list[str]], message: str) -> None:
    _package(tmp_path / "in", {**PARTS, **change})
    with pytest.raises(Exception, match=message):
        _load()
    assert _rows("SELECT count(*) FROM fact.decennial_value WHERE table_key > 2020001002") == [(0,)]


@pytest.mark.db
def test_areas_described_differently_stop_the_load(database: bool, tmp_path: Path) -> None:
    _package(tmp_path / "in", vt=[VT[0], (*VT[1][:3], "Dona County", 20, 7), VT[2]])
    with pytest.raises(DamagedFileError, match="1 described differently"):
        _load()
    assert _rows("SELECT count(*) FROM fact.decennial_area") == [(0,)]


@pytest.mark.db
def test_missing_files_and_full_disks_are_refused(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(FileNotFoundError, match="download-census decennial_dhc --year 2020"):
        _load()
    _package(tmp_path / "in")
    monkeypatch.setattr(settings, "free_space_floor_gb", 10**9)
    with pytest.raises(RuntimeError, match="capacity gate"):
        _load()


# --- districts of later Congresses ------------------------------------------------------------------------------------
DISTRICT = [("0000001", "0400000US50", "040", "Vermont", 20, 7), ("0000002", "5001900US5000", "500", "Congressional District (at Large)", 20, 7),
            ("0000003", "610U900US50ADD", "610", "Doña District", 5, 0)]
DISTRICT_PARTS = {1: ["7|20|20|9|11", "7|20|20|9|11", "0|5|5|5|0"], 2: ["42.9|41.0", "42.9|41.0", ".|."]}


def _package_districts(folder: Path, parts: dict[int, list[str]] | None = None, areas: list[tuple[object, ...]] = DISTRICT, congress: int = 119) -> None:  # type: ignore[assignment]
    folder.mkdir(exist_ok=True)
    end = f"2020.cd{congress % 100}"
    with zipfile.ZipFile(folder / f"vt{end}.zip", "w") as out:
        lines = []
        for line, geoid, level, name, people, homes in areas:
            row = dict.fromkeys(AREA_COLUMNS, "") | {
                "fileid": f"CD{congress}", "stusab": "VT", "sumlev": level, "geovar": "00", "geocomp": "00", "chariter": "000", "cifsn": "00", "logrecno": line,
                "geoid": geoid, "name": name, "state": "50", "pop100": str(people), "hu100": str(homes), "intptlat": "+44.05895361", "arealand": "23873081385"}
            lines.append("|".join(row.values()))  # type: ignore[arg-type]
        out.writestr(f"vtgeo{end}", ("\n".join(lines) + "\n").encode("latin-1"))
        for part, figures in (parts or DISTRICT_PARTS).items():
            out.writestr(f"vt{part:05d}{end}", "".join(f"CD{congress}|VT|000|{part:02d}|{n:07d}|{text}\n" for n, text in enumerate(figures, 1)))
    path = folder / f"vt{end}.zip"
    digest = sha256(path.read_bytes()).hexdigest()
    kept = retained_path(path, digest)
    shutil.copy(path, kept)
    register_artifact(da.SOURCE_ID, f"https://www2.census.gov/z/{path.name}", str(kept), f"decennial_cd{congress}:2020:/z/{path.name}", status="downloaded",
                      checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


def test_the_district_files_are_named_as_published() -> None:
    for congress, census in da.DISTRICTS.items():
        [folder] = products()[census.product].folders_for(2020)
        for code in da.FILES.keys() - {"us"}:
            assert re.fullmatch(folder["include"][0], census.archives(code)[code])
        assert f"{congress}th-congressional" in folder["path"]
    assert [census.lines for census in da.DISTRICTS.values()] == [(5_000_000, 6_000_000), (6_000_000, 7_000_000)]
    with pytest.raises(ValueError, match="118 and 119, not 117 of 2020"):
        da.DecennialAreasConnector(2020, congress=117)
    with pytest.raises(ValueError, match="not 118 of 2010"):
        da.DecennialAreasConnector(2010, congress=118)


@pytest.mark.db
def test_the_districts_of_a_later_congress(database: bool, tmp_path: Path) -> None:
    _package(tmp_path / "in")
    _package_districts(tmp_path / "new")
    with pytest.raises(RuntimeError, match="0 of 4 tables of the 2020 census are loaded: run `research-db load-decennial --year 2020` first"):
        _load(congress=119)
    _load()
    before = _rows(STORED)
    result = _load(congress=119)
    assert (result["product"], result["tables_loaded"], result["tables_held"], result["areas"], result["areas_printed_twice_and_equal"], result["rows_loaded"]) == (
        "decennial_cd119", 4, 4, 2, 1, 8)
    assert _rows("SELECT area_no, geoid, name FROM fact.decennial_area WHERE sumlev IN ('500', '610') ORDER BY 1") == [
        (506000002, "5001900US5000", "Congressional District (at Large)"), (506000003, "610U900US50ADD", "Doña District")]
    assert _rows("SELECT * FROM fact.decennial_numbers('P012AA02', 2020, '500', NULL, 119)") == [("5001900US5000", "Congressional District (at Large)", 9)]
    assert _rows("SELECT * FROM fact.decennial_numbers('P012AA02', 2020, '610', '50', 119)") == [("610U900US50ADD", "Doña District", 5)]
    assert _rows("SELECT * FROM fact.decennial_numbers('P012AA02', 2020, '500')") == []  # without a Congress only the census itself answers
    assert _rows("SELECT * FROM fact.decennial_numbers('P012AA02', 2020, '040')") == [("0400000US50", "Vermont", 9)]
    assert _rows("SELECT table_id, figures FROM fact.decennial_profile('610U900US50ADD', 2020) ORDER BY table_key") == [
        ("H1", [0]), ("P1", [5]), ("P12AA", [5, 5, 0]), ("P13", [None, None])]
    with connect() as conn, pytest.raises(Exception, match="the districts of Congress 119 have no areas of level 050"):
        conn.execute("SELECT * FROM fact.decennial_numbers('P012AA02', 2020, '050', NULL, 119)")
    with connect() as conn, pytest.raises(Exception, match="no field P012AA02"):
        conn.execute("SELECT * FROM fact.decennial_numbers('P012AA02', 2020, '500', NULL, 118)")
    # Each product is replaced by itself; the other one keeps its rows.
    everything = _rows(STORED)
    assert _load(congress=119)["tables_loaded"] == _load()["tables_loaded"] == 0
    assert _load(reload=True)["tables_loaded"] == _load(congress=119, reload=True)["tables_loaded"] == 4
    assert _rows(STORED) == everything
    assert [row for row in everything if row in before] == before


@pytest.mark.db
@pytest.mark.parametrize(("parts", "areas", "message", "left"), [
    ({**DISTRICT_PARTS, 1: ["7|20|20|11|9", *DISTRICT_PARTS[1][1:]]}, DISTRICT, "P12AA: 1 areas whose figures differ from the census", 2),
    (DISTRICT_PARTS, [(*DISTRICT[0][:3], "Vermunt", 20, 7), *DISTRICT[1:]], "1 areas described differently than in the census", 0),
    ({1: DISTRICT_PARTS[1][:2], 2: DISTRICT_PARTS[2][:2]}, DISTRICT[1:], "1 states not found in it", 0),
    ({1: ["7|20|20|9|11", "7|19|20|9|11", "0|5|5|5|0"], 2: DISTRICT_PARTS[2]}, DISTRICT, "not the area's printed total", 0),
])
def test_damaged_district_files_stop_the_load(
    database: bool, tmp_path: Path, parts: dict[int, list[str]], areas: list[tuple[object, ...]], message: str, left: int) -> None:
    _package(tmp_path / "in")
    _load()
    before = _rows(STORED)
    _package_districts(tmp_path / "new", parts, areas)
    with pytest.raises(DamagedFileError, match=message):
        _load(congress=119)
    assert _rows("SELECT count(*) FROM fact.decennial_table WHERE product = 'decennial_cd119'") == [(left,)]
    assert [row for row in _rows(STORED) if not row[1].startswith(("500", "610"))] == before  # type: ignore[attr-defined]


# --- the redistricting file of 2020 ---------------------------------------------------------------------------------------
QUARTERS = ["9", "6", *["2", "1", "1", "0", "0", "0", "1", "1", "0", "0"] * 3, "3", *["1", "0", "0", "0", "0", "0", "1", "0", "1", "0"] * 3]
NONE = ["0"] * 63
#: The census tables with the figures of the redistricting file: races in P8 and P9, adults in P10 and P11, H3 and group quarters in P18.
CENSUS_PL = [(name, universe, name, part, order, [f"{name[0]}{int(name[1:]):03d}{n:04d}" for n in range(1, size + 1)], [f"Total: {n}" for n in range(1, size + 1)])
             for name, universe, part, order, size in (("P8", "Total population", 1, 1, 2), ("P9", "Total population", 1, 2, 2), ("P10", "Adults", 1, 3, 1), ("P11", "Adults", 1, 4, 1),
                                                       ("H3", "Housing units", 1, 5, 3), ("P18", "Group quarters", 2, 1, 63))]
CENSUS_PL_PARTS = {
    ("us", 1): ["30|11|30|4|21|21|12|10|2", "20|9|20|3|15|15|7|6|1", "20|9|20|3|15|15|7|6|1"], ("vt", 1): ["20|9|20|3|15|15|7|6|1", "20|9|20|3|15|15|7|6|1", "5|2|5|1|4|4|0|0|0"],
    ("us", 2): ["|".join(QUARTERS)] * 3, ("vt", 2): ["|".join(QUARTERS), "|".join(QUARTERS), "|".join(NONE)]}
#: State, block (with a level of its own), voting district. Missouri names 40 joined districts with a backslash.
VOTING = [("0000001", "0400000US50", "040", "Vermont", 20, 7), ("0000002", "7500000US500010001001000", "750", "Block 1000", 5, 0), ("0000003", "7000000US500010001-1", "700", "JOPLIN 1 \\ JOPLIN 8", 20, 7)]
P5 = "9|3|3|0|0|0|6|3|3|0"
VOTING_PARTS = {1: ["20|9|20|3", "5|2|5|1", "20|9|20|3"], 2: ["15|15|7|6|1", "4|4|0|0|0", "15|15|7|6|1"], 3: [P5, "|".join(["0"] * 10), P5]}
NATION_PARTS = {1: ["30|11|30|4", "20|9|20|3"], 2: ["21|21|12|10|2", "15|15|7|6|1"], 3: [P5, P5]}


def _package_redistricting(folder: Path, parts: dict[int, list[str]] = VOTING_PARTS, areas: list[tuple[object, ...]] = VOTING) -> None:  # type: ignore[assignment]
    folder.mkdir()
    sizes = {"P1": 2, "P2": 2, "P3": 1, "P4": 1, "H1": 3, "P5": 10}
    (folder / "groups.json").write_text(json.dumps({"groups": [{"name": name, "description": f"TITLE {name}"} for name in sizes]}))
    (folder / "variables.json").write_text(json.dumps({"variables": {"NAME": {"label": "Name", "group": "N/A"}} | {
        f"{name}_{n:03d}N": {"label": f" !!Total:!!{n}" if n > 1 else " !!Total:", "group": name} for name, size in sizes.items() for n in range(1, size + 1)}}))
    for code, end, places, figures in (("us", "npl", US[:2], NATION_PARTS), ("vt", "pl", areas, parts)):
        with zipfile.ZipFile(folder / f"{code}2020.{end}.zip", "w") as out:
            lines = []
            for line, geoid, level, name, people, homes in places:  # type: ignore[attr-defined]
                row = dict.fromkeys(AREA_COLUMNS, "") | {
                    "fileid": "PLST", "stusab": code.upper(), "sumlev": level, "geovar": "00", "geocomp": "00", "chariter": "000", "cifsn": "00", "logrecno": line, "geoid": geoid,
                    "name": name, "state": geoid.split("US")[1][:2], "pop100": str(people), "hu100": str(homes), "intptlat": "+44.05", "arealand": "23873081385"}
                lines.append("|".join(row.values()))
            out.writestr(f"{code}geo2020.{end}", ("\n".join(lines) + "\n").encode("latin-1"))
            for part, rows in figures.items():
                out.writestr(f"{code}{part:05d}2020.{end}", "".join(f"PLST|{code.upper()}|000|{part:02d}|{n:07d}|{text}\n" for n, text in enumerate(rows, 1)))
    for path in list(folder.iterdir()):
        digest = sha256(path.read_bytes()).hexdigest()
        kept = retained_path(path, digest)
        shutil.copy(path, kept)
        register_artifact(da.SOURCE_ID, f"https://www2.census.gov/pl/{path.name}", str(kept), f"decennial_pl:2020:/pl/{path.name}", status="downloaded",
                          checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


def test_the_redistricting_files_are_named_as_published() -> None:
    [folder, lists] = products()["decennial_pl"].folders_for(2020)
    names = [da.REDISTRICTING_2020.archives(code)[code] for code in da.FILES]
    assert len(names) == len(folder["files"]) and {file.rsplit("/", 1)[-1] for file in folder["files"]} == set(names)
    assert {name.rsplit("/", 1)[-1] for name in lists["files"]} == set(da.REDISTRICTING_2020.lists)
    assert da.REDISTRICTING_2020.lines == (7_000_000, 10_000_000)
    with pytest.raises(ValueError, match="read for 2020, without a Congress"):
        da.DecennialAreasConnector(2010, redistricting=True)


@pytest.mark.db
def test_voting_districts_are_added_to_the_census(database: bool, tmp_path: Path) -> None:
    _package(tmp_path / "in", CENSUS_PL_PARTS, tables=CENSUS_PL)
    _package_redistricting(tmp_path / "pl")
    with pytest.raises(RuntimeError, match="0 of 6 tables of the 2020 census are loaded"):
        _load(redistricting=True)
    _load()
    before = _rows(STORED)
    result = _load(redistricting=True)
    assert (result["product"], result["tables_held"], result["tables_published"], result["areas"], result["areas_printed_twice_and_equal"], result["rows_loaded"]) == ("decennial_pl", 6, 6, 1, 4, 6)
    assert _rows("SELECT area_no, geoid FROM fact.decennial_area WHERE area_no % 10000000 >= 7000000") == [(507000003, "7000000US500010001-1")]
    assert _rows("SELECT * FROM fact.decennial_numbers('P1_002N', 2020, '700')") == [("7000000US500010001-1", "JOPLIN 1 \\ JOPLIN 8", 9)]
    assert _rows("SELECT * FROM fact.decennial_numbers('P5_003N', 2020, '700', '50')") == [("7000000US500010001-1", "JOPLIN 1 \\ JOPLIN 8", 3)]
    assert _rows("SELECT * FROM fact.decennial_numbers('P0080002', 2020, '040')") == [("0400000US50", "Vermont", 9)]
    assert _rows("SELECT label FROM fact.decennial_field WHERE field_id = 'P1_002N'") == [("Total:!!2",)]
    with connect() as conn, pytest.raises(Exception, match="the redistricting file adds no areas of level 040"):
        conn.execute("SELECT * FROM fact.decennial_numbers('P1_002N', 2020, '040')")
    assert _load(redistricting=True)["tables_loaded"] == _load()["tables_loaded"] == 0
    everything = _rows(STORED)
    assert _load(redistricting=True, reload=True)["tables_loaded"] == 6
    assert _rows(STORED) == everything and [row for row in everything if row in before] == before


@pytest.mark.db
@pytest.mark.parametrize(("parts", "areas", "message", "left"), [
    ({**VOTING_PARTS, 1: ["20|9|20|3", "5|2|5|2", "20|9|20|3"]}, VOTING, "P2: 1 of 4 areas whose figures differ from table P9 of the census", 1),
    ({**VOTING_PARTS, 3: ["9|3|2|1|0|0|6|3|3|0", *VOTING_PARTS[3][1:]]}, VOTING, "P5: 1 of 4 areas whose figures differ from table P18", 5),
    (VOTING_PARTS, [VOTING[0], (*VOTING[1][:4], 6, 0), VOTING[2]], "1 areas described differently than in the census", 0),
    (VOTING_PARTS, [VOTING[0], (VOTING[1][0], "7500000US500010001001009", *VOTING[1][2:]), VOTING[2]], "1 blocks or other areas not found", 0),
])
def test_damaged_redistricting_files_stop_the_load(
    database: bool, tmp_path: Path, parts: dict[int, list[str]], areas: list[tuple[object, ...]], message: str, left: int) -> None:
    _package(tmp_path / "in", CENSUS_PL_PARTS, tables=CENSUS_PL)
    _load()
    _package_redistricting(tmp_path / "pl", parts, areas)
    with pytest.raises(DamagedFileError, match=message):
        _load(redistricting=True)
    assert _rows("SELECT count(*) FROM fact.decennial_table WHERE product = 'decennial_pl'") == [(left,)]


# --- 2010 -------------------------------------------------------------------------------------------------------------
AREAS_2010 = {
    "us": [{"sumlev": "010", "name": "United States", "pop100": "30", "hu100": "12"}, {"sumlev": "040", "state": "50", "name": "Vermont", "pop100": "20", "hu100": "7"},
           {"sumlev": "610", "state": "50", "sldu10": "ADD", "name": "Addison", "pop100": "20", "hu100": "7"}],
    "vt": [{"sumlev": "040", "state": "50", "name": "Vermont", "pop100": "20", "hu100": "7"},
           {"sumlev": "100", "state": "50", "county": "001", "tract": "960100", "blkgrp": "1", "block": "1000", "name": "Block 1000", "pop100": "5", "hu100": "0"}],
}
PARTS_2010 = {("us", 1): ["30,30,14,16", "20,20,9,11", "20,20,9,11"], ("vt", 1): ["20,20,9,11", "5,5,5,0"],
              ("us", 2): ["37.2,35.8", "41.5,40.4", "41.5,40.4"], ("vt", 2): ["41.5,40.4"]}
PACKED = "p1|1:1|\np12|1:3|\np13|2:2|\n"


def _package_2010(folder: Path, parts: dict[tuple[str, int], list[str]] | None = None, packed: dict[str, str] | None = None) -> None:
    folder.mkdir(exist_ok=True)
    fields = {"P1": ["Total"], "P12": ["Total", "Total!!Male", "Total!!Female"], "P13": ["Median age!!Both sexes", "Median age!!Male"]}
    (folder / "groups.json").write_text(json.dumps({"groups": [{"name": t, "description": f"TITLE  {t}"} for t in fields]}))
    (folder / "variables.json").write_text(json.dumps({"variables": {"for": {"label": "x"}, "NAME": {"label": "x", "group": "P1,P12"}} | {
        f"P{int(t[1:]):03d}{n:03d}": {"label": label, "group": t} for t, labels in fields.items() for n, label in enumerate(labels, 1)}}))
    widths = [(name.lstrip("-"), int(width)) for name, width in (item.split(":") for item in da.facts(2010)["area_list"].split())]
    for code, areas in AREAS_2010.items():
        with zipfile.ZipFile(folder / f"{code}2010.ur1.zip", "w") as out:
            rows = [{"fileid": "SF1ST", "stusab": code.upper(), "geocomp": "00", "logrecno": f"{n:07d}", **area} for n, area in enumerate(areas, 1)]
            out.writestr(f"{code}geo2010.ur1", "".join("".join(row.get(name, "").ljust(width) for name, width in widths) + "\n" for row in rows))
            for (file, part), figures in PARTS_2010.items():
                if file == code:
                    lines = (parts or {}).get((file, part), figures)
                    out.writestr(f"{code}{part:05d}2010.ur1", "".join(f"SF1ST,{code.upper()},000,{part:02d},{n:07d},{text}\n" for n, text in enumerate(lines, 1)))
            counts = "".join(f"{code}{part:05d}2010.ur1|2011-06-13 11:57:57|1|{len(lines)}|\n" for (file, part), lines in PARTS_2010.items() if file == code)
            out.writestr(f"{code}2010.ur1.prd.packinglist.txt", (packed or {}).get(code, PACKED) + counts)
    for path in sorted(folder.iterdir()):
        digest = sha256(path.read_bytes()).hexdigest()
        kept = retained_path(path, digest)
        shutil.copy(path, kept)
        register_artifact(da.SOURCE_ID, f"https://www2.census.gov/x/{path.name}", str(kept), f"decennial_sf1:2010:/x/{path.name}", status="downloaded",
                          checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)



def _load_2010() -> dict[str, object]:
    connector = da.DecennialAreasConnector(2010)
    run_connector(connector)
    return connector.result


def test_every_2010_file_and_fact_is_listed() -> None:
    names = {name.rsplit("/", 1)[-1] for name in products()["decennial_sf1"].folders_for(2010)[0]["files"]}
    assert names == {f"{code}2010.ur1.zip" for code in da.FILES} | {"groups.json", "variables.json"}
    facts = da.facts(2010)
    tables = [table for group in facts["universes"].values() for table in group]
    levels = [level for group in facts["area_codes"].values() for level in group]
    assert len(tables) == len(set(tables)) == 333 and len(levels) == len(set(levels))
    assert sum(int(item.split(":")[1]) for item in da.facts(2010)["area_list"].split()) == 500  # the documented length of a line


@pytest.mark.db
def test_the_2010_census_beside_2020(database: bool, tmp_path: Path) -> None:
    _package(tmp_path / "in")
    _load()
    _package_2010(tmp_path / "old")
    result = _load_2010()
    assert (result["tables_loaded"], result["areas"], result["areas_printed_twice_and_equal"], result["rows_loaded"]) == (3, 4, 1, 11)  # the block has no median
    assert _rows("SELECT geoid, sumlev FROM fact.decennial_area WHERE census_year = 2010 ORDER BY area_no") == [
        ("0100000US", "010"), ("0400000US50", "040"), ("610U200US50ADD", "610"), ("1000000US500019601001000", "100")]
    assert _rows("SELECT * FROM fact.decennial_numbers('P012002', 2010, '100', '50')") == [("1000000US500019601001000", "Block 1000", 5)]
    assert _rows("SELECT * FROM fact.decennial_numbers('P012AA02', 2020, '100', '50')") == [("1000000US500010001001000", "Block 1000", 5)]
    assert _rows("SELECT table_id, title, figures FROM fact.decennial_profile('0400000US50', 2010) ORDER BY table_key") == [
        ("P1", "TITLE P1", [20]), ("P12", "TITLE P12", [20, 9, 11]), ("P13", "TITLE P13", [41.5, 40.4])]
    assert _rows("SELECT universe, count(*) FROM fact.decennial_table WHERE census_year = 2010 GROUP BY 1") == [("Total population", 3)]
    assert _load_2010()["tables_loaded"] == _load()["tables_loaded"] == 0


@pytest.mark.db
@pytest.mark.parametrize(("parts", "packed", "message"), [
    ({("vt", 1): ["20,20,9,11"]}, None, "4 lines, but the lists of areas and parts promise 5"),
    ({("vt", 1): ["20,20,9,11", "6,5,5,0"]}, None, "not the area's printed total"),
    (None, {"vt": "p1|1:1|\np12|1:2|\np13|2:2|\n"}, "name other tables than the national one"),
    (None, dict.fromkeys(("us", "vt"), "p1|1:1|\np12|1:4|\np13|2:2|\n"), "disagree about table P12"),
])
def test_damaged_2010_files_stop_the_load(database: bool, tmp_path: Path, parts: dict[tuple[str, int], list[str]] | None, packed: dict[str, str] | None, message: str) -> None:
    _package_2010(tmp_path / "old", parts, packed)
    with pytest.raises(DamagedFileError, match=message):
        _load_2010()
    assert _rows("SELECT count(*) FROM fact.decennial_value") == [(0,)]


# --- 2000 -------------------------------------------------------------------------------------------------------------
AREAS_2000 = {
    "us": [{"sumlev": "010", "name": "United States", "pop100": "30", "hu100": "12"},
           {"sumlev": "040", "state": "50", "name": "Vermont", "pop100": "20", "hu100": "7", "exi": "9", "intptlat": "+44023032", "intptlon": "-072674848"},
           {"sumlev": "500", "geocomp": "53", "state": "50", "cd106": "00", "name": "District", "pop100": "8", "hu100": "3"}],
    "vt": [{"sumlev": "040", "state": "50", "name": "Vermont", "pop100": "20", "hu100": "7", "exi": "!", "intptlat": "+44023032", "intptlon": "-072674848"},
           {"sumlev": "101", "state": "50", "county": "001", "tract": "960100", "blkgrp": "1", "block": "1000", "name": "Block 1000", "pop100": "5", "hu100": "0"},
           {"sumlev": "500", "state": "50", "cd106": "00", "name": "District", "pop100": "20", "hu100": "7"},
           {"sumlev": "500", "geocomp": "53", "state": "50", "cd106": "00", "name": "District", "pop100": "9", "hu100": "4"},  # one too many, as printed
           {"sumlev": "287", "state": "50", "aianhh": "1505", "aihhtli": "T", "aitsce": "165", "name": "Trust land", "pop100": "1", "hu100": "0"}],
}
#: P002 counts urban and rural people in the national file only.
PARTS_2000 = {("us", 1): ["30,30,18,12", "20,20,8,12", "8,8,0,8"], ("vt", 1): ["20,20,0,0", "5,5,0,0", "20,20,0,0", "9,9,0,0", "1,1,0,0"],
              ("us", 2): ["35.3", "37.7", "31.0"], ("vt", 2): ["37.7", "37.7", "30.0", "50.0"]}


def _package_2000(folder: Path, monkeypatch: pytest.MonkeyPatch, parts: dict[tuple[str, int], list[str]] | None = None, medians: tuple[str, ...] = ()) -> None:
    folder.mkdir(exist_ok=True)
    known = da.facts(2000) | {"median_pairs": {"tables": medians, "pairs": [["37.8", "37.7"]]}, "part_sizes": [4, 1], "not_in_states": {"parts": [2], "levels": ["101"]}}
    monkeypatch.setattr(da, "facts", lambda year: known)
    monkeypatch.setitem(da.CENSUSES, 2000, replace(da.CENSUSES[2000], zip_per_part=2))
    fields = {"PCT008": ["Median age"], "P002": ["Total", "Total!!Urban", "Total!!Rural"], "P001": ["Total"]}
    (folder / "groups.json").write_text(json.dumps({"groups": [{"name": t, "description": f"TITLE {t} [{len(n)}]"} for t, n in fields.items()]}))
    (folder / "variables.json").write_text(json.dumps({"variables": {
        f"{t}{n:03d}": {"label": label, "group": t} for t, labels in fields.items() for n, label in enumerate(labels, 1)}}))
    widths = [(name.lstrip("-"), int(width)) for name, width in (item.split(":") for item in known["area_list"].split())]
    for code, areas in AREAS_2000.items():
        rows = [{"fileid": "uSF1", "stusab": code.upper(), "geocomp": "00", "logrecno": f"{n:07d}", **area} for n, area in enumerate(areas, 1)]
        texts = {"geo": "".join("".join(row.get(name, "").ljust(width) for name, width in widths) + "\n" for row in rows)}
        for (file, part), figures in PARTS_2000.items():
            if file == code:
                numbers = [n for n, area in enumerate(areas, 1) if part == 1 or area["sumlev"] != "101"]
                lines = (parts or {}).get((file, part), figures)
                texts[f"{part:05d}"] = "".join(f"uSF1,{code.upper()},000,{part:02d},{n:07d},{text}\n" for n, text in zip(numbers, lines, strict=False))
        for part, text in texts.items():
            with zipfile.ZipFile(folder / f"{code}{part}_uf1.zip", "w") as out:
                out.writestr(f"{code}{part}.uf1", text)
    for path in sorted(folder.iterdir()):
        digest = sha256(path.read_bytes()).hexdigest()
        kept = retained_path(path, digest)
        shutil.copy(path, kept)
        register_artifact(da.SOURCE_ID, f"https://www2.census.gov/y/{path.name}", str(kept), f"decennial_sf1:2000:/y/{path.name}", status="downloaded",
                          checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


def _load_2000() -> dict[str, object]:
    connector = da.DecennialAreasConnector(2000)
    run_connector(connector)
    return connector.result


def test_the_tables_of_2000_fill_their_parts() -> None:
    known = da.facts(2000)
    tables = [table for group in known["universes"].values() for table in group]
    levels = [level for group in known["area_codes"].values() for level in group]
    assert len(tables) == len(set(tables)) == 286 and len(levels) == len(set(levels))
    assert (len(known["part_sizes"]), sum(known["part_sizes"])) == (39, 8113)
    assert sum(int(item.split(":")[1]) for item in known["area_list"].split()) == 400  # the documented length of a line
    assert da.fill_parts(["H001", "PCT012A", "P012A", "P018", "PCT001"], dict.fromkeys(("H001", "PCT012A", "P012A", "P018", "PCT001"), 2), [4, 2, 4]) == {
        "P018": (1, 2), "P012A": (1, 2), "PCT001": (2, 2), "PCT012A": (3, 2), "H001": (3, 2)}
    with pytest.raises(DamagedFileError, match="do not fill part 1"):
        da.fill_parts(["P001"], {"P001": 3}, [2])
    with pytest.raises(DamagedFileError, match="no part is left for table P002"):
        da.fill_parts(["P001", "P002"], {"P001": 2, "P002": 1}, [2])


@pytest.mark.db
def test_the_2000_census(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _package_2000(tmp_path / "older", monkeypatch)
    result = _load_2000()
    assert (result["tables_loaded"], result["areas"], result["areas_printed_twice_and_equal"], result["rows_loaded"], result["areas_corrected_by_the_national_file"]) == (3, 6, 1, 17, 1)
    assert _rows("SELECT geoid, sumlev, exi, intptlat::text, intptlon::text FROM fact.decennial_area WHERE census_year = 2000 ORDER BY area_no") == [
        ("0100000US", "010", None, None, None), ("0400000US50", "040", "9", "44.023032", "-72.674848"),
        ("5000653US5000", "500", None, None, None),
        ("1000000US500019601001000", "101", None, None, None), ("5000600US5000", "500", None, None, None),
        ("2870000US501505T165", "287", None, None, None)]
    assert _rows("SELECT figures FROM fact.decennial_profile('5000653US5000', 2000) WHERE table_id = 'P001'") == [([8],)]  # the nation's figure
    assert _rows("SELECT * FROM fact.decennial_numbers('P001001', 2000, '100', '50')") == [("1000000US500019601001000", "Block 1000", 5)]
    assert _rows("SELECT table_id, title, figures FROM fact.decennial_profile('0400000US50', 2000) ORDER BY table_key") == [
        ("P001", "TITLE P001", [20]), ("P002", "TITLE P002", [20, 8, 12]), ("PCT008", "TITLE PCT008", [37.7])]  # the national file knows urban and rural
    assert _load_2000()["tables_loaded"] == 0


@pytest.mark.db
@pytest.mark.parametrize(("parts", "message"), [
    ({("vt", 2): ["37.7", "37.7", "30.0"]}, "6 lines, but the lists of areas and parts promise 7"),
    ({("vt", 1): ["21,20,0,0", "5,5,0,0", "20,20,0,0", "9,9,0,0", "1,1,0,0"]}, "1 areas whose figures differ"),
])
def test_damaged_2000_files_stop_the_load(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parts: dict[tuple[str, int], list[str]], message: str) -> None:
    _package_2000(tmp_path / "older", monkeypatch, parts)
    with pytest.raises(DamagedFileError, match=message):
        _load_2000()


def test_parts_of_consolidated_cities_have_an_id_in_2010(tmp_path: Path) -> None:
    """The IDs of 2020 for the same levels: state, urban area, city, place."""
    areas = [{"sumlev": "463", "name": "Milford city (part)"}, {"sumlev": "465", "place": "47515", "name": "Milford city (balance) (part)"}]
    lines = ["".join((area | {"geocomp": "00", "state": "09", "ua": "10162", "concit": "47500"}).get(name.lstrip("-"), "").ljust(int(width))
                     for name, width in (item.split(":") for item in da.facts(2010)["area_list"].split())) for area in areas]
    path = tmp_path / "ct.txt"
    path.write_text("\n".join(lines) + "\n")
    _, source = da._fixed_areas(2010, repr(str(path)))
    found = da.duckdb.connect().execute(f"SELECT geoid, odd FROM {source} ORDER BY sumlev").fetchall()
    assert [(geoid[:3], geoid.split("US")[1], odd) for geoid, odd in found] == [("463", "091016247500", False), ("465", "09101624750047515", False)]


@pytest.mark.db
def test_a_known_pair_of_medians_is_accepted_and_the_national_one_is_kept(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _package_2000(tmp_path / "older", monkeypatch, {("vt", 2): ["37.8", "37.7", "30.0", "50.0"]}, medians=("PCT008",))
    assert _load_2000()["tables_loaded"] == 3
    assert _rows("SELECT figures FROM fact.decennial_profile('0400000US50', 2000) WHERE table_id = 'PCT008'") == [([37.7],)]


@pytest.mark.db
@pytest.mark.parametrize(("parts", "medians"), [
    ({("vt", 2): ["37.8", "37.7", "30.0", "50.0"]}, ()),  # a known pair, in a table that is not listed
    ({("vt", 2): ["37.9", "37.7", "30.0", "50.0"]}, ("PCT008",)),  # another pair
    ({("vt", 2): [".", "37.7", "30.0", "50.0"]}, ("PCT008",)),  # no median at all
    ({("vt", 1): ["21,20,0,0", "5,5,0,0", "20,20,0,0", "9,9,0,0", "1,1,0,0"]}, ("PCT008",)),  # another table
])
def test_any_other_difference_still_stops_the_load(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parts: dict[tuple[str, int], list[str]], medians: tuple[str, ...]) -> None:
    _package_2000(tmp_path / "older", monkeypatch, parts, medians)
    with pytest.raises(DamagedFileError, match="1 areas whose figures differ"):
        _load_2000()


def test_only_the_median_ages_of_2000_may_differ_and_only_in_four_pairs() -> None:
    known = da.facts(2000)["median_pairs"]
    assert known["tables"] == ["P013", *(f"P013{letter}" for letter in "ABCDEFGHI")]
    assert known["pairs"] == [["32.1", "32.0"], ["32.6", "32.5"], ["16.2", "16.1"], ["0.5", "1.0"]]  # state, nation
    assert "median_pairs" not in da.facts(2010)
