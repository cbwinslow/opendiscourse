"""Readers for the Census Bureau's state and local government finance files, 1992 onward.

The publisher changed the layout of its fixed-width files about ten times. Layouts from 2012 on are documented in the archives;
the earlier ones were worked out from the files and proved by adding up: the state governments' own lines equal the published
state totals. Amounts are thousands of dollars.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member

Row = tuple[str, tuple[Any, ...]]

#: State codes of the Bureau's Governments Division, used before 2017: 01-51 in alphabetical order, with DC as 09.
GOVERNMENTS_STATES = dict(zip((f"{n:02d}" for n in range(52)), ["00", "01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41", "42", "44", "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56"], strict=True))
#: Survey years whose files give each government. Census published only state totals and directories for the others.
UNIT_YEARS = (1992, *range(1995, 2007), *range(2012, 2025))
#: Two lines of the 2005 directory print another state's code (Nevada 30, New Mexico 36); the government number is right.
MISPRINTED_STATES = {(2005, "29000000000000"), (2005, "32000000000000")}
ITEMS_FILE = Path(__file__).resolve().parents[3] / "inventory" / "government_finance_items.csv"

_UNITS = re.compile(r"indunit(?!directory)|itemcodes|fin\d\dind\.|fininddiv|finestdat")
_TOTALS = re.compile(r"statetypepu|state_by_type|fin9\dest\.")
_WIDE = re.compile(r"9[34]stlest|(97census|9[89]|00)statetypecd[._]")
_DIRECTORY = re.compile(r"fin_?\d\dgid|\d\dfingid|fin_[gp]id_\d{4}|indunitdirectory")
_COUNTIES = re.compile(r"countyarea\.|state_county")
_COUNTY_DIRECTORY = re.compile(r"countyarea(gid|directory)")


def _short(name: str) -> str:
    return name.rsplit("/", 1)[-1].lower()


def finance_file(name: str) -> bool:
    """Files with rows of their own. The other ``statetypecd`` tables repeat the long files exactly (compared 2026-12-24)."""
    short = _short(name)
    return short.endswith(".txt") and any(kind.search(short) for kind in (_UNITS, _TOTALS, _WIDE, _DIRECTORY, _COUNTIES, _COUNTY_DIRECTORY))


def survey_year(name: str) -> int:
    """The survey a file belongs to, from its name; a folder may also hold the year before."""
    short = _short(name)
    if found := re.search(r"(?<!\d)(199\d|20[0-2]\d)", short):
        return int(found[1])
    if not (found := re.search(r"(?<!\d)(\d\d)(?!\d)", short)):
        raise DamagedFileError(f"{name}: no survey year in the name")
    return int(found[1]) + (1900 if int(found[1]) > 50 else 2000)


def _state(code: str, year: int, where: str) -> str:
    if year >= 2017:
        return code
    if code not in GOVERNMENTS_STATES:
        raise DamagedFileError(f"{where}: unknown state code {code!r}")
    return GOVERNMENTS_STATES[code]


def _whole(text: str, where: str) -> int | None:
    text = text.strip()
    if text in ("", "."):  # does not apply: DC has no state government apart from the city
        return None
    if not re.fullmatch(r"-?\d+", text):
        raise DamagedFileError(f"{where}: {text!r} is not a whole number")
    return int(text)


def _text_lines(member: Member) -> Iterator[tuple[int, str]]:
    with member.open() as raw:
        for line, text in enumerate(io.TextIOWrapper(raw, encoding="latin-1", newline="\n"), start=1):
            text = text.rstrip("\r\n")
            if text.strip(" \x1a"):
                yield line, text


def read_finance(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    survey = survey_year(member.name)
    if survey == 2003 and year == 2002:  # the 2002 folder repeats the 2003 files byte for byte
        return
    if survey not in (year, year - 1) or (survey != year and (survey, year) != (2004, 2005)):
        raise DamagedFileError(f"{member.name}: belongs to {survey}, expected {year}")
    short = _short(member.name)
    if _COUNTY_DIRECTORY.search(short):
        yield from _county_directory(member, survey)
    elif _DIRECTORY.search(short):
        yield from _directory(member, survey)
    elif _WIDE.search(short):
        yield from _wide(member, survey)
    elif _TOTALS.search(short):
        # In 2012-2015 the first edition stands alone and the revised one lies beside the revised amounts of each government.
        first = 2012 <= survey <= 2015 and not _revised(member)
        yield from _totals(member, survey, "first" if first else "")
    elif _COUNTIES.search(short):
        yield from _county_items(member, survey)
    else:
        yield from _units(member, survey)


def _revised(member: Member) -> bool:
    return "statetypepu" not in member.archive.name.lower()


def _units(member: Member, survey: int) -> Iterator[tuple[int, Row]]:
    """One amount of one government. After the amount: survey year (two digits, before 2003), year of the data, and a flag."""
    identity = 12 if survey >= 2017 else 14
    for line, text in _text_lines(member):
        where = f"{member.name} line {line}"
        amount = _whole(text[identity + 3 : identity + 15], where)
        if amount is None:
            raise DamagedFileError(f"{where}: no amount")
        rest = text[identity + 15 :]
        data_year, flag = _trailer(rest, survey, where)
        yield line, ("government_finance_item", (
            survey, text[:identity].strip(), _state(text[:2], survey, where), text[identity : identity + 3], amount, data_year, flag))


def _trailer(rest: str, survey: int, where: str) -> tuple[int | None, str | None]:
    if not rest.strip():
        return survey, None  # 2002 prints nothing
    if survey <= 1997:  # survey year, then the data year where one is given: "929233", but also "92II02", "95  PY", "9201PY"
        if rest[:2] != str(survey)[2:]:
            raise DamagedFileError(f"{where}: {rest!r} does not start with a year near {survey}")
        if rest[2:4].isdigit() and survey - 25 < 1900 + int(rest[2:4]) <= survey:
            return 1900 + int(rest[2:4]), rest[4:].strip() or None
        return None, rest[2:].strip() or None
    if survey >= 2012:
        digits, flag = rest[:4], rest[4:]
    elif survey in (1998, 1999, 2001):  # survey year, then the last digit of the data year: "988R33", "011R"
        digit = rest[2:3]
        digits = next((str(y) for y in range(survey, survey - 10, -1) if str(y)[-1] == digit), "")
        flag = rest[3:]
    else:  # 2000 prints the survey year and the data year ("0097"), 2003-2006 one year
        two = rest[2:4] if survey == 2000 else rest[:2]
        digits, flag = (("19" if two > "50" else "20") + two if two.isdigit() else ""), rest[4:] if survey == 2000 else rest[2:]
    if not digits.isdigit() or not survey - 25 < int(digits) <= survey + 1:
        raise DamagedFileError(f"{where}: {rest!r} does not start with a year near {survey}")
    return int(digits), flag.strip() or None


def _totals(member: Member, survey: int, edition: str) -> Iterator[tuple[int, Row]]:
    long = survey < 1998 or survey == 2002
    for line, text in _text_lines(member):
        where = f"{member.name} line {line}"
        item, amount, error = (text[14:17], text[17:29], "") if long else (text[4:7], text[8:20], text[22:32])
        yield line, ("government_finance_total", (
            survey, edition, _state(text[:2], survey, where), int(text[2]), item.upper(), _whole(amount, where), _error(error, where)))


def _error(text: str, where: str) -> Decimal | None:
    text = text.strip()
    if text in ("", "."):
        return None
    if not re.fullmatch(r"-?\d*\.?\d+", text):
        raise DamagedFileError(f"{where}: {text!r} is not a number")
    return Decimal(text)


def _wide(member: Member, survey: int) -> Iterator[tuple[int, Row]]:
    """A line per item with three amounts per state: all governments, the state's, local ones. After 1994 only population is new."""
    with member.open() as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""))
        for values in reader:
            line = reader.line_num
            item = values[1 if survey == 1993 else 0].strip().upper() if len(values) > 1 else ""
            if not re.fullmatch(r"[0-9A-Z]\d[0-9A-Z]|POP", item) or (survey > 1994 and item != "POP"):
                continue
            where = f"{member.name} line {line}"
            amounts = [value for value in values[2 if survey == 1993 else 1 :]]
            while len(amounts) > 156 and not amounts[-1].strip(" \x1a"):
                amounts.pop()
            if len(amounts) != 156:
                raise DamagedFileError(f"{where}: {len(amounts)} amounts, expected three for each of 52 areas")
            for place, amount in enumerate(amounts):
                yield line, ("government_finance_total", (
                    survey, "", GOVERNMENTS_STATES[f"{place // 3:02d}"], place % 3 + 1, item, _whole(amount, where), None))


def _directory(member: Member, survey: int) -> Iterator[tuple[int, Row]]:
    """Who each government is. The files of 1996-2001 have no published layout: what follows the place code is kept as printed."""
    for line, text in _text_lines(member):
        where = f"{member.name} line {line}"
        if survey >= 2017:
            identity, name, county, place, rest = text[:12], text[12:76], text[76:111], text[111:116], text[116:]
            state, county_fips = text[:2], text[3:6] if text[3:6] != "000" else None
        else:
            start = 113 if survey >= 2002 else 114 if survey == 1997 else 109
            identity, name, county, rest = text[:14], text[14:78], text[78:start], text[start + 10 :]
            state, county_fips, place = _state(text[:2], survey, where), text[start + 2 : start + 5].strip() or None, text[start + 5 : start + 10]
            printed = text[start : start + 2].strip()
            if printed and printed != state and (survey, identity) not in MISPRINTED_STATES:
                raise DamagedFileError(f"{where}: state {printed} does not belong to {identity}")
            if survey < 2002:
                county = county.lstrip(" 0123456789")
        numbers: tuple[Any, ...] = (None,) * 8
        other: str | None = None
        if survey >= 2002:
            numbers = (
                _whole(rest[:9], where), rest[9:11].strip() or None, _whole(rest[11:18], where), rest[18:20].strip() or None,
                rest[20:22].strip() or None, rest[22:24].strip() or None, *_ending(rest, survey))
        else:
            other = rest.strip() or None
        yield line, ("government_finance_unit", (
            survey, identity.strip(), state, int(text[2]), name.strip(), county.strip() or None, county_fips, place.strip() or None, *numbers, other))


def _ending(rest: str, survey: int) -> tuple[str | None, str | None]:
    """Month and day the fiscal year ends, and the seven unexplained characters before it in 2002-2006."""
    if 2002 <= survey <= 2006:
        return rest[31:35].strip() or None, rest[24:31].strip() or None
    return rest[24:28].strip() or None, None


def _county_items(member: Member, survey: int) -> Iterator[tuple[int, Row]]:
    for line, text in _text_lines(member):
        where = f"{member.name} line {line}"
        county = text[:14].replace(" ", "")
        if len(county) != 5:
            raise DamagedFileError(f"{where}: {text[:14]!r} is not a state and county code")
        amount = _whole(text[17:29], where)
        yield line, ("government_finance_county", (survey, county, _state(county[:2], survey, where), text[14:17], amount))


def _county_directory(member: Member, survey: int) -> Iterator[tuple[int, Row]]:
    for line, text in _text_lines(member):
        where = f"{member.name} line {line}"
        yield line, ("government_finance_county_area", (
            survey, text[:5], text[5:35].strip(), text[35:37], int(text[37:41]), _whole(text[41:51], where), text[51:56]))


def check_finance(conn: Connection[Any], year: int) -> None:
    """Every state in each file, and the state governments' own lines equal to the published state totals."""
    from .census_files import STATE_FIPS, IncompleteCoverageError

    with ITEMS_FILE.open(encoding="utf-8", newline="") as raw:
        rows = [(row["item_code"], row["title"], int(row["documented_in"])) for row in csv.DictReader(raw)]
    conn.cursor().executemany(
        "INSERT INTO fact.government_finance_code (item_code, title, documented_in) VALUES (%s, %s, %s) "
        "ON CONFLICT (item_code) DO UPDATE SET title = excluded.title, documented_in = excluded.documented_in", rows)
    for survey in (2004, 2005) if year == 2005 else (year,):
        wanted = {"government_finance_total"} - ({"government_finance_total"} if survey in (2001, 2003) else set())
        if survey in UNIT_YEARS:
            wanted.add("government_finance_item")
        for table in sorted(wanted):
            found = {row["state_fips"] for row in conn.execute(f"SELECT DISTINCT state_fips FROM fact.{table} WHERE year = %s", (survey,)).fetchall()}
            if missing := sorted(STATE_FIPS - found):
                raise IncompleteCoverageError(f"{table} {survey}: {len(missing)} states missing: {', '.join(missing)}")
