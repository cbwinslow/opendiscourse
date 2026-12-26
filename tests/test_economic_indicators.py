"""Economic indicators: both file layouts, what must stop a load, and replacing only the program that changed."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
from test_national_statistics import Keep, keep, load, query  # noqa: F401

from opendiscourse_research.files import DamagedFileError, members
from opendiscourse_research.ingestion import census_files
from opendiscourse_research.ingestion import economic_indicators as ei
from opendiscourse_research.ingestion.census_files import (
    CensusFilesConnector,
    products,
    select_files,
)
from opendiscourse_research.providers.census import DirectoryEntry
from opendiscourse_research.web import queries, series

FILE = """CATEGORIES
cat_idx,cat_code,cat_desc,cat_indent
1,TOTAL,"Total, all",0
2,FOOD,Food,1
3,BREAD,Bread,2
4,CARS,Cars,1


DATA TYPES
dt_idx,dt_code,dt_desc,dt_unit
1,SM,Sales,MLN$


ERROR TYPES
et_idx,et_code,et_desc,et_unit
1,E_SM,"Error of sales",PCT


GEO LEVELS
geo_idx,geo_code,geo_desc
1,NE,Nebraska
2,MW,Midwest


TIME PERIODS
per_idx,per_name
1,Jan-1992
2,Feb-1992
NOTES
"<b>Z</b> = rounds to zero."
""


DATA UPDATED ON
Wednesday, 16-Dec-26 07:30:39 EST


DATA
per_idx,cat_idx,dt_idx,et_idx,geo_idx,is_adj,val
1,1,1,0,1,0,12.50
2,3,0,1,2,1,(S)
"""
OLD = """CATEGORIES
cat_code,cat_desc,cat_indent
T,Total,0

DATA TYPES
dat_code,dat_desc,dt_unit
SH,Shipments,K

ERROR TYPES
err_code,err_desc,err_unit
E_SH,Error,PCT

GEO LEVELS
geo_code,geo_desc
NE,Northeast Total

DATA UPDATED ON
Saturday, 28-Sep-19 02:01:21 EDT

DATA
per_idx,cat_idx,dt_idx,et_idx,geo_idx,is_adj,val
2000,T,SH,NE,0,1,2,3,4,5,6,7,8,9,10,11,NA
2000,T,0,E_SH,NE,0,1,2,3,4,5,6,7,8,9,10,11,A
"""


def archive(path: Path, text: str = FILE, program: str = "MARTS") -> Path:
    with ZipFile(path, "w") as zipped:
        zipped.writestr("/README", "how to read it")
        zipped.writestr(f"{program}-mf.csv", text)
    return path


def read(path: Path) -> dict[str, list[tuple[Any, ...]]]:
    [member] = members(path, ei.indicator_file)
    rows: dict[str, list[tuple[Any, ...]]] = {}
    for _, (table, row) in ei.read_indicators(member, 2026):
        rows.setdefault(table.removeprefix("economic_indicator_"), []).append(row)
    return rows


def test_a_file_is_read_with_codes_in_place_of_numbers(tmp_path: Path) -> None:
    rows = read(archive(tmp_path / "a.zip"))
    assert rows["value"] == [
        ("MARTS", "TOTAL", "SM", "NE", False, date(1992, 1, 1), Decimal("12.50"), None),
        ("MARTS", "BREAD", "E_SM", "MW", True, date(1992, 2, 1), None, "(S)"),
    ]
    assert [(row[2], row[4]) for row in rows["code"] if row[1] == "category"] == [("TOTAL", None), ("FOOD", "TOTAL"), ("BREAD", "FOOD"), ("CARS", "TOTAL")]
    assert ("MARTS", "category", "TOTAL", 1, None, "Total, all", None, None) in rows["code"]
    assert {row[2]: row[7] for row in rows["code"] if row[1] == "area"} == {"NE": "31", "MW": None}
    assert rows["program"] == [("MARTS", ei.PROGRAMS["MARTS"], "month", datetime(2026, 12, 16, 12, 30, 39, tzinfo=UTC), '"<b>Z</b> = rounds to zero."\n""')]


def test_quarters_and_a_file_without_errors(tmp_path: Path) -> None:
    text = FILE.replace("Jan-1992", "Q1-1992").replace("Feb-1992", "Q2-1992").replace("dt_idx,et_idx,geo", "dt_idx,geo").replace("1,1,1,0,1,0,12.50", "1,1,1,1,0,-3").replace("2,3,0,1,2,1,(S)", "2,3,1,2,1,4")
    rows = read(archive(tmp_path / "a.zip", text))
    assert [row[5:7] for row in rows["value"]] == [(date(1992, 1, 1), -3), (date(1992, 4, 1), 4)] and rows["program"][0][2] == "quarter"


def test_the_older_layout_has_a_line_for_a_year(tmp_path: Path) -> None:
    rows = read(archive(tmp_path / "a.zip", OLD, "MHS"))
    assert len(rows["value"]) == 24 and rows["value"][11] == ("MHS", "T", "SH", "NE", False, date(2000, 12, 1), None, "NA")
    assert rows["value"][13] == ("MHS", "T", "E_SH", "NE", False, date(2000, 2, 1), 2, None)
    assert [row[7] for row in rows["code"] if row[1] == "area"] == [None], "the Northeast is not Nebraska"


@pytest.mark.parametrize(("old", "new"), [
    ("12.50", "12,50"), ("12.50", "NaN"), ("12.50", "Q"), ("1,1,1,0,1,0,", "1,9,1,0,1,0,"), ("1,1,1,0,1,0,", "9,1,1,0,1,0,"), ("1,1,1,0,1,0,", "1,1,0,0,1,0,"),
    ("1,1,1,0,1,0,", "1,1,1,1,1,0,"), ("1,1,1,0,1,0,", "1,1,1,0,1,2,"), ("Jan-1992", "1992"), ("Jan-1992", "Q1-1992"), ("16-Dec-26", "16-Dez-26"), (" EST", " UTC"),
    ("is_adj,val", "val,is_adj"), ("4,CARS", "4,FOOD"), ("4,CARS", "3,CARS"), ("Cars,1", "Cars,x"), ("GEO LEVELS", "PLACES"), ("CATEGORIES\n", "New text\nCATEGORIES\n"),
])
def test_anything_unexpected_stops(tmp_path: Path, old: str, new: str) -> None:
    assert old in FILE
    with pytest.raises(DamagedFileError):
        read(archive(tmp_path / "a.zip", FILE.replace(old, new, 1)))


def test_an_unknown_program_stops(tmp_path: Path) -> None:
    with pytest.raises(DamagedFileError, match="not a program we know"):
        read(archive(tmp_path / "a.zip", program="NEW"))


def test_the_catalog_names_every_program_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(census_files, "remote_entry", lambda url, name=None: DirectoryEntry(name or url, url, 1))
    product = products()["economic_indicators"]
    connector = CensusFilesConnector(product, 2026)
    connector.files = select_files(product, 2026)
    specs = [connector._spec(file.url) for file in connector.files]
    assert sorted(spec.filename.rsplit("/", 1)[-1].removesuffix(".zip") for spec in specs) == sorted(ei.PROGRAMS)
    assert len({spec.artifact_key for spec in specs}) == len(ei.PROGRAMS)


@pytest.fixture
def small(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(ei, "PROGRAMS", {name: ei.PROGRAMS[name] for name in ("MARTS", "MHS")})
    yield


def publish(keep: Keep, folder: Path, program: str, text: str) -> None:  # noqa: F811
    keep("economic_indicators", 2026, f"{program}.zip", archive(folder / "made.zip", text, program).read_bytes().decode("latin-1"))


@pytest.mark.db
def test_only_the_program_that_changed_is_replaced(keep: Keep, tmp_path: Path, small: None) -> None:  # noqa: F811
    publish(keep, tmp_path, "MARTS", FILE)
    with pytest.raises(ei.IncompleteIndicatorsError, match="MHS"):
        load("economic_indicators", 2026)
    publish(keep, tmp_path, "MHS", OLD + "2014,T,SH,NE,0" + ",343434" * 12 + "\n")
    made = load("economic_indicators", 2026)
    assert made["rows"] == {"economic_indicator_program": 2, "economic_indicator_code": 12, "economic_indicator_value": 38}
    assert load("economic_indicators", 2026)["already_loaded"]
    assert query("SELECT count(*), max(value) FROM fact.economic_indicator WHERE program = 'MHS'") == [(24, 11)], "the test numbers of 2014 stay out of the view"
    before = dict(query("SELECT program, file_no FROM fact.economic_indicator_program"))
    publish(keep, tmp_path, "MARTS", FILE.replace("12.50", "13"))
    assert load("economic_indicators", 2026)["files"] == 1
    after = dict(query("SELECT program, file_no FROM fact.economic_indicator_program"))
    assert after["MHS"] == before["MHS"] and after["MARTS"] != before["MARTS"]
    assert query("SELECT category, measure, is_error, unit, area, state_fips, value FROM fact.economic_indicator WHERE program = 'MARTS' ORDER BY period_start") == [
        ("Total, all", "Sales", False, "MLN$", "Nebraska", "31", 13), ("Bread", "Error of sales", True, "PCT", "Midwest", None, None)]


@pytest.mark.db
def test_a_series_is_found_by_words_and_by_id(keep: Keep, tmp_path: Path, small: None) -> None:  # noqa: F811
    publish(keep, tmp_path, "MARTS", FILE)
    publish(keep, tmp_path, "MHS", OLD + "2014,T,SH,NE,0" + ",343434" * 12 + "\n")
    load("economic_indicators", 2026)
    with queries.connect_readonly() as conn:
        [sales] = series.find_series(conn, "retail sales", source="census")["series"]
        assert (sales["id"], sales["title"], sales["unit"], sales["frequency"]) == ("census:MARTS:SM.TOTAL.NE.NSA", "Sales: Total, all", "Dollars", "Monthly")
        assert series.find_series(conn, "bread", source="census")["series"] == [], "only an error is published for bread"
        found = series.get_series(conn, sales["id"].lower())
        assert found is not None and found["values"] == [{"period": "1992-01-01", "amount": 12_500_000.0, "status": None}] and len(found["files"]) == 1
        homes = series.get_series(conn, "census:MHS:SH.T.NE.NSA")
        assert homes is not None and homes["series"]["last_period"] == "2000-12-01", "test numbers of 2014 are not figures"
        assert [value["amount"] for value in homes["values"][:2]] == [None, 11_000.0] and homes["values"][0]["status"] == "NA"
        assert series.get_series(conn, "census:MARTS:SM.FOOD.NE.NSA") is None
