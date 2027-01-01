"""The 2020 census of the island territories: tables per territory, one list of areas from three files, and no effect on the national census."""

from __future__ import annotations

import json
import shutil
import zipfile
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import pytest
from db_cluster import cloned_database

pytest.importorskip("duckdb", reason="needs the ingest extra")
pytest.importorskip("openpyxl", reason="needs the ingest extra")
import openpyxl
from test_decennial_areas import _load as load_nation
from test_decennial_areas import _package as package_nation

from opendiscourse_research.artifact_storage import retained_path
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import decennial_areas as da
from opendiscourse_research.ingestion import decennial_islands as di
from opendiscourse_research.ingestion.census_files import products
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.models.decennial_area import AREA_COLUMNS_2020
from opendiscourse_research.repositories.legislation import register_artifact

#: (GEOID, level, name, people, homes); the profile knows the first two and a village that the detailed tables leave out.
AREAS = [("0400000US66", "040", "Guam", 30, 12), ("1600000US6631000", "160", "Hagåtña CDP", 20, 7), ("1400000US66010000100", "140", "Tract 1", 30, 12),
         ("1500000US660100001001", "150", "Block Group 1", 30, 12), ("0900000US66010000100", "090", "Part", 30, 12), ("0910000US66010000100", "091", "Part", 30, 12),
         ("1600000US6600001", "160", "Small CDP", 4, 2), ("1000000US660100001001000", "100", "Block 1000", 5, 3)]
DETAIL = [1, 2, 0, 3, 4, 5]  # another order than in the housing count
PROFILE = [1, 0, 6]


def _workbooks(folder: Path, profile: list[tuple[object, ...]] | None = None) -> None:
    book = openpyxl.Workbook()
    sizes = book.active
    sizes.title = "Table Segments"
    for row in (["H1 Matrix", None, None, None, None, "All Other Tables Matrix"], ["Segment", "Table ID", "TOTAL_RECORDS", "Order"] * 2,
                ["1", "H1", "1", "1", None, "2", "P3", "2", "1"], [None, None, None, None, None, "2", "P1", "1", "2"], [None, None, None, None, None, "3", "PBG9", "2", "1"]):
        sizes.append(row)
    book.save(folder / "2020-iac-dhc-guam-table-matrix.xlsx")
    book = openpyxl.Workbook()
    matrix = book.active
    matrix.title = "Table Matrix"
    matrix.append(["2020 Island Area Census of Guam"])
    matrix.append(["Table number", "Table contents", "Data dictionary reference name", "Segment", "Max size"])
    for line in profile or [
        ("gu1", "SEX [2]", None), ("gu1", "Universe: Total population", None), ("gu1", "Total:", "DPGU0010001"), ("gu1", "Male", "DPGU0001002"),
        ("gu65", "MEAN HOUSEHOLD INCOME [1]", None), ("gu65", "Universe: Households", None), ("gu66", "Mean household income", "DPGU0650001"),
        ("gu66", "MEDIAN AGE [2]", None), ("gu66", "Universe: Total population", None), ("gu66", "Median age --", None), ("gu66", "Both sexes", "DPGU0660001"), ("gu66", "Male", "DPGU0660002")]:
        matrix.append(line)
    sizes = book.create_sheet("Table Segments")
    for row in (["Segment", "Table Sort Order in Segment", "Table ID", "TOTAL_RECORDS"], ["1", "1", "GU1", "2"], ["1", "2", "GU65", "1"], ["1", "3", "GU66", "2"]):
        sizes.append(row)
    book.save(folder / "2020-iac-guam-table-matrix.xlsx")
    groups = {"H1": ("HOUSING UNITS", "Housing units"), "P1": ("TOTAL POPULATION", "Total population"), "P3": ("RACE", "Total population"), "PBG9": ("INCOME", "Households")}
    (folder / "dhcgu-groups.json").write_text(json.dumps({"groups": [{"name": n, "description": t, "universe ": u} for n, (t, u) in groups.items()]}))
    labels = {"H1_001N": " !!Total", "P1_001N": " !!Total", "P3_001N": " !!Total:", "P3_002N": " !!Total:!!Chamorro", "PBG9_001N": " !!Total:", "PBG9_002N": " !!Total:!!Less than $2,500"}
    (folder / "dhcgu-variables.json").write_text(json.dumps({"variables": {"GEO_ID": {"label": "Geography"}} | {k: {"label": v} for k, v in labels.items()}}))


def _package(folder: Path, parts: dict[str, list[str]] | None = None, areas: dict[str, list[int]] | None = None, renamed: bool = False) -> None:
    folder.mkdir(exist_ok=True)
    _workbooks(folder)
    places = {"h1.dhc": list(range(len(AREAS))), "dhc": DETAIL, "dp": PROFILE} | (areas or {})
    figures = {
        "h1.dhc 1": [str(AREAS[i][4]) for i in places["h1.dhc"]], "dhc 2": [f"{AREAS[i][3]}|7|{AREAS[i][3]}" for i in places["dhc"]],
        "dhc 3": ["9|." if AREAS[i][1] not in di.SMALLEST else "" for i in places["dhc"]], "dp 1": [f"{AREAS[i][3]}|9|51234|38.5|." for i in places["dp"]]} | (parts or {})
    for ending, listed in places.items():
        with zipfile.ZipFile(folder / f"gu2020.{ending}.zip", "w") as out:
            lines = []
            for line, i in enumerate(listed, 1):
                geoid, level, name, people, homes = AREAS[i]
                row = dict.fromkeys(AREA_COLUMNS_2020, "") | {
                    "fileid": "DP" if ending == "dp" else "DHCGU", "stusab": "GU", "sumlev": level, "geovar": "00", "geocomp": "00", "chariter": "000", "cifsn": "00", "logrecno": f"{line:07d}",
                    "geoid": geoid, "name": "Agana" if renamed and ending == "dhc" and i == 1 else name, "state": "66", "pop100": str(people) if ending == "dp" else ".", "hu100": str(homes) if ending == "dp" else "."}
                lines.append("|".join(row.values()))
            out.writestr(f"gugeo2020.{ending}", ("\n".join(lines) + "\n").encode("latin-1"))
            for key, texts in figures.items():
                if key.split()[0] == ending:
                    number = int(key.split()[1])
                    out.writestr(f"gu{number:05d}2020.{ending}", "".join(f"X|GU|000|{number:02d}|{n:07d}|{text}\n" for n, text in enumerate(texts, 1) if text))
    for path in sorted(folder.iterdir()):
        digest = sha256(path.read_bytes()).hexdigest()
        kept = retained_path(path, digest)
        shutil.copy(path, kept)
        register_artifact(da.SOURCE_ID, f"https://www2.census.gov/i/{path.name}", str(kept), f"{di.DOWNLOAD}:2020:/i/{path.name}", status="downloaded",
                          checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    monkeypatch.setattr(settings, "free_space_floor_gb", 0)
    monkeypatch.setattr(da, "FILES", {"us": 0, "vt": 50})
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    with cloned_database():
        sync_inventory()
        yield


def _load(**options: object) -> dict[str, object]:
    connector = di.IslandAreasConnector("gu", **options)  # type: ignore[arg-type]
    run_connector(connector)
    return connector.result


def _rows(query: str) -> list[tuple[object, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(query)]


NATION = ("SELECT v.*, t.source_digest, t.loaded_at FROM fact.decennial_value v JOIN fact.decennial_table t USING (table_key) WHERE t.product = 'decennial_dhc' ORDER BY v.table_key, v.area_no")


def test_every_file_of_the_four_is_listed() -> None:
    names = {name["name"] if isinstance(name, dict) else name.rsplit("/", 1)[-1] for folder in products()[di.DOWNLOAD].folders_for(2020) for name in folder["files"]}
    for code in da.ISLANDS:
        assert set(di.IslandAreasConnector(code)._wanted().values()) <= names
        assert sum(name.endswith("-phc-table01.csv") for name in names) == 4
    with pytest.raises(ValueError, match="the territories are as, gu, mp, vi, not pr"):
        di.IslandAreasConnector("pr")


def test_the_workbooks_slips_are_put_right_and_others_refused(tmp_path: Path) -> None:
    _workbooks(tmp_path)
    tables = di.read_profile_tables(tmp_path / "2020-iac-guam-table-matrix.xlsx", di.SHIFTS["gu"])
    assert [(t.key, t.table_id, t.title, t.first, t.fields) for t in tables] == [
        (2020551001, "GU1", "SEX", 1, (("DPGU0010001", "Total:"), ("DPGU0010002", "Male"))), (2020551002, "GU65", "MEAN HOUSEHOLD INCOME", 3, (("DPGU0650001", "Mean household income"),)),
        (2020551003, "GU66", "MEDIAN AGE", 4, (("DPGU0660001", "Median age --!!Both sexes"), ("DPGU0660002", "Median age --!!Male")))]
    _workbooks(tmp_path, [("gu1", "SEX [2]", None), ("gu1", "Universe: Total population", None), ("gu1", "Total:", "DPGU0010001"), ("gu1", "Male", "DPGU0010003")])
    with pytest.raises(DamagedFileError, match="figure DPGU0010003 stands where DPGU0010002 belongs"):
        di.read_profile_tables(tmp_path / "2020-iac-guam-table-matrix.xlsx", 5)


@pytest.mark.db
def test_a_territory_beside_the_nation(database: None, tmp_path: Path) -> None:
    package_nation(tmp_path / "us")
    load_nation()
    before, people = _rows(NATION), _rows("SELECT * FROM fact.decennial_numbers('P0010001', 2020, '050')")
    _package(tmp_path / "gu")
    result = _load()
    assert (result["tables_loaded"], result["tables_published"], result["areas"], result["rows_loaded"]) == (7, 7, 8, 8 + 6 + 6 + 3 + 9)
    assert _rows("SELECT area_no, name, pop100, hu100 FROM fact.decennial_area WHERE state = '66' ORDER BY 1")[:3] == [
        (660000001, "Guam", 30, 12), (660000002, "Hagåtña CDP", 20, 7), (660000003, "Tract 1", None, None)]
    # Each figure stands with its own area, although the three files count their lines differently.
    assert _rows("SELECT name, figure FROM fact.decennial_numbers('P3_001N', 2020, '160', '66')") == [("Hagåtña CDP", 20.0)]
    assert _rows("SELECT name, figure FROM fact.decennial_numbers('DPGU0660001', 2020, '160', '66') ORDER BY 1") == [("Hagåtña CDP", 38.5), ("Small CDP", 38.5)]
    assert _rows("SELECT name, figure FROM fact.decennial_numbers('H1_001N', 2020, '100', '66')") == [("Block 1000", 3.0)]
    with connect() as conn, pytest.raises(Exception, match="no field P3_001N"):
        conn.execute("SELECT * FROM fact.decennial_numbers('P3_001N', 2020, '160')").fetchall()
    # Neither load touches the other's rows, whichever runs again.
    assert _rows(NATION) == before and _rows("SELECT * FROM fact.decennial_numbers('P0010001', 2020, '050')") == people
    held = _rows("SELECT * FROM fact.decennial_area WHERE state = '66' ORDER BY area_no")
    assert load_nation()["tables_loaded"] == _load()["tables_loaded"] == 0
    load_nation(reload=True)
    assert _rows("SELECT * FROM fact.decennial_area WHERE state = '66' ORDER BY area_no") == held
    nation = _rows("SELECT * FROM fact.decennial_area WHERE state IS DISTINCT FROM '66' ORDER BY area_no")
    assert _load(reload=True)["tables_loaded"] == 7
    assert _rows("SELECT * FROM fact.decennial_area WHERE state IS DISTINCT FROM '66' ORDER BY area_no") == nation
    assert _rows("SELECT count(*) FROM fact.decennial_table") == [(len({row[0] for row in before}) + 7,)]


@pytest.mark.db
@pytest.mark.parametrize(("change", "message"), [
    ({"parts": {"dhc 3": ["9|.", "9|.", "9|.", "9|.", "", ""]}}, r"areas are missing at the levels 090 \(1 of 1\), 091 \(1 of 1\)"),
    ({"parts": {"dhc 3": ["9|.", "", "9|.", "", "", ""]}}, r"areas are missing at the levels 090 \(1 of 1\), 091 \(1 of 1\), 140"),
    ({"parts": {"dp 1": ["20|9|51234|38.5|.", "31|9|51234|38.5|.", "4|9|51234|38.5|."]}}, "the first figure is not the area's printed total"),
    ({"parts": {"h1.dhc 1": ["12", "8", "12", "12", "12", "12", "2", "3"]}}, "1 whose count differs from the profile's"),
    ({"areas": {"h1.dhc": [0, 1, 2, 3, 4, 5, 7]}}, "3 lines in the profile file, 3 different, 2 described as in the housing count"),
    ({"renamed": True}, "6 lines in the detail file, 6 different, 5 described as in the housing count"),
])
def test_damaged_files_stop_the_load(database: None, tmp_path: Path, change: dict[str, object], message: str) -> None:
    _package(tmp_path / "gu", **change)  # type: ignore[arg-type]
    with pytest.raises(DamagedFileError, match=message):
        _load()


@pytest.mark.db
def test_the_check_names_what_does_not_add_up(database: None, tmp_path: Path) -> None:
    from opendiscourse_research.data_checks import load_checks

    [check] = [item for item in load_checks() if item.id == "census-islands-add-up"]
    assert _rows(check.sql) == []
    _package(tmp_path / "gu")
    _load()
    found = dict(_rows(check.sql))  # type: ignore[arg-type]
    assert found["gu level 040 P1_001N"] == "30 held, 153836 published" and found["gu level 100 H1_001N"] == "3 held, 51555 published"
    assert found["as"] == "not loaded, although another territory is" and "gu level 140 P1_001N" not in found
