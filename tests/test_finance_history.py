"""Historical finances of each government: the three files of a year, the one short line, the reference tables, and refusing what does not fit."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import finance_history as history
from opendiscourse_research.ingestion import school_finance_early as early
from opendiscourse_research.ingestion.census_files import STATE_FIPS, IncompleteCoverageError
from opendiscourse_research.ingestion.government_finance import GOVERNMENTS_STATES
from test_national_statistics import keep, load, query, rows, written  # noqa: F401

PRODUCT = "government_finances_history"
ZIP = "_IndFin_1967-2012.zip"
ALL_IDS = '"ID","IDChanged","StateCode","TypeCode","County","Name","CensusReg","FIPS_State","Version","JacketUnit","ZeroData","Population","FirstYr","LastYr"\r\n'
CHANGES = (
    "SortCode,Current ID,Previous ID,ID Change Number (1 = First),Total # of ID Changes,Previous ID Reused,Name,Version,Jacket Unit Flag,First Year Previous ID Appears,"
    "Last Year Previous ID Appears,Date Added to File,Date ID in DB Changed,Code for Reason for ID Change,Annotations \r\n")


def head(part: str) -> str:
    first = list(history.IDENTITY) if part == "a" else ["SortCode", "Year4", "ID"]
    return ",".join(f'"{name}"' for name in [*first, *(heading for heading, _ in history.columns(part).values())]) + " \r\n"


def record(part: str, year: int = 1983, code: str = "011001001", fips: str = "01", population: str = "32259", region: str | None = "3", **figures: int) -> str:
    identity = [f"1,{year % 100},{year}", f'"{code}",0,"{code[:2]}","{code[2]}","{code[3:6]}","AUTAUGA COUNTY"', *([] if region is None else [f'"{region}"']),
        f'"{fips}",10000,"0930","DD","BB","BB","BB","BB","B","090208","RE","0","0","0",{population}']
    first = ",".join(identity) if part == "a" else f'1,{year},"{code}"'
    return first + "," + ",".join(str(figures.get(name, 0)) for name in history.columns(part)) + " \r\n"


def test_the_guide_lists_every_figure_once_and_every_government() -> None:
    names = [name for part in "abc" for name in history.columns(part)]
    assert (len(names), len(set(names))) == (529, 529)
    assert history.columns("a")["property_tax"] == ("Property Tax", "Property Tax (T01): Property Tax")
    assert tuple(history.published_counts()) == history.YEARS
    assert sum(sum(counts.values()) for counts in history.published_counts().values()) == 1_702_111


def test_a_line_keeps_its_codes_as_printed_and_each_figure_under_its_heading(tmp_path: Path) -> None:
    path = written(tmp_path, "IndFin83a.Txt", head("a") + record("a", total_revenue=942, property_tax=-3))
    [(table, row)] = rows(PRODUCT, path, "IndFin83a.Txt", 2012)
    assert (table, row["year"], row["government_id"], row["state_fips"], row["government_type"], row["census_county"]) == ("finance_history", 1983, "011001001", "01", 1, "001")
    assert (row["weight"], row["data_year"], row["school_level"], row["data_flag"], row["population"]) == (10000, "DD", "BB", "RE", 32259)
    assert (row["total_revenue"], row["property_tax"], row["general_revenue"]) == (942, -3, 0)
    [(table, row)] = rows(PRODUCT, written(tmp_path, "IndFin83c.Txt", head("c") + record("c", total_debt_outstanding=7)), "IndFin83c.Txt", 2012)
    assert (table, row["year"], row["government_id"], row["total_debt_outstanding"]) == ("finance_history_debt", 1983, "011001001", 7)


def test_a_point_for_population_and_the_federal_government_without_a_state(tmp_path: Path) -> None:
    text = head("a") + record("a", population=".") + record("a", code="006000000", fips="", region="")
    [(_, first), (_, second)] = rows(PRODUCT, written(tmp_path, "IndFin83a.Txt", text), "IndFin83a.Txt", 2012)
    assert (first["population"], second["state_fips"], second["census_region"], second["government_type"]) == (None, "00", None, 6)


def test_only_the_known_line_may_lack_its_region(tmp_path: Path) -> None:
    known = record("a", 2012, "154055104", "18", region=None, total_revenue=151)
    [(_, row)] = rows(PRODUCT, written(tmp_path, "IndFin12a.Txt", head("a") + known), "IndFin12a.Txt", 2012)
    assert (row["census_region"], row["state_fips"], row["weight"], row["total_revenue"]) == (None, "18", 10000, 151)
    with pytest.raises(DamagedFileError, match="values, expected"):
        rows(PRODUCT, written(tmp_path, "IndFin12a.Txt", head("a") + record("a", 2012, region=None)), "IndFin12a.Txt", 2012)


@pytest.mark.parametrize(("text", "message"), [
    (lambda: record("a", 1984), "in the file of 1983"),
    (lambda: record("a", fips="02"), "does not belong to FIPS code"),
    (lambda: record("a").replace(",0,0 \r\n", ",0,1.5 \r\n"), "not a whole number"),
])
def test_lines_that_do_not_fit_stop_the_load(tmp_path: Path, text: Callable[[], str], message: str) -> None:
    with pytest.raises(DamagedFileError, match=message):
        rows(PRODUCT, written(tmp_path, "IndFin83a.Txt", head("a") + text()), "IndFin83a.Txt", 2012)
    with pytest.raises(DamagedFileError, match="unexpected headings"):
        rows(PRODUCT, written(tmp_path, "IndFin83b.Txt", head("a")), "IndFin83b.Txt", 2012)


def test_the_two_reference_tables(tmp_path: Path) -> None:
    path = written(tmp_path, "ALLids.csv", ALL_IDS + '006000000,0,00,6,000,FEDERAL GOVERNMENT,,,A,0,0,"259,762,039",1971,1995\r\n')
    [(table, row)] = rows(PRODUCT, path, "ALLids.csv", 2012)
    assert (table, row["state_fips"], row["population"], row["first_year"], row["last_year"]) == ("finance_history_government", "00", 259762039, 1971, 1995)
    path = written(tmp_path, "IDxWalk.Txt", CHANGES + '1,"021004001","021025025",1,1,1,"BRISTOL BAY BOROUGH","A","0",67,81,"01/19/99","",1," " \r\n')
    [(table, row)] = rows(PRODUCT, path, "IDxWalk.Txt", 2012)
    assert (table, row["previous_id"], row["first_year"], row["last_year"], row["added_on"], row["applied_on"], row["note"]) == (
        "finance_history_id_change", "021025025", 1967, 1981, date(1999, 1, 19), None, None)


@pytest.mark.db
def test_the_archive_loads_whole_and_a_missing_government_is_refused(keep: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    states = {code: fips for code, fips in GOVERNMENTS_STATES.items() if fips in STATE_FIPS}
    monkeypatch.setattr(history, "published_counts", lambda: {1983: {"1": len(states)}})
    monkeypatch.setattr(early, "SYSTEMS", {1987: len(states)})

    def archive(short: int = 0) -> str:
        packed = BytesIO()
        with ZipFile(packed, "w") as out:
            for part in "abc":
                lines = [record(part, 1983, f"{code}1001001", fips, **({"total_revenue": 5} if part == "a" else {})) for code, fips in states.items()]
                out.writestr(f"IndFin83{part}.Txt", head(part) + "".join(lines[: len(lines) - (short if part == "b" else 0)]))
            out.writestr("elsec87.dat", "".join(school(1987, code=f"{code}5001001503") for code in states))
            out.writestr("ALLids.csv", ALL_IDS + "011001001,0,01,1,001,AUTAUGA COUNTY,3,01,A,0,0,43671,1967,2007\r\n")
            out.writestr("IDxWalk.Txt", CHANGES + '1,"021004001","021025025",1,1,1,"BRISTOL BAY BOROUGH","A","0",67,81,"01/19/99","03/25/98",1," " \r\n')
        return packed.getvalue().decode("latin-1")  # ``keep`` writes it back byte for byte

    keep(PRODUCT, 2012, ZIP, archive())
    assert load(PRODUCT, 2012)["rows"]["finance_history"] == len(states)
    assert query("SELECT count(*) AS n, sum(total_revenue) AS s FROM fact.finance_history") == [(len(states), 5 * len(states))]
    keep(PRODUCT, 2012, ZIP, archive(short=1))
    with pytest.raises(IncompleteCoverageError, match="1 governments are not in both"):
        load(PRODUCT, 2012)
    assert query("SELECT count(*) AS n FROM fact.finance_history_functions") == [(len(states),)]


def school(year: int, code: str = "015001001503", **figures: int) -> str:
    """One line of the 1987-1991 school files: 200 characters, then a figure every 12."""
    first = [" "] * 200
    for start, text in ((1, code), (18, "AUTAUGA CO SCH DIST"), (50, "3"), (51, "AUTAUGA COUNTY"), (81, "01001524000"), (92, "0006829"), (99, "86"), (101, "03"), (104, "0100240"),
            (111, "10000"), (116, "0930"), (159, "01"), (164, str(year % 100))):
        first[start - 1 : start - 1 + len(text)] = text
    names = [name for name, (_, begin) in early.columns().items() if begin <= year]
    width, places = (200, "{:012d}") if year == 1991 else (150, "{:+012d}")
    return "".join(first) + "".join(places.format(figures.get(names[i], 0) if i < len(names) else 0) for i in range(width)) + "\r\n"


def test_an_early_school_line_and_figures_not_asked_that_year(tmp_path: Path) -> None:
    [(table, row)] = rows(PRODUCT, written(tmp_path, "elsec87.dat", school(1987, t01=623, e12=11452, _19h=-1)), "elsec87.dat", 2012)
    assert (table, row["year"], row["state_fips"], row["system_id"], row["name"], row["government_type"]) == ("school_finance_early", 1987, "01", "015001001503", "AUTAUGA CO SCH DIST", "5")
    assert (row["nces_code"], row["reference_enrollment"], row["fips_code"], row["data_year"]) == ("0100240", 6829, "01001524000", "87")
    assert (row["t01"], row["e12"], row["_19h"], row["t03"], row["e17"]) == (623, 11452, -1, 0, None)


def test_the_file_of_1991_has_four_figures_in_other_places_than_its_guide_says(tmp_path: Path) -> None:
    [(_, row)] = rows(PRODUCT, written(tmp_path, "elsec91.dat", school(1991, t03=1, t09=2, t40=3, t41=4, e17=5)), "elsec91.DAT", 2012)
    assert (row["t09"], row["t40"], row["t99"], row["a09"], row["e17"]) == (1, 2, 3, 4, 5)
    assert (row["t03"], row["t41"], row["a10"], row["c23"]) == (None, None, None, None)
    with pytest.raises(DamagedFileError, match="empty in the file of 1991"):
        rows(PRODUCT, written(tmp_path, "elsec91.dat", school(1991, a10=1)), "elsec91.DAT", 2012)


@pytest.mark.parametrize(("text", "message"), [
    (lambda: school(1987)[:-5] + "\r\n", "expected 2000"),
    (lambda: school(1987, code="995001001503"), "unknown state"),
    (lambda: school(1987)[:-3] + "7\r\n", "expected 2000|after the last one"),
    (lambda: school(1987)[:-14] + "+00000000007\r\n", "after the last one"),
])
def test_an_early_school_line_that_does_not_fit_is_refused(tmp_path: Path, text: Callable[[], str], message: str) -> None:
    with pytest.raises(DamagedFileError, match=message):
        rows(PRODUCT, written(tmp_path, "elsec87.dat", text()), "elsec87.dat", 2012)


def test_the_early_school_list_has_the_guides_figures() -> None:
    assert len(early.columns()) == 102
    assert list(early.columns())[93:95] == ["v34", "e17"]
