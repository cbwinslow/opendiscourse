"""School system finances: reading each layout, refusing damaged files, and loading a whole year."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip("openpyxl", reason="needs the ingest extra")
import openpyxl

from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import school_finance as school
from opendiscourse_research.ingestion.census_files import STATE_FIPS, IncompleteCoverageError
from opendiscourse_research.ingestion.government_finance import GOVERNMENTS_STATES
from test_national_statistics import keep, load, query, rows, written  # noqa: F401

CODES = {fips: code for code, fips in GOVERNMENTS_STATES.items() if fips in STATE_FIPS}
SYSTEM = {
    1993: ("STATE", "ID", "SUPID", "NAME", "FIPS", "SCHLEV", "NCESID", "WEIGHT", "YRDATIND", "YRDATDEP"),
    2016: ("STATE", "IDCENSUS", "NAME", "CONUM", "CSA", "CBSA", "SCHLEV", "NCESID", "YRDATA"),
    2024: ("STATE", "PID6", "UNIT_TYPE", "FIPST", "NAME", "CONUM", "CSA", "CBSA", "SCHLEV", "NCESID", "YRDATA"),
}
SYSTEM[2022] = ("STATE", "IDCENSUS", *SYSTEM[2024][1:])


def figures(year: int) -> list[str]:
    return [name.upper() for name, (_, years) in school.columns().items() if year in years]


def line(year: int, system: dict[str, str], **values: int) -> list[str]:
    return [*(system.get(name, "") for name in SYSTEM[year]), *(str(values.get(name.lower(), 0)) for name in figures(year))]


def text(year: int, *lines: list[str], end: str = "") -> str:
    return "\n".join([",".join([*SYSTEM[year], *figures(year)]), *(",".join(values) + end for values in lines)]) + "\n"


VERMONT = {"STATE": "46", "PID6": "123456", "UNIT_TYPE": "5", "NAME": "RIVENDELL", "CONUM": "33009", "CSA": "N", "CBSA": "30100", "SCHLEV": "03", "NCESID": "5000024", "YRDATA": "24"}


def test_a_line_keeps_the_codes_and_every_figure_under_its_own_name(tmp_path: Path) -> None:
    path = written(tmp_path, "elsec24.txt", text(2024, line(2024, VERMONT, v33=480, totalrev=60, tfedrev=10, tstrev=20, tlocrev=30, tcapout=-2), end=","))
    [(table, row)] = rows("school_finances", path, "elsec24.txt", 2024)
    assert (table, row["state_fips"], row["system_id"], row["idcensus"], row["county_fips"], row["nces_id"]) == ("school_finance", "50", "123456", None, "33009", "5000024")
    assert (row["csa"], row["cbsa"], row["school_level"], row["data_year"], row["weight"]) == (None, "30100", "03", "24", None)
    assert (row["v33"], row["totalrev"], row["tcapout"], row["v35"]) == (480, 60, -2, None)  # V35 was asked until 1996


def test_a_point_is_a_missing_figure_and_other_text_is_refused(tmp_path: Path) -> None:
    good = text(2024, line(2024, VERMONT, v33=480)).replace(",480,", ",.,")
    [(_, row)] = rows("school_finances", written(tmp_path, "elsec24.txt", good), "elsec24.txt", 2024)
    assert (row["v33"], row["totalrev"]) == (None, 0)
    with pytest.raises(DamagedFileError, match="not a whole number"):
        rows("school_finances", written(tmp_path, "elsec24.txt", good.replace(",.,", ",..,")), "elsec24.txt", 2024)


def test_sampled_years_keep_the_weight_exactly(tmp_path: Path) -> None:
    system = {"STATE": "04", "ID": "048001001", "NAME": "DE WITT", "FIPS": "05001", "SCHLEV": "3", "NCESID": "", "WEIGHT": "78952", "YRDATIND": "", "YRDATDEP": "93"}
    [(_, row)] = rows("school_finances", written(tmp_path, "elsec93.txt", text(1993, line(1993, system))), "elsec93.txt", 1993)
    assert (row["weight"], row["system_id"], row["nces_id"], row["school_level"], row["data_year"], row["government_type"]) == (Decimal("7.8952"), "048001001", None, "03", "93", "2")


def test_flags_are_gathered_by_kind_and_tabs_are_read(tmp_path: Path) -> None:
    names = [*SYSTEM[2016], "FL_V33", "FL_C14", "FL_C15", "FL_T06"]
    values = ["01", "01500100100000", "AUTAUGA", "01001", "", "", "03", "0100240", "16", "R", "M", "M", "A"]
    path = written(tmp_path, "elsec16f.txt", "\t".join(names) + "\n" + "\t".join(values) + "\n")
    assert [(table, *row.values()) for table, row in rows("school_finances", path, "elsec16f.txt", 2016)] == [
        ("school_finance_flag", 2016, "01", "01500100100000", "M", ("c14", "c15")), ("school_finance_flag", 2016, "01", "01500100100000", "A", ("t06",))]
    values[-1] = "Q"
    with pytest.raises(DamagedFileError, match="unknown flag"):
        rows("school_finances", written(tmp_path, "elsec16f.txt", "\t".join(names) + "\n" + "\t".join(values) + "\n"), "elsec16f.txt", 2016)


def test_the_workbook_of_2022_reads_like_a_text_file(tmp_path: Path) -> None:
    book = openpyxl.Workbook()
    sheet = book.worksheets[0]
    sheet.append([*SYSTEM[2022], *figures(2022)])
    sheet.append([*(({**VERMONT, "IDCENSUS": "46500900100000"}).get(name) for name in SYSTEM[2022]), *([7] * len(figures(2022)))])
    book.save(tmp_path / "elsec22.xlsx")
    [(_, row)] = rows("school_finances", tmp_path / "elsec22.xlsx", "elsec22.xlsx", 2022)
    assert (row["system_id"], row["idcensus"], row["v33"], row["ae8"]) == ("123456", "46500900100000", 7, 7)


@pytest.mark.parametrize(("change", "message"), [
    (lambda content: content.replace("TOTALREV", "TOTREV"), "columns differ"),
    (lambda content: content.rstrip("\n")[:-4] + "\n", "values, expected"),
    (lambda content: content.replace("\n46,", "\n77,"), "no state"),
    (lambda content: content.replace(",480,", ",4.5,"), "not a whole number"),
])
def test_a_damaged_file_stops(tmp_path: Path, change: Callable[[str], str], message: str) -> None:
    content = change(text(2024, line(2024, VERMONT, v33=480)))
    with pytest.raises(DamagedFileError, match=message):
        rows("school_finances", written(tmp_path, "elsec24.txt", content), "elsec24.txt", 2024)


def test_summary_files_are_not_read() -> None:
    assert [name for name in ("elsec24.txt", "elsec24f.txt", "elsec22.xlsx", "elsec97t.txt", "elsec24_sumtables.xlsx") if school.school_file(name)] == [
        "elsec24.txt", "elsec24f.txt", "elsec22.xlsx"]


@pytest.mark.db
def test_a_year_loads_whole_or_not_at_all(keep: Callable[..., None]) -> None:  # noqa: F811
    def systems(states: list[str], revenue: int = 60) -> str:
        return text(2024, *(line(2024, {**VERMONT, "STATE": CODES[state]}, totalrev=revenue, tfedrev=10, tstrev=20, tlocrev=30) for state in states))

    flags = ",".join([*SYSTEM[2024], "FL_V33"]) + "\n" + ",".join([*(VERMONT.get(name, "") for name in SYSTEM[2024]), "S"]) + "\n"
    keep("school_finances", 2024, "elsec24.txt", systems(sorted(STATE_FIPS)))
    with pytest.raises(IncompleteCoverageError, match="no flags"):
        load("school_finances", 2024)
    keep("school_finances", 2024, "elsec24f.txt", flags)
    assert load("school_finances", 2024)["rows"] == {"school_finance": 51, "school_finance_flag": 1}
    assert load("school_finances", 2024)
    for content, problem in ((systems(sorted(STATE_FIPS)[1:]), IncompleteCoverageError), (systems(sorted(STATE_FIPS), 61), DamagedFileError)):
        keep("school_finances", 2024, "elsec24.txt", content)
        with pytest.raises(problem):
            load("school_finances", 2024)
        assert query("SELECT count(*), min(totalrev) FROM fact.school_finance") == [(51, 60)]
    assert query("SELECT col_description('fact.school_finance'::regclass, attnum) FROM pg_attribute WHERE attrelid = 'fact.school_finance'::regclass AND attname = 'v33'") == [("Fall membership (pupils)",)]
