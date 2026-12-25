"""Read BEA's national accounts and fixed assets: GDP, prices, income, saving, government budgets, profits and wealth since 1901.

BEA publishes each set as text files of one layout: the values of every series, a register that says what a series measures and
on which lines of which tables it is printed, and the table titles. A series has one code whatever table it appears in.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member, csv_rows

_FILES = {"nipadataa": "A", "nipadataq": "Q", "nipadatam": "M", "fixedassets": "A", "seriesregister": "", "tablesregister": ""}
_NUMBER = re.compile(r"-?\d{1,3}(,\d{3})*(\.\d+)?")
_PERIOD = {"A": re.compile(r"(\d{4})"), "Q": re.compile(r"(\d{4})Q([1-4])"), "M": re.compile(r"(\d{4})M(0[1-9]|1[0-2])")}
_VALUES = ["%SeriesCode", "Period", "Value"]
_REGISTER = ["%SeriesCode", "SeriesLabel", "MetricName", "CalculationType", "DefaultScale", "TableId:LineNo", "SeriesCodeParents"]
_TITLES = ["TableId", "TableTitle"]


class UnlinkedSeriesError(RuntimeError):
    """The files of a release do not describe each other."""


def _stem(name: str) -> str:
    return name.rsplit("/", 1)[-1].lower().removesuffix(".txt")


def accounts_file(name: str) -> bool:
    return _stem(name) in _FILES


def _start(period: str, frequency: str, where: str) -> date:
    found = _PERIOD[frequency].fullmatch(period)
    if not found:
        raise DamagedFileError(f"{where}: {period!r} is not a period of this file")
    part = int(found[2]) if frequency != "A" else 1
    return date(int(found[1]), 3 * part - 2 if frequency == "Q" else part, 1)


def read_accounts(member: Member, year: int) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    """Rows of one file. ``year`` only names the release; every file holds the whole history."""
    stem = _stem(member.name)
    expected = {"seriesregister": _REGISTER, "tablesregister": _TITLES}.get(stem, _VALUES)
    for line, row in enumerate(csv_rows(member), start=2):
        where = f"{member.name} line {line}"
        if list(row) != expected or any(value is None or not value.strip() for value in row.values()):
            raise DamagedFileError(f"{where}: expected a value for each of {', '.join(expected)}")
        values = [value.strip() for value in row.values()]
        if stem == "tablesregister":
            yield line, ("national_account_table", (values[0], values[1]))
        elif stem == "seriesregister":
            code, label, metric, calculation, scale, places, parents = values
            if not re.fullmatch(r"-?\d", scale):
                raise DamagedFileError(f"{where}: {scale!r} is not a scale")
            yield line, ("national_account_series", (code, label, metric, calculation, int(scale), None if parents == "NONE" else tuple(parents.split("|"))))
            for place in places.split("|"):
                table, _, number = place.partition(":")
                if not table or not number.isdecimal():
                    raise DamagedFileError(f"{where}: {place!r} is not a line of a table")
                yield line, ("national_account_line", (table, int(number), code))
        else:
            frequency = _FILES[stem]
            if not _NUMBER.fullmatch(values[2]):
                raise DamagedFileError(f"{where}: {values[2]!r} is not a number")
            yield line, ("national_account_value", (values[0], frequency, _start(values[1], frequency, where), Decimal(values[2].replace(",", ""))))


def check_accounts(conn: Connection[Any], year: int) -> None:
    """All eight files are in, every value has a description, every described series has values, and every table a title.

    BEA prints one fixed assets table (FAAt210) without listing its title, so a few missing titles do not stop the load."""
    held = {row["member"]: row["n"] for row in conn.execute(
        "SELECT member, count(*) AS n FROM fact.statistics_file WHERE product = 'national_accounts' AND release_year = %s AND row_count > 0 GROUP BY 1", (year,)).fetchall()}
    wanted = {"NipaDataA.txt": 1, "NipaDataQ.txt": 1, "NipaDataM.txt": 1, "FixedAssets.txt": 1, "SeriesRegister.txt": 2, "TablesRegister.txt": 2}
    if held != wanted:
        raise UnlinkedSeriesError(f"national_accounts {year}: files with rows are {held}, expected {wanted}")
    row = conn.execute(
        """SELECT (SELECT count(*) FROM (SELECT DISTINCT series_code FROM fact.national_account_value) v WHERE NOT EXISTS
                 (SELECT 1 FROM fact.national_account_series s WHERE s.series_code = v.series_code)) AS undescribed,
             (SELECT count(*) FROM fact.national_account_series s WHERE NOT EXISTS
                 (SELECT 1 FROM fact.national_account_value v WHERE v.series_code = s.series_code)) AS empty,
             (SELECT count(DISTINCT table_id) FROM fact.national_account_line l WHERE NOT EXISTS
                 (SELECT 1 FROM fact.national_account_table t WHERE t.table_id = l.table_id)) AS untitled""").fetchone()
    assert row is not None
    if row["undescribed"] or row["empty"] or row["untitled"] > 3:
        raise UnlinkedSeriesError(
            f"national_accounts {year}: {row['undescribed']} series have no description, {row['empty']} have no values and {row['untitled']} tables have no title")
