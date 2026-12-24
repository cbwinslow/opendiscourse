"""Reader for Census's historical archive of individual governments' finances: fiscal years 1967 and 1970-2012.

One ZIP holds three comma-separated files per year (a, b and c) with the same governments in the same order: 529 figures in all, printed under
the same headings in every year. ``inventory/finance_history_columns.csv`` lists them with the publisher's code and meaning, and
``finance_history_counts.csv`` how many governments of each type a year has; both come from the archive's own user guide. Amounts are
thousands of dollars. The archive restates earlier files on one classification, so it is kept apart from ``fact.government_finance_item``.
The same download has the school finance files of 1987-1991; ``school_finance_early`` reads those.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .census_files import STATE_FIPS, IncompleteCoverageError
from .government_finance import GOVERNMENTS_STATES
from .school_finance_early import check_early, early_file, read_early

Row = tuple[str, tuple[Any, ...]]

_INVENTORY = Path(__file__).resolve().parents[3] / "inventory"
#: Table of each of the three files.
PARTS = {"a": "finance_history", "b": "finance_history_functions", "c": "finance_history_debt"}
YEARS = (1967, *range(1970, 2013))
#: The headings before the figures in file a, and the column each is stored under. The two left out repeat the line number and the year.
IDENTITY = {
    "SortCode": None, "SurveyYr": None, "Year4": "year", "ID": "government_id", "IDChanged": "id_changes", "State Code": "state_fips",
    "Type Code": "government_type", "County": "census_county", "Name": "name", "Census Region": "census_region", "FIPS Code-State": None,
    "Weight": "weight", "FYEndDate": "fiscal_year_end", "YearofData": "data_year", "YearPop": "population_year",
    "YearDepSch": "dependent_school_year", "YearRetire": "retirement_year", "SchLevCode": "school_level", "Version": "version",
    "ReviseDate": "revised", "Data_Flag": "data_flag", "JacketUnit": "jacket_unit", "ZeroData": "zero_data", "Imputed Record": "imputed",
    "Population": "population",
}
_LEADING = ("SortCode", "Year4", "ID")
#: The one line of the archive that lacks a value: a district in Morgan County, Indiana, 2012, printed without its census region.
_WITHOUT_REGION = (2012, "154055104")
_FILE = re.compile(r"indfin(\d\d)([abc])\.txt")


@cache
def columns(part: str) -> dict[str, tuple[str, str]]:
    """The figures of one file in printed order: column name to heading and meaning."""
    with (_INVENTORY / "finance_history_columns.csv").open(encoding="utf-8", newline="") as source:
        return {row["name"]: (row["heading"], f"{row['heading']} ({row['code']}): {row['title']}") for row in csv.DictReader(source) if row["file"] == part}


@cache
def published_counts() -> dict[int, dict[str, int]]:
    """Governments per year and type code, from the user guide: 0 state, 1 county, 2 city, 3 township, 4 special and 5 school district, 6 federal."""
    types = {"0": "state", "1": "county", "2": "city", "3": "township", "4": "special_district", "5": "school_district", "6": "federal"}
    with (_INVENTORY / "finance_history_counts.csv").open(encoding="utf-8", newline="") as source:
        return {int(row["year"]): {code: int(row[name]) for code, name in types.items() if int(row[name])} for row in csv.DictReader(source)}


def _short(name: str) -> str:
    return name.rsplit("/", 1)[-1].lower()


def history_file(name: str) -> bool:
    return _FILE.fullmatch(_short(name)) is not None or _short(name) in ("allids.csv", "idxwalk.txt") or early_file(name)


def _records(member: Member) -> Iterator[tuple[int, list[str]]]:
    with member.open() as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""), skipinitialspace=True)
        for values in reader:
            if any(value.strip(" \x1a") for value in values):
                yield reader.line_num, values


def _whole(text: str, where: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise DamagedFileError(f"{where}: {text!r} is not a whole number") from None


def _header(lines: Iterator[tuple[int, list[str]]], expected: list[str], name: str) -> None:
    _, printed = next(lines, (0, []))
    if [value.strip() for value in printed] != expected:
        raise DamagedFileError(f"{name}: unexpected headings")


def read_history(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    short = _short(member.name)
    if short == "allids.csv":
        yield from _governments(member)
        return
    if short == "idxwalk.txt":
        yield from _changes(member)
        return
    if early_file(short):
        yield from read_early(member)
        return
    found = _FILE.fullmatch(short)
    assert found is not None
    survey, part = int(found[1]) + (1900 if int(found[1]) >= 67 else 2000), found[2]
    first = list(IDENTITY) if part == "a" else list(_LEADING)
    lines = _records(member)
    _header(lines, [*first, *(heading for heading, _ in columns(part).values())], member.name)
    width, table, start = len(first) + len(columns(part)), PARTS[part], len(first)
    year_at, id_at = first.index("Year4"), first.index("ID")
    for line, values in lines:
        where = f"{member.name} line {line}"
        if part == "a" and len(values) == width - 1 and (survey, values[id_at].strip()) == _WITHOUT_REGION:
            values.insert(first.index("Census Region"), "")
        if len(values) != width:
            raise DamagedFileError(f"{where}: {len(values)} values, expected {width}")
        if values[year_at].strip() != str(survey):
            raise DamagedFileError(f"{where}: year {values[year_at]!r} in the file of {survey}")
        try:
            figures = tuple(map(int, values[start:]))
        except ValueError:
            raise DamagedFileError(f"{where}: a figure is not a whole number") from None
        if part == "a":
            yield line, (table, (*_identity(dict(zip(first, values)), where), *figures))
        else:
            yield line, (table, (survey, _government(values[id_at], where), *figures))


def _government(text: str, where: str) -> str:
    text = text.strip()
    if not re.fullmatch(r"\d{9}", text):
        raise DamagedFileError(f"{where}: {text!r} is not a government number")
    return text


def _state(code: str, fips: str, where: str) -> str:
    """The FIPS code of the state; the federal government prints none and gets 00."""
    state = GOVERNMENTS_STATES.get(code.strip())
    if state is None or (fips.strip() or "00") != state:
        raise DamagedFileError(f"{where}: state {code!r} does not belong to FIPS code {fips!r}")
    return state


def _identity(printed: dict[str, str], where: str) -> Iterator[Any]:
    numbers = {"year", "id_changes", "government_type", "weight", "population"}
    for heading, column in IDENTITY.items():
        text = printed[heading].strip()
        if column is None:
            continue
        if column == "government_id":
            yield _government(text, where)
        elif column == "state_fips":
            yield _state(text, printed["FIPS Code-State"], where)
        elif column == "population" and text == ".":  # 13 governments
            yield None
        else:
            yield _whole(text, where) if column in numbers else text or None


def _governments(member: Member) -> Iterator[tuple[int, Row]]:
    """ALLids: every government of the archive under its present number, with the first and last year it is in."""
    lines = _records(member)
    _header(lines, ["ID", "IDChanged", "StateCode", "TypeCode", "County", "Name", "CensusReg", "FIPS_State", "Version", "JacketUnit", "ZeroData", "Population", "FirstYr", "LastYr"], member.name)
    for line, values in lines:
        where = f"{member.name} line {line}"
        if len(values) != 14:
            raise DamagedFileError(f"{where}: {len(values)} values, expected 14")
        code, changes, state, kind, county, name, region, fips, version, jacket, zero, population, first, last = (value.strip() for value in values)
        yield line, ("finance_history_government", (
            _government(code, where), _whole(changes, where), _state(state, fips, where), _whole(kind, where), county, name, region or None, version, jacket, zero,
            _whole(population.replace(",", ""), where), _whole(first, where), _whole(last, where)))


def _changes(member: Member) -> Iterator[tuple[int, Row]]:
    """IDxWalk: the earlier numbers of governments whose number changed; the archive prints the present one in every year."""
    lines = _records(member)
    _header(lines, ["SortCode", "Current ID", "Previous ID", "ID Change Number (1 = First)", "Total # of ID Changes", "Previous ID Reused", "Name", "Version", "Jacket Unit Flag",
        "First Year Previous ID Appears", "Last Year Previous ID Appears", "Date Added to File", "Date ID in DB Changed", "Code for Reason for ID Change", "Annotations"], member.name)
    for line, values in lines:
        where = f"{member.name} line {line}"
        if len(values) != 15:
            raise DamagedFileError(f"{where}: {len(values)} values, expected 15")
        _, now, before, number, total, reused, name, version, jacket, first, last, added, fixed, reason, note = (value.strip() for value in values)
        yield line, ("finance_history_id_change", (
            _government(now, where), _government(before, where), _whole(number, where), _whole(total, where), _whole(reused, where), name, version, jacket,
            _year(first, where), _year(last, where), _day(added, where), _day(fixed, where), _whole(reason, where), note or None))


def _year(text: str, where: str) -> int:
    value = _whole(text, where)
    return value if value > 1900 else value + (1900 if value >= 67 else 2000)


def _day(text: str, where: str) -> date | None:
    if not text:
        return None
    found = re.fullmatch(r"(\d\d?)/(\d\d?)/(\d\d)", text)
    if not found:
        raise DamagedFileError(f"{where}: {text!r} is not a date")
    month, day, short = map(int, found.groups())
    return date(short + (1900 if short >= 67 else 2000), month, day)


def check_history(conn: Connection[Any], year: int) -> None:
    """As many governments of each type and year as the guide says, the same ones in all three files, and local governments of every state."""
    held: dict[int, dict[str, int]] = {}
    states: dict[int, set[str]] = {}
    for row in conn.execute("SELECT year, government_type, state_fips, count(*) AS n FROM fact.finance_history GROUP BY 1, 2, 3").fetchall():
        kinds = held.setdefault(row["year"], {})
        kinds[str(row["government_type"])] = kinds.get(str(row["government_type"]), 0) + row["n"]
        if row["government_type"] not in (0, 6):
            states.setdefault(row["year"], set()).add(row["state_fips"])
    if wrong := [f"{y}: {held.get(y, {})}, published {counts}" for y, counts in published_counts().items() if held.get(y) != counts]:
        raise IncompleteCoverageError("finance history " + "; ".join(wrong[:3]))
    if missing := [f"{y}: {', '.join(sorted(STATE_FIPS - found))}" for y, found in sorted(states.items()) if STATE_FIPS - found]:
        raise IncompleteCoverageError("finance history, states without local governments: " + "; ".join(missing[:3]))
    for table in (PARTS["b"], PARTS["c"]):
        apart = conn.execute(f"SELECT count(*) AS n FROM fact.finance_history a FULL JOIN fact.{table} b USING (year, government_id) WHERE a.file_no IS NULL OR b.file_no IS NULL").fetchone()
        if apart and apart["n"]:
            raise IncompleteCoverageError(f"finance history: {apart['n']} governments are not in both fact.finance_history and fact.{table}")
    for table in ("finance_history_government", "finance_history_id_change"):
        if not conn.execute(f"SELECT 1 FROM fact.{table} LIMIT 1").fetchone():
            raise IncompleteCoverageError(f"finance history: no rows for fact.{table}; the archive may name the file differently")
    check_early(conn)
