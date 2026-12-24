"""Reader for the Census Bureau's Annual Survey of School System Finances: every public school system since fiscal year 1992.

One comma-separated file per year has a line per school system; since 2002 a second one flags the figures that were not simply reported.
``inventory/school_finance_columns.csv`` lists the figures under the publisher's own codes, with their meaning and years, from the
documentation of 1992-2024. The text file of 2022 at the publisher stops after 1,729 of 14,105 systems, so that year is read from the workbook.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .census_files import STATE_FIPS, IncompleteCoverageError
from .government_finance import GOVERNMENTS_STATES

Row = tuple[str, tuple[Any, ...]]

COLUMNS_FILE = Path(__file__).resolve().parents[3] / "inventory" / "school_finance_columns.csv"
#: What describes a system; every other column is a figure or a flag.
KEYS = {"STATE", "ID", "SUPID", "IDCENSUS", "PID6", "UNIT_TYPE", "FIPST", "NAME", "FIPS", "CONUM", "CSA", "CBSA", "SCHLEV", "NCESID", "YRDATA", "YRDAT", "YRDATIND", "YRDATDEP", "WEIGHT"}
#: The first year with flags.
FLAGS_SINCE = 1999
FLAGS = {"S", "A", "I", "M", "N", "O", "P"}  # "R", reported by the state, is not stored; the publisher does not explain "P" (1999) and "O" (2006)
_FILE = re.compile(r"elsec(\d\d)(f?)\.(txt|xlsx)")


@cache
def columns() -> dict[str, tuple[str, frozenset[int]]]:
    """Every figure: its name, meaning and the years that have it."""
    found: dict[str, tuple[str, frozenset[int]]] = {}
    with COLUMNS_FILE.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            years: set[int] = set()
            for part in row["years"].split():
                first, _, last = part.partition("-")
                years.update(range(int(first), int(last or first) + 1))
            found[row["name"]] = (row["title"], frozenset(years))
    return found


def school_file(name: str) -> bool:
    """The yearly file and its flags. Summary tables and the ``t`` files are worked out from them."""
    return _FILE.fullmatch(name.rsplit("/", 1)[-1].lower()) is not None


def _table(member: Member) -> Iterator[tuple[int, list[str]]]:
    """Lines with their number. Lines of the text files end with an empty value since 2002; 2016's flags are separated by tabs."""
    if member.name.lower().endswith(".xlsx"):
        import openpyxl

        # The workbook is a ZIP file itself, so it is opened as kept and not through ``Member.open``.
        with member.archive.open("rb") as raw:
            book = openpyxl.load_workbook(raw, read_only=True, data_only=True)
            for line, cells in enumerate(book.worksheets[0].iter_rows(values_only=True), start=1):
                if any(cell is not None for cell in cells):
                    yield line, ["" if cell is None else str(cell).strip() for cell in cells]
            book.close()
        return
    with member.open() as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8", newline="")
        first = text.readline()
        separator = "\t" if "\t" in first else ","
        yield 1, [value.strip() for value in next(csv.reader([first], delimiter=separator))]
        lines = csv.reader(text, delimiter=separator)
        for values in lines:
            if any(value.strip() for value in values):
                yield lines.line_num + 1, [value.strip() for value in values]


def _id(code: str | None, pattern: str) -> str | None:
    """A code as printed; ``None`` when the file has blanks, zeros or a letter that says there is none."""
    return code if code and re.fullmatch(pattern, code) and code.strip("0") else None


def _system(row: dict[str, str], where: str) -> tuple[str, str]:
    state, system = GOVERNMENTS_STATES.get(row["STATE"]), row.get("PID6") or row.get("IDCENSUS") or row.get("ID")
    if state not in STATE_FIPS or not system:
        raise DamagedFileError(f"{where}: no state or identifier: {row['STATE']!r}, {system!r}")
    return state, system


def _government(row: dict[str, str], system: str, year: int) -> str:
    """Whether a system is independent (5) or part of a state (0), county (1), city (2) or township (3). It was the third digit of the number until 2022."""
    kind = row.get("UNIT_TYPE") or (row.get("IDCENSUS") or system)[2:3]
    return {"7": "1", "8": "2", "9": "3"}.get(kind, kind) if year < 1994 else kind


def _whole(text: str, where: str) -> int | None:
    if text == ".":  # a few missing figures
        return None
    if text and not re.fullmatch(r"-?\d+", text):
        raise DamagedFileError(f"{where}: {text!r} is not a whole number")
    return int(text) if text else None


def _weight(row: dict[str, str], year: int) -> Decimal | None:
    """How many systems a sampled one stands for; printed without its decimal point in 1992 and 1993."""
    return Decimal(row["WEIGHT"]) / (10_000 if year < 1994 else 1) if row.get("WEIGHT") else None


def read_schools(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    """Rows of ``fact.school_finance`` and ``fact.school_finance_flag`` from one published file."""
    named = _FILE.fullmatch(member.name.rsplit("/", 1)[-1].lower())
    if named is None or int(named[1]) != year % 100:
        raise DamagedFileError(f"{member.name}: not a file of {year}")
    lines = _table(member)
    _, header = next(lines)
    figures = {column: column.lower() for column in header if column not in KEYS and not column.startswith("FL_")}
    flags = {column: next((name for name in columns() if name.lstrip("_") == column[3:].lower()), None) for column in header if column.startswith("FL_")}
    expected = {name for name, (_, years) in columns().items() if year in years}
    if (not named[2] and set(figures.values()) != expected) or (named[2] and (figures or not flags)) or None in flags.values():
        raise DamagedFileError(f"{member.name}: columns differ from the list for {year}: {sorted(set(figures.values()) ^ expected)[:8]}")
    for line, values in lines:
        where = f"{member.name} line {line}"
        if values[len(header) :] not in ([], [""]) or len(values) < len(header):
            raise DamagedFileError(f"{where}: {len(values)} values, expected {len(header)}")
        row = dict(zip(header, values, strict=False))
        state, system = _system(row, where)
        marked: dict[str, list[str]] = {}
        for column, name in flags.items():
            if (flag := row[column].upper()) not in ("R", ""):  # 2000 prints one in lower case
                if flag not in FLAGS:
                    raise DamagedFileError(f"{where}: unknown flag {flag!r}")
                marked.setdefault(flag, []).append(str(name))
        for flag, names in marked.items():
            yield line, ("school_finance_flag", (year, state, system, flag, tuple(names)))
        if named[2]:
            continue
        numbers = {figures[column]: _whole(row[column], where) for column in figures}
        yield line, ("school_finance", (
            year, state, system, row.get("IDCENSUS") or None, row["NAME"], _id((row.get("CONUM") or row.get("FIPS") or "")[:5], r"\d{5}"),
            _id(row["NCESID"], r"\d{2}[0-9A-Z]{5}"), _government(row, system, year), _id(row["SCHLEV"].zfill(2), r"0\d"), _id(row.get("CBSA"), r"\d{5}"), _id(row.get("CSA"), r"\d{3}"),
            next((row[name] for name in ("YRDATA", "YRDAT", "YRDATIND", "YRDATDEP") if row.get(name)), None), _weight(row, year),
            *(numbers.get(name) for name in columns())))


def check_schools(conn: Connection[Any], year: int) -> None:
    """Every state is there, revenue adds up in every system, and the flags are about the same systems as the figures."""
    found = {row["state_fips"] for row in conn.execute("SELECT DISTINCT state_fips FROM fact.school_finance WHERE year = %s", (year,)).fetchall()}
    if missing := sorted(STATE_FIPS - found):
        raise IncompleteCoverageError(f"school finances {year}: {len(missing)} states missing: {', '.join(missing)}")
    off = conn.execute("SELECT count(*) AS n FROM fact.school_finance WHERE year = %s AND totalrev <> tfedrev + tstrev + tlocrev", (year,)).fetchone()
    if off and off["n"] > (102 if year == 2000 else 0):  # 102 systems of 2000 are published this way
        raise DamagedFileError(f"school finances {year}: revenue does not add up in {off['n']} systems")
    lost = conn.execute("""SELECT count(DISTINCT (state_fips, system_id)) AS n FROM fact.school_finance_flag f WHERE year = %s AND NOT EXISTS (
        SELECT 1 FROM fact.school_finance s WHERE (s.year, s.state_fips, s.system_id) = (f.year, f.state_fips, f.system_id))""", (year,)).fetchone()
    flagged = conn.execute("SELECT 1 FROM fact.school_finance_flag WHERE year = %s LIMIT 1", (year,)).fetchone()
    if year >= FLAGS_SINCE and not flagged:  # a file of its own, so a download that stopped halfway can lack it
        raise IncompleteCoverageError(f"school finances {year}: no flags; is the flag file held?")
    if lost and lost["n"]:
        raise IncompleteCoverageError(f"school finances {year}: flags of {lost['n']} systems without figures")
