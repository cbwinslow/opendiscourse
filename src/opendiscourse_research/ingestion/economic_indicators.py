"""Read the Census Bureau's economic indicators: retail sales, trade, housing starts, construction, factory orders, state taxes, new businesses.

Each of the 21 programs is one archive of one layout: lists of categories, measures, error measures, areas and periods, notes, then one line for each
value that points into those lists by number. The numbers change between editions, so the codes behind them are stored and not the numbers.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .legislator_terms import STATES
from .usaspending import STATE_ABBREV_TO_FIPS

#: Every program the Bureau offers for download, by its own title (read 2026-12-25).
PROGRAMS = {
    "M3ADV": "Advance Monthly Manufacturers' Shipments, Inventories, and Orders",
    "MARTS": "Advance Monthly Sales for Retail and Food Services",
    "MRTSADV": "Advance Retail Inventories",
    "FTDADV": "Advance U.S. International Trade in Goods",
    "MWTSADV": "Advance Wholesale Inventories",
    "BFS": "Business Formation Statistics",
    "VIP": "Construction Spending",
    "HV": "Housing Vacancies and Homeownership",
    "MHS": "Manufactured Housing Survey (1980-2013)",
    "MHS2": "Manufactured Housing Survey (Current)",
    "M3": "Manufacturers' Shipments, Inventories, and Orders",
    "MTIS": "Manufacturing and Trade Inventories and Sales",
    "MRTS": "Monthly Retail Trade and Food Services",
    "MWTS": "Monthly Wholesale Trade: Sales and Inventories",
    "RESSALES": "New Home Sales",
    "RESCONST": "New Residential Construction",
    "QFR": "Quarterly Financial Report",
    "QSS": "Quarterly Services Survey",
    "QTAX": "Quarterly Summary of State & Local Taxes",
    "QPR": "Quarterly Survey of Public Pensions",
    "FTD": "U.S. International Trade in Goods and Services",
}
_FILE = "-mf.csv"
#: The one program in an older layout: codes instead of numbers, and a line for each year with twelve months.
_BY_YEAR = "MHS"
_KINDS = {"CATEGORIES": "category", "DATA TYPES": "measure", "ERROR TYPES": "error", "GEO LEVELS": "area"}
_SECTIONS = (*_KINDS, "TIME PERIODS", "NOTES", "DATA UPDATED ON", "DATA")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
#: Printed where there is no number; what each means is in the notes of its program, except X (only in MHS), which it does not explain.
_MARKS = {"NA", "S", "(S)", "D", "Z", "(z)", "A", "X"}
_ZONES = {"EST": timezone(timedelta(hours=-5)), "EDT": timezone(timedelta(hours=-4))}
_DATA_COLUMNS = (["per_idx", "cat_idx", "dt_idx", "geo_idx", "is_adj", "val"], ["per_idx", "cat_idx", "dt_idx", "et_idx", "geo_idx", "is_adj", "val"])

Line = tuple[int, list[str]]


class IncompleteIndicatorsError(RuntimeError):
    """A program is missing."""


def indicator_file(name: str) -> bool:
    return name.endswith(_FILE)


def _period(name: str, where: str) -> tuple[date, str]:
    """``Jan-1992`` or ``Q1-1992`` as its first day and its length."""
    first, _, year = name.partition("-")
    if year.isdigit() and len(year) == 4:
        if first in _MONTHS:
            return date(int(year), _MONTHS.index(first) + 1, 1), "month"
        if first in ("Q1", "Q2", "Q3", "Q4"):
            return date(int(year), 3 * int(first[1]) - 2, 1), "quarter"
    raise DamagedFileError(f"{where}: {name!r} is not a month or quarter")


def _value(text: str, where: str) -> tuple[Decimal | None, str | None]:
    """The number, or the publisher's letter for having none."""
    if text in _MARKS:
        return None, text
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise DamagedFileError(f"{where}: {text!r} is not a number") from None
    if not value.is_finite():
        raise DamagedFileError(f"{where}: {text!r} is not a number")
    return value, None


class _File:
    """The sections of one file, and its lists by the number (or, in the older layout, the code) the values use."""

    def __init__(self, member: Member) -> None:
        self.name, self.program = member.name, member.name.rsplit("/", 1)[-1][: -len(_FILE)]
        if self.program not in PROGRAMS:
            raise DamagedFileError(f"{member.name}: not a program we know")
        with member.open() as raw:
            lines = raw.read().decode("utf-8").splitlines()
        self.sections: dict[str, list[tuple[int, str]]] = {}
        current: list[tuple[int, str]] | None = None
        for number, line in enumerate(lines, start=1):
            text = line.strip()
            if text in _SECTIONS and text not in self.sections:
                current = self.sections[text] = []
            elif text and current is None:
                raise DamagedFileError(f"{self.name} line {number}: text before the first section")
            elif text and current is not None:
                current.append((number, text))
        if missing := {"CATEGORIES", "DATA TYPES", "GEO LEVELS", "DATA UPDATED ON", "DATA"} - self.sections.keys():
            raise DamagedFileError(f"{self.name}: no section {', '.join(sorted(missing))}")
        self.lists = {section: self._list(section) for section in _KINDS}

    def table(self, section: str) -> Iterator[Line]:
        """The lines of a section below its column names."""
        rows = self.sections.get(section, [])
        for (number, _), values in zip(rows[1:], csv.reader(text for _, text in rows[1:]), strict=True):
            yield number, [value.strip() for value in values]

    def columns(self, section: str) -> list[str]:
        return self.sections[section][0][1].split(",")

    def _list(self, section: str) -> dict[str, tuple[int, list[str]]]:
        """number or code -> line and what follows it: code, words, and the unit or the depth in the tree."""
        found: dict[str, tuple[int, list[str]]] = {}
        width = 2 if section == "GEO LEVELS" else 3
        for number, values in self.table(section):
            rest = values if self.program == _BY_YEAR else values[1:]
            if len(rest) != width or not rest[0] or values[0] in found:
                raise DamagedFileError(f"{self.name} line {number}: {section} {values}")
            found[values[0]] = number, rest
        if len({rest[0] for _, rest in found.values()}) != len(found):
            raise DamagedFileError(f"{self.name}: a code of {section} is repeated")
        return found

    def code(self, section: str, key: str, where: str) -> str:
        if key not in self.lists[section]:
            raise DamagedFileError(f"{where}: {section} has no {key!r}")
        return self.lists[section][key][1][0]

    def described(self) -> Iterator[tuple[int, tuple[Any, ...]]]:
        """One row for each code: kind, code, order, the category it is part of, its words, its unit, and the state it stands for."""
        for section, kind in _KINDS.items():
            above: list[tuple[int, str]] = []
            for position, (number, rest) in enumerate(self.lists[section].values(), start=1):
                parent = unit = state = None
                if kind == "category":
                    if not rest[2].isdigit():
                        raise DamagedFileError(f"{self.name} line {number}: depth {rest[2]!r}")
                    depth = int(rest[2])
                    above = [entry for entry in above if entry[0] < depth]
                    parent = above[-1][1] if above else None
                    above.append((depth, rest[0]))
                elif kind == "area":
                    if STATES.get(rest[0]) == rest[1] or (rest[0], rest[1]) == ("DC", "District of Columbia"):  # NE is Nebraska in one program and the Northeast in others
                        state = STATE_ABBREV_TO_FIPS[rest[0]]
                else:
                    unit = rest[2]
                yield number, (self.program, kind, rest[0], position, parent, rest[1], unit, state)

    def updated(self) -> datetime:
        [(number, text)] = self.sections["DATA UPDATED ON"]
        day, _, zone = text.rpartition(" ")
        try:
            return datetime.strptime(day, "%A, %d-%b-%y %H:%M:%S").replace(tzinfo=_ZONES[zone])
        except (KeyError, ValueError):
            raise DamagedFileError(f"{self.name} line {number}: {text!r} is not a time") from None

    def values(self) -> Iterator[tuple[int, str, tuple[Any, ...]]]:
        """Line, length of the period, and the value with the codes that say what it is."""
        if self.columns("DATA") not in _DATA_COLUMNS:
            raise DamagedFileError(f"{self.name}: unknown columns {self.columns('DATA')}")
        yield from self._by_year() if self.program == _BY_YEAR else self._by_period(len(self.columns("DATA")) == 7)

    def _measure(self, measure: str, error: str, where: str) -> str:
        """Every value is either a figure or the error of one."""
        if (measure == "0") == (error == "0"):
            raise DamagedFileError(f"{where}: measure {measure!r} with error {error!r}")
        return self.code("DATA TYPES", measure, where) if error == "0" else self.code("ERROR TYPES", error, where)

    def _adjusted(self, text: str, where: str) -> bool:
        if text not in ("0", "1"):
            raise DamagedFileError(f"{where}: seasonal adjustment {text!r}")
        return text == "1"

    def _by_period(self, errors: bool) -> Iterator[tuple[int, str, tuple[Any, ...]]]:
        periods = {values[0]: _period(values[1], f"{self.name} line {number}") for number, values in self.table("TIME PERIODS")}
        for number, values in self.table("DATA"):
            where = f"{self.name} line {number}"
            if len(values) != 6 + errors or values[0] not in periods:
                raise DamagedFileError(f"{where}: {values}")
            start, length = periods[values[0]]
            area, adjusted, value = values[-3:]
            yield number, length, (
                self.program, self.code("CATEGORIES", values[1], where), self._measure(values[2], values[3] if errors else "0", where),
                self.code("GEO LEVELS", area, where), self._adjusted(adjusted, where), start, *_value(value, where))

    def _by_year(self) -> Iterator[tuple[int, str, tuple[Any, ...]]]:
        """Year, category, measure, (error,) area, adjustment, then January to December."""
        for number, values in self.table("DATA"):
            where = f"{self.name} line {number}"
            if len(values) not in (17, 18) or not (values[0].isdigit() and len(values[0]) == 4):
                raise DamagedFileError(f"{where}: {values}")
            errors = len(values) == 18
            measure = self._measure(values[2], values[3] if errors else "0", where)
            area, adjusted = values[3 + errors : 5 + errors]
            for month, value in enumerate(values[5 + errors :], start=1):
                yield number, "month", (
                    self.program, self.code("CATEGORIES", values[1], where), measure, self.code("GEO LEVELS", area, where), self._adjusted(adjusted, where),
                    date(int(values[0]), month, 1), *_value(value, where))


def read_indicators(member: Member, year: int) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    """Rows of one program. ``year`` only names the edition; every file holds the whole history."""
    file = _File(member)
    for number, row in file.described():
        yield number, ("economic_indicator_code", row)
    lengths: set[str] = set()
    for number, length, row in file.values():
        lengths.add(length)
        yield number, ("economic_indicator_value", row)
    if len(lengths) != 1:
        raise DamagedFileError(f"{member.name}: periods of {sorted(lengths) or 'no'} length")
    notes = "\n".join(text for _, text in file.sections.get("NOTES", [])) or None
    yield 1, ("economic_indicator_program", (file.program, PROGRAMS[file.program], lengths.pop(), file.updated(), notes))


def check_indicators(conn: Connection[Any], year: int) -> None:
    """Every program is in. The reader has already refused a value whose codes are not described."""
    held = {row["program"] for row in conn.execute("SELECT program FROM fact.economic_indicator_program").fetchall()}
    if held != PROGRAMS.keys():
        raise IncompleteIndicatorsError(f"economic_indicators {year}: missing {sorted(PROGRAMS.keys() - held)}, unknown {sorted(held - PROGRAMS.keys())}")
