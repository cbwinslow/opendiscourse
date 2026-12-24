"""Readers for county population by age, sex, race and Hispanic origin, 2000 to today.

Three series, named by their last year: 2010 (2000-2010), 2020 (2010-2020) and 2025 (2020-2025). The printed codes for years and
ages mean different things in different files, so every row also gets its real date and age range.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member

Row = tuple[str, tuple[Any, ...]]

_RACES = ("wa", "ba", "ia", "aa", "na", "tom", "wac", "bac", "iac", "aac", "nac")
#: People by sex: all, then each race alone (``wa`` white ... ``tom`` two or more) or in combination (``wac`` ...), then not Hispanic, then Hispanic.
GROUP_COLUMNS = ("tot_pop", "tot_male", "tot_female", *(f"{origin}{race}_{sex}" for origin, races in (("", _RACES), ("nh", ("", *_RACES)), ("h", ("", *_RACES))) for race in races for sex in ("male", "female")))
_AGES = ("under5", "age513", "age1417", "age1824", "age16plus", "age18plus", "age1544", "age2544", "age4564", "age65plus", "age04", "age59", *(f"age{a}{a + 4}" for a in range(10, 85, 5)), "age85plus")
AGE_SEX_COLUMNS = ("popestimate", "popest_male", "popest_fem", *(f"{age}_{sex}" for age in (*_AGES, "median_age") for sex in ("tot", "male", "fem")))


def population_file(name: str) -> bool:
    """National files, the state files of 2000-2010, and Puerto Rico's. The other state files repeat the national ones exactly
    (compared 2026-12-24), as do the 2000-2010 tables by age and by race, which only add up the state files."""
    short = name.rsplit("/", 1)[-1].lower()
    return re.fullmatch(
        r"co-est00int-alldata-\d\d\.csv|cc-est20\d\d-(alldata6?|syasex|agesex-all)\.csv|cc-est20\d\d-(syasex|agesex)-72\.csv|prm-est2020-agesex\.csv", short) is not None


def _moment(series: int, code: int, with_april_2020: bool, where: str) -> tuple[date, str]:
    """The day a year code stands for, and whether the number is a census count, the base of the estimates or an estimate."""
    dates: list[tuple[date, str]]
    if series == 2010:
        dates = [(date(2000, 4, 1), "base"), *((date(y, 7, 1), "estimate") for y in range(2000, 2010)), (date(2010, 4, 1), "census"), (date(2010, 7, 1), "estimate")]
    elif series == 2020:
        dates = [(date(2010, 4, 1), "census"), (date(2010, 4, 1), "base"), *((date(y, 7, 1), "estimate") for y in range(2010, 2020)),
                 *([(date(2020, 4, 1), "estimate")] if with_april_2020 else []), (date(2020, 7, 1), "estimate")]
    else:
        dates = [(date(2020, 4, 1), "base"), *((date(y, 7, 1), "estimate") for y in range(2020, series + 1))]
    if not 1 <= code <= len(dates):
        raise DamagedFileError(f"{where}: unknown year code {code}")
    return dates[code - 1]


def _ages(series: int, code: int, where: str) -> tuple[int | None, int | None]:
    """First and last age of a group; both empty for everyone, and no last age for 85 and older."""
    if code == (99 if series == 2010 else 0):
        return None, None
    if series == 2010 and code in (0, 1):  # the layout document says otherwise; the files add up only this way
        return (0, 0) if code == 0 else (1, 4)
    if not 1 <= code <= 18:
        raise DamagedFileError(f"{where}: unknown age group {code}")
    return (code - 1) * 5, None if code == 18 else code * 5 - 1


def _count(text: str, where: str) -> int | None:
    if text == "X":  # two areas of Alaska that did not exist at the 2010 census
        return None
    if not text.isdigit():
        raise DamagedFileError(f"{where}: {text!r} is not a count")
    return int(text)


def read_population(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    short = member.name.rsplit("/", 1)[-1].lower()
    six = "alldata6" in short
    with member.open() as raw:
        lines = csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""))
        names = [name.replace("ï»¿", "").strip('"').strip().lower() for name in next(lines)]
        kind, columns = _kind(short)
        if absent := {*columns, "year"} - set(names) - (set(GROUP_COLUMNS) if kind == "group" else set()):
            raise DamagedFileError(f"{member.name}: columns missing: {', '.join(sorted(absent))}")
        if unknown := set(names) - set(columns) - {"sumlev", "state", "county", "stname", "ctyname", "municipio", "name", "year", "agegrp", "age"}:
            raise DamagedFileError(f"{member.name}: unknown columns {', '.join(sorted(unknown))}")
        place = {name: position for position, name in enumerate(names)}
        spots = [place.get(name) for name in columns]
        for values in lines:
            if not any(values):
                continue
            where = f"{member.name} line {lines.line_num}"
            if len(values) != len(names):
                raise DamagedFileError(f"{where}: {len(values)} values for {len(names)} columns")
            moment, meaning = _moment(year, int(values[place["year"]]), six or "agesex" in short, where)
            if six and moment != date(2020, 4, 1):  # everything else is in the fuller file
                continue
            state = values[place["state"]].zfill(2) if "state" in place else "72"
            county = values[place["county" if "county" in place else "municipio"]].zfill(3)
            name = values[place["ctyname" if "ctyname" in place else "name"]]
            key = (year, state, county, moment, meaning)
            if kind == "group":
                group = int(values[place["agegrp"]])
                numbers = tuple(None if spot is None else _count(values[spot], where) for spot in spots)
                yield lines.line_num, ("county_population_group", (*key, group, *_ages(year, group, where), name, *numbers))
            elif kind == "age":
                numbers = tuple(_count(values[spot], where) for spot in spots if spot is not None)
                yield lines.line_num, ("county_population_single_age", (*key, int(values[place["age"]]), name, *numbers))
            else:
                numbers = tuple(_count(values[spot], where) for spot in spots[:-3] if spot is not None)
                medians = tuple(None if values[spot] == "X" else Decimal(values[spot]) for spot in spots[-3:] if spot is not None)
                yield lines.line_num, ("county_population_age_sex", (*key, name, *numbers, *medians))


def _kind(short: str) -> tuple[str, tuple[str, ...]]:
    if "alldata" in short:
        return "group", GROUP_COLUMNS
    return ("age", GROUP_COLUMNS[:3]) if "syasex" in short else ("age_sex", AGE_SEX_COLUMNS)


def check_population(conn: Connection[Any], year: int) -> None:
    """Every state in every table of the series, and Puerto Rico where it is published."""
    from .census_files import STATE_FIPS, IncompleteCoverageError

    wanted = {"county_population_group": STATE_FIPS}
    if year > 2010:
        wanted["county_population_age_sex"] = STATE_FIPS | {"72"}
    if year > 2020:
        wanted["county_population_single_age"] = STATE_FIPS | {"72"}
    for table, states in wanted.items():
        found = {row["state_fips"] for row in conn.execute(f"SELECT DISTINCT state_fips FROM fact.{table} WHERE series_end = %s", (year,)).fetchall()}
        if missing := sorted(states - found):
            raise IncompleteCoverageError(f"{table} {year}: {len(missing)} states missing: {', '.join(missing)}")
