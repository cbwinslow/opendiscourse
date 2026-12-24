"""Reader for Census's school finance files of fiscal years 1987-1991, which come before the ones ``school_finance`` reads.

One line per school system or college: 200 characters that describe it, then figures of a sign and 11 digits, in thousands of dollars.
``inventory/school_finance_early_columns.csv`` lists the figures in printed order with their codes and meanings, from the scanned guides.

The guide of 1991 gives the same order as before, but the file does not follow it: the places of T03, T09, T40 and T41 hold the sales tax,
the income tax, other taxes and lunch charges (T09, T40, T99, A09). The same systems have those figures there in 1990 and in 1992, and the sales
tax is found in Louisiana and Nebraska only. The figures are stored under what they are.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .census_files import STATE_FIPS, IncompleteCoverageError
from .government_finance import GOVERNMENTS_STATES

Row = tuple[str, tuple[Any, ...]]

COLUMNS_FILE = Path(__file__).resolve().parents[3] / "inventory" / "school_finance_early_columns.csv"
_FILE = re.compile(r"elsec(8[7-9]|9[01])\.dat")
_FIGURE = re.compile(r"[+-]?\d+")
#: School systems and colleges per year, from the guides (attachment 7); the guide of 1987 gives none, so that is the count of both published files.
SYSTEMS = {1987: 16_921, 1988: 15_486, 1989: 15_464, 1990: 17_951, 1991: 15_534}
#: 1991: the place in the guide's order, and the figure that is there.
MOVED = {"t03": "t09", "t09": "t40", "t40": "t99", "t41": "a09"}
#: 1991: zero in every line, so not surveyed or not released that year.
ABSENT = ("t99", "a09", "a10", "a12", "b26", "b23", "c23", "c26", "c27", "e15", "e10", "k12")


@cache
def columns() -> dict[str, tuple[str, int]]:
    """Every figure in printed order: name to meaning and first year."""
    with COLUMNS_FILE.open(encoding="utf-8", newline="") as source:
        return {row["name"]: (f"{row['code']}: {row['title']}", int(row["years"][:4])) for row in csv.DictReader(source)}


def early_file(name: str) -> bool:
    return _FILE.fullmatch(name.rsplit("/", 1)[-1].lower()) is not None


def _figures(text: str, year: int, where: str) -> list[int | None]:
    names = [name for name, (_, first) in columns().items() if first <= year]
    printed = [text[start : start + 12] for start in range(0, len(text), 12)]
    if not all(_FIGURE.fullmatch(value) for value in printed):
        raise DamagedFileError(f"{where}: a figure is not a whole number")
    if any(int(value) for value in printed[len(names) :]):
        raise DamagedFileError(f"{where}: figures after the last one of the guide")
    found: dict[str, int | None] = {name: int(value) for name, value in zip(names, printed, strict=False)}
    if year == 1991:
        if any(found[name] for name in ABSENT):
            raise DamagedFileError(f"{where}: a figure in a place that is empty in the file of 1991")
        moved = {name: found[place] for place, name in MOVED.items()}
        found |= dict.fromkeys((*ABSENT, *MOVED)) | moved
    return [found.get(name) for name in columns()]


def read_early(member: Member) -> Iterator[tuple[int, Row]]:
    """Rows of ``fact.school_finance_early`` from the file of one year."""
    named = _FILE.fullmatch(member.name.rsplit("/", 1)[-1].lower())
    assert named is not None
    year = 1900 + int(named[1])
    length = 2600 if year == 1991 else 2000
    with member.open() as raw:
        for line, printed in enumerate(io.TextIOWrapper(raw, encoding="latin-1", newline=""), start=1):
            text = printed.rstrip("\r\n\x1a")
            where = f"{member.name} line {line}"
            if not text:
                continue
            if len(text) != length:
                raise DamagedFileError(f"{where}: {len(text)} characters, expected {length}")
            state = GOVERNMENTS_STATES.get(text[:2])
            if state not in STATE_FIPS:
                raise DamagedFileError(f"{where}: unknown state {text[:2]!r}")
            kind = {"7": "1", "8": "2", "9": "3"}.get(text[2], text[2])

            def part(start: int, end: int, text: str = text) -> str | None:
                return text[start - 1 : end].strip() or None

            enrollment = part(92, 98)
            yield line, ("school_finance_early", (
                year, state, text[:17].strip(), part(18, 49), kind, part(101, 102), part(50, 50), part(51, 80), part(81, 91), part(104, 110),
                int(enrollment) if enrollment else None, part(99, 100), part(111, 115), part(159, 160), part(116, 119), part(164, 165), part(166, 167),
                *_figures(text[200:], year, where)))


def check_early(conn: Connection[Any]) -> None:
    """Every line of the five years, and school systems (not only colleges) in every state."""
    held = {row["year"]: row["n"] for row in conn.execute("SELECT year, count(*) AS n FROM fact.school_finance_early GROUP BY 1").fetchall()}
    if held != SYSTEMS:
        raise IncompleteCoverageError(f"school finances 1987-1991: {held}, expected {SYSTEMS}")
    for row in conn.execute("SELECT year, array_agg(DISTINCT state_fips) AS states FROM fact.school_finance_early WHERE school_level IS DISTINCT FROM '04' GROUP BY 1").fetchall():
        if missing := STATE_FIPS - set(row["states"]):
            raise IncompleteCoverageError(f"school finances {row['year']}: no school systems of {', '.join(sorted(missing))}")
