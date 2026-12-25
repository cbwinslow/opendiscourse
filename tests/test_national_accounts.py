"""BEA national accounts: reading the text files, and loading a small release."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from test_national_statistics import Keep, keep, load, query  # noqa: F401

from opendiscourse_research.files import DamagedFileError, Member
from opendiscourse_research.ingestion.national_accounts import (
    UnlinkedSeriesError,
    accounts_file,
    read_accounts,
)

VALUES = "%SeriesCode,Period,Value\r\n"
REGISTER = "%SeriesCode,SeriesLabel,MetricName,CalculationType,DefaultScale,TableId:LineNo,SeriesCodeParents\r\n"
TITLES = "TableId,TableTitle\r\n"


def read(folder: Path, name: str, text: str) -> list[tuple[int, tuple[str, tuple[object, ...]]]]:
    path = folder / name
    path.write_bytes(text.encode("utf-8"))
    assert accounts_file(name)
    return list(read_accounts(Member(path, name, path.stat().st_size), 2026))


@pytest.mark.parametrize(("name", "period", "frequency", "start"), [
    ("NipaDataA.txt", "1929", "A", date(1929, 1, 1)), ("NipaDataQ.txt", "2026Q3", "Q", date(2026, 7, 1)),
    ("NipaDataM.txt", "2026M11", "M", date(2026, 11, 1)), ("FixedAssets.txt", "1901", "A", date(1901, 1, 1)),
])
def test_a_period_is_the_day_it_starts(tmp_path: Path, name: str, period: str, frequency: str, start: date) -> None:
    [(line, row)] = read(tmp_path, name, f'{VALUES}A191RC,{period},"-30,861,292.5"\r\n')
    assert (line, row) == (2, ("national_account_value", ("A191RC", frequency, start, Decimal("-30861292.5"))))


@pytest.mark.parametrize(("name", "line"), [
    ("NipaDataA.txt", 'X,2025Q1,"1"'), ("NipaDataQ.txt", 'X,2025Q5,"1"'), ("NipaDataM.txt", 'X,2025M13,"1"'), ("NipaDataA.txt", 'X,2025,"1,23"'),
    ("NipaDataA.txt", 'X,2025,""'), ("NipaDataA.txt", 'X,2025,"NaN"'), ("NipaDataA.txt", "X,2025"),
])
def test_a_wrong_period_or_number_stops(tmp_path: Path, name: str, line: str) -> None:
    with pytest.raises(DamagedFileError):
        read(tmp_path, name, VALUES + line + "\r\n")


def test_the_register_gives_a_series_and_each_place_it_is_printed(tmp_path: Path) -> None:
    rows = read(tmp_path, "SeriesRegister.txt", f'{REGISTER}DPCERG,"Personal consumption, total","Fisher Price Index","Level",0,U20304:1|U20304:29,NONE\r\n'
                'A191RC,"Gross domestic product","Current Dollars","Level",-6,T10105:1,A001RC|A712RC\r\n')
    assert [row for _, row in rows] == [
        ("national_account_series", ("DPCERG", "Personal consumption, total", "Fisher Price Index", "Level", 0, None)),
        ("national_account_line", ("U20304", 1, "DPCERG")), ("national_account_line", ("U20304", 29, "DPCERG")),
        ("national_account_series", ("A191RC", "Gross domestic product", "Current Dollars", "Level", -6, ("A001RC", "A712RC"))),
        ("national_account_line", ("T10105", 1, "A191RC")),
    ]


def test_another_layout_stops(tmp_path: Path) -> None:
    with pytest.raises(DamagedFileError):
        read(tmp_path, "TablesRegister.txt", "TableId,Title\r\nT1,x\r\n")


def register(code: str, table: str) -> str:
    return f'{REGISTER}{code},"Label {code}","Current Dollars","Level",-6,{table}:1,NONE\r\n'


def release(keep: Keep, gdp: str = "30,861,292", described: str = "A191RC") -> None:  # noqa: F811
    for name, text in {
        "Release/TXT/NipaDataA.txt": f'{VALUES}A191RC,2025,"{gdp}"\r\n', "Release/TXT/NipaDataQ.txt": f'{VALUES}A191RC,2025Q1,"1"\r\n',
        "Release/TXT/NipaDataM.txt": f'{VALUES}A191RC,2025M01,"1"\r\n', "Release/TXT/SeriesRegister.txt": register(described, "T1"),
        "Release/TXT/TablesRegister.txt": f'{TITLES}T1,"One"\r\n', "FixedAssets/Release/TXT/FixedAssets.txt": f'{VALUES}k1,1901,"2"\r\n',
        "FixedAssets/Release/TXT/SeriesRegister.txt": register("k1", "FAAt1"), "FixedAssets/Release/TXT/TablesRegister.txt": f'{TITLES}FAAt1,"Assets"\r\n',
    }.items():
        keep("national_accounts", 2026, name, text)


@pytest.mark.db
def test_a_release_loads_and_a_revision_replaces_it(keep: Keep) -> None:  # noqa: F811
    release(keep)
    assert load("national_accounts", 2026)["rows"] == {
        "national_account_table": 2, "national_account_series": 2, "national_account_line": 2, "national_account_value": 4}
    assert load("national_accounts", 2026)["already_loaded"]
    gdp = "SELECT value, amount, label FROM fact.national_account WHERE series_code = 'A191RC' AND frequency = 'A'"
    assert query(gdp) == [(Decimal(30861292), Decimal(30861292000000), "Label A191RC")]
    release(keep, gdp="30,900,000")
    load("national_accounts", 2026)
    assert query(gdp)[0][0] == 30900000
    assert query("SELECT count(*) FROM fact.national_account_value") == [(4,)]


@pytest.mark.db
def test_files_that_do_not_describe_each_other_leave_the_loaded_release(keep: Keep) -> None:  # noqa: F811
    release(keep)
    load("national_accounts", 2026)
    release(keep, described="OTHER")
    with pytest.raises(UnlinkedSeriesError, match="1 series have no description, 1 have no values"):
        load("national_accounts", 2026)
    assert query("SELECT count(*) FROM fact.national_account WHERE series_code = 'A191RC'") == [(3,)]
