"""Load the national statistics that ``download-census`` keeps: poverty, health insurance, building permits, house prices,
the regional and national accounts, government finances, county population by age, the voting survey, and county jobs and wages.

Each product has one reader that turns its published files into typed rows, or for the largest one its own bulk load. Everything else is shared: the files are fetched
when none are held, the rows go into the database in one transaction, every stored value is compared with the file, and the
rows of the version being replaced disappear in the same transaction. A file that breaks its published layout stops the load.
"""

from __future__ import annotations

import csv
import io
import re
from array import array
from collections.abc import Callable, Collection, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from psycopg import Connection, sql
from psycopg.rows import tuple_row

from ..db import connect
from ..files import DamagedFileError, Member, csv_rows, fixed_width_rows, members
from ..models import national_statistics as tables
from ..repositories.artifacts import current_artifacts
from ..spans import traced
from .census_files import (
    STATE_FIPS,
    CensusFilesConnector,
    IncompleteCoverageError,
    products,
    require_whole_country,
)
from .connector import BaseConnector, ConnectorContext, run_connector
from .county_income import check_income, income_file, read_income
from .county_migration import check_migration, migration_file, read_migration
from .county_population import check_population, population_file, read_population
from .cps_voting import check_voting, read_voting, voting_file
from .economic_indicators import check_indicators, indicator_file, read_indicators
from .election_results import check_results, read_results, results_file
from .election_survey import check_survey, read_survey, survey_file
from .federal_reserve import check_reserve, read_reserve, reserve_file
from .finance_history import check_history, history_file, read_history
from .government_finance import check_finance, finance_file, read_finance
from .jobs_and_wages import check_jobs, code_file, jobs_file, load_jobs, read_codes
from .medicaid_new_adults import adult_file, check_adults, read_adults
from .national_accounts import accounts_file, check_accounts, read_accounts
from .population_groups import check_groups, group_file, read_groups
from .school_finance import check_schools, read_schools, school_file

#: A stored row: table name, then its values after ``file_no`` and ``source_line``.
Row = tuple[str, tuple[Any, ...]]


@dataclass(frozen=True)
class Source:
    """One published file, or one member of an archive."""

    artifact_id: Any
    member: Member


@dataclass(frozen=True)
class Statistics:
    """A product: which members hold data, how they become rows, and whether a new release replaces every earlier one."""

    tables: tuple[str, ...]
    wanted: Callable[[str], bool]
    read: Callable[[Member, int], Iterator[tuple[int, Row]]] | None
    whole_history: bool = False
    check: Callable[[Connection[Any], int], None] | None = None
    national_file: bool = False  # one file may hold every state, so the states inside count and not the file names
    file_by_file: bool = False  # files share no key and change on days of their own: one that did not change keeps its rows
    newest: tuple[tuple[str, str], ...] = ()  # (table, date column): a release that ends earlier than the loaded one is refused
    bulk: Callable[[Connection[Any], Member, int, int], dict[str, int]] | None = None  # in place of ``read``: loads and proves one file itself


def number(text: str, where: str, *, missing: tuple[str, ...] = ("", ".")) -> Decimal | None:
    """A published number exactly as printed; the publisher's sign for "none" is NULL and anything else is an error."""
    text = text.strip()
    if text in missing:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise DamagedFileError(f"{where}: {text!r} is not a number") from None
    if not value.is_finite():
        raise DamagedFileError(f"{where}: {text!r} is not a number")
    return value


def _lines(member: Member) -> Iterator[tuple[int, list[str]]]:
    """Comma-separated lines with their number, without blank lines and the end mark of old DOS files."""
    with member.open() as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""))
        for row in reader:
            values = [value.strip() for value in row]
            if any(value not in ("", "\x1a") for value in values):
                yield reader.line_num, values


# Poverty and income (SAIPE)

_BOUNDED = [("poor", 8, 9), ("poor_pct", 35, 5), ("poor_0_17", 50, 9), ("poor_0_17_pct", 77, 5), ("poor_5_17_in_families", 92, 9),
            ("poor_5_17_in_families_pct", 119, 5), ("median_income", 134, 0), ("poor_0_4", 155, 8), ("poor_0_4_pct", 179, 5)]
_ESTIMATE = [("state", 1, 2), ("county", 4, 3), *(
    (f"{name}{end}", start + place * step if step else (134, 141, 148)[place], step - 1 if step else 6)
    for name, start, step in _BOUNDED for place, end in enumerate(("", "_low", "_high"))
), ("name", 194, 45), ("postal", 240, 2)]
_DISTRICT_1995 = [("state", 1, 2), ("district", 5, 5), ("name", 11, 35), ("population", 47, 8), ("children", 56, 8), ("poor", 65, 8)]
_DISTRICT_1997 = [("state", 1, 2), ("district", 4, 5), ("name", 10, 65), ("population", 76, 8), ("children", 85, 8), ("poor", 94, 8)]
_DISTRICT_2010 = [("state", 1, 2), ("district", 4, 5), ("name", 10, 72), ("population", 83, 8), ("children", 92, 8), ("poor", 101, 8)]


def _poverty_file(name: str) -> bool:
    """National and state files both count: together they prove that no state is missing and that they agree."""
    return re.search(r"(^|/)(est|sd|ussd)\d\d.*\.(txt|dat)$", name, re.IGNORECASE) is not None


def read_poverty(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    districts = "sd" in member.name.rsplit("/", 1)[-1].lower()[:4]
    layout = _ESTIMATE if not districts else _DISTRICT_1995 if year < 1997 else _DISTRICT_1997 if year < 2010 else _DISTRICT_2010
    for line, row in enumerate(fixed_width_rows(member, layout), start=1):
        where = f"{member.name} line {line}"
        state = row["state"].strip().zfill(2)
        if districts:
            yield line, ("poverty_school_district", (
                year, state, row["district"].strip().zfill(5), row["name"].strip(), *(number(row[k], where) for k in ("population", "children", "poor"))))
        else:
            yield line, ("poverty_estimate", (
                year, state, row["county"].strip().zfill(3), row["name"].strip(), row["postal"].strip() or None,
                *(number(row[key], where) for key, _, _ in _ESTIMATE[2:-2])))


def check_poverty(conn: Connection[Any], year: int) -> None:
    """Every state must be there in each kind of file the year has: no districts in 1993 and 1998, only state totals in 1996."""
    expected = {"poverty_estimate": sql.SQL("year = %s AND (county_fips <> '000') = (year <> 1996)")}
    if year not in (1993, 1996, 1998):
        expected["poverty_school_district"] = sql.SQL("year = %s")
    for table, rows in expected.items():
        found = {row["state_fips"] for row in conn.execute(
            sql.SQL("SELECT DISTINCT state_fips FROM fact.{} WHERE ").format(sql.Identifier(table)) + rows, (year,)).fetchall()}
        if missing := sorted(STATE_FIPS - found):
            raise IncompleteCoverageError(f"{table} {year}: {len(missing)} states missing: {', '.join(missing)}")


# Health insurance (SAHIE)

_SAHIE_2005 = [("statefips", 1, 2), ("countyfips", 4, 3), ("geocat", 8, 2), ("agecat", 11, 1), ("racecat", 13, 1), ("sexcat", 15, 1), ("iprcat", 17, 1),
               ("pop", 19, 8), ("nic", 28, 8), ("nic_moe", 37, 8), ("nui", 46, 8), ("nui_moe", 55, 8), ("pctelig", 64, 4), ("pctelig_moe", 69, 4)]
_SAHIE_VALUES = ("pop", "nipr", "nipr_moe", "nui", "nui_moe", "nic", "nic_moe", "pctui", "pctui_moe", "pctic", "pctic_moe", "pctelig", "pctelig_moe", "pctliic", "pctliic_moe")


def _insurance_file(name: str) -> bool:
    """The comma-separated edition; 2005 has only the printed one. The 2013 comparison and 2023 supplement are read too."""
    return name.lower().endswith(".csv") or "sahie-2005" in name.lower()


def read_insurance(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    rows = _insurance_2005(member) if year == 2005 else _insurance_csv(member)
    for line, row in rows:
        where = f"{member.name} line {line}"
        if int(row.get("year", year)) != year:
            raise DamagedFileError(f"{where}: year {row['year']}, expected {year}")
        yield line, ("health_insurance_estimate", (
            year, row.get("version", "").strip(), row["statefips"].strip().zfill(2), row["countyfips"].strip().zfill(3),
            *(int(row[k]) for k in ("agecat", "racecat", "sexcat", "iprcat")), *(number(row.get(k, ""), where) for k in _SAHIE_VALUES)))


def _insurance_2005(member: Member) -> Iterator[tuple[int, dict[str, str]]]:
    with member.open() as raw:
        started = False
        for line, text in enumerate(io.TextIOWrapper(raw, encoding="latin-1"), start=1):
            if started and text.strip():
                if len(text.rstrip("\r\n")) < _SAHIE_2005[-1][1] + _SAHIE_2005[-1][2] - 1:
                    raise DamagedFileError(f"{member.name} line {line}: the line is cut short")
                yield line, {name: text[start - 1 : start - 1 + width] for name, start, width in _SAHIE_2005}
            started = started or text.startswith("Datalines Follow")
    if not started:
        raise DamagedFileError(f"{member.name}: the line that announces the data is missing")


def _insurance_csv(member: Member) -> Iterator[tuple[int, dict[str, str]]]:
    names: list[str] = []
    for line, values in _lines(member):
        if not names:
            if [value.lower() for value in values[:2]] in (["year", "version"], ["year", "statefips"]):
                names = [value.lower() for value in values]
                while names and not names[-1]:
                    names.pop()
            continue
        if len(values) < len(names) or any(values[len(names) :]):
            raise DamagedFileError(f"{member.name} line {line}: {len(values)} values for {len(names)} columns")
        yield line, dict(zip(names, values, strict=False))
    if not names:
        raise DamagedFileError(f"{member.name}: no column names found")


# Building permits

#: Column heading (both printed lines, lower case) to stored column. A code is padded to its width, which some old years lost.
_PERMIT_COLUMNS: dict[str, tuple[str, int]] = {
    "state code": ("state_fips", 2), "fips state": ("state_fips", 2), "6-digit id": ("permit_office_id", 6), "county code": ("county_fips", 3),
    "fips county": ("county_fips", 3), "place code": ("census_place", 4), "census place code": ("census_place", 4), "fips place code": ("fips_place", 5),
    "fips mcd code": ("fips_mcd", 5), "pop": ("place_population", 0), "msa/ cmsa": ("msa_or_cmsa", 4), "pmsa code": ("pmsa", 4), "csa csa": ("csa", 3),
    "csa code": ("csa", 3), "cbsa code": ("cbsa", 5), "footnote code": ("footnote", 0), "central city": ("central_city", 0), "zip code": ("zip_code", 0),
    "region code": ("region", 0), "division code": ("division", 0), "number of months rep": ("months_reported", 0), "": ("months_reported_second", 0),
    "place name": ("name", 0), "state name": ("name", 0), "county name": ("name", 0), "survey date": ("date", 0),
}
_PERMIT_TEXT = ("region", "division", "census_place", "fips_place", "fips_mcd", "msa_or_cmsa", "pmsa", "csa", "cbsa", "footnote", "central_city", "zip_code")
_LEVELS = {"st": "state", "co": "county"}


def _permit_file(name: str) -> bool:
    return re.search(r"(^|/)(st|co|ne|mw|so|we)\d{4}a\.txt$", name, re.IGNORECASE) is not None


def read_permits(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    level = _LEVELS.get(member.name.rsplit("/", 1)[-1][:2].lower(), "place")
    lines = _lines(member)
    (_, first), (_, second) = next(lines), next(lines)
    count = first.index("1-unit") - 1
    if [x.lower() for x in second[count : count + 3]] != ["bldgs", "units", "value"]:
        raise DamagedFileError(f"{member.name}: the numbers do not start where the heading says")
    try:
        columns = [_PERMIT_COLUMNS[f"{a} {b}".strip().lower()] for a, b in zip(first[:count], second[:count], strict=True)]
    except KeyError as exc:
        raise DamagedFileError(f"{member.name}: unknown column {exc}") from None
    for line, values in lines:
        where = f"{member.name} line {line}"
        if len(values) < count + 24:
            raise DamagedFileError(f"{where}: {len(values)} values, expected {count + 24}")
        if extra := len(values) - count - 24:  # an unquoted comma in the name, which is the last value before the numbers
            values = [*values[: count - 1], ", ".join(values[count - 1 : count + extra]), *values[count + extra :]]
        row = {name: value.zfill(width) if value else "" for (name, width), value in zip(columns, values, strict=False)}
        if row["date"] not in (f"{year % 100:02d}99", str(year), f"{year}99"):
            raise DamagedFileError(f"{where}: survey date {row['date']}, expected {year}")
        name = re.sub(r"[ .]*\.[ .]*$", "", row["name"]) if year < 1999 else row["name"]
        yield line, ("building_permit", (
            year, level, row["state_fips"], row.get("county_fips", ""), row.get("permit_office_id", ""), name,
            *(row.get(key) or None for key in _PERMIT_TEXT),
            *(number(row.get(key, ""), where) for key in ("place_population", "months_reported", "months_reported_second")),
            *(number(value, where) for value in values[count:])))


# House prices (FHFA)

_PRICE_CODE = {"cbsa": "CBSA", "county": "FIPS code", "state": "FIPS", "zip3": "Three-Digit ZIP Code", "zip5": "Five-Digit ZIP Code", "national": ""}
_PRICE_VALUES = ("Annual Change (%)", "HPI", "HPI with 1990 base", "HPI with 2000 base")


def _price_file(name: str) -> bool:
    return name.lower().endswith((".csv", ".xlsx"))


def read_prices(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    name = member.name.lower()
    if "hpi_master" in name:
        for line, row in enumerate(csv_rows(member), start=2):
            where = f"{member.name} line {line}"
            yield line, ("house_price_period", (
                row["hpi_type"], row["hpi_flavor"], row["frequency"], row["level"], row["place_id"], int(row["yr"]), int(row["period"]), row["place_name"],
                *(number(row[k], where) for k in ("index_nsa", "index_sa", "rstderr")), row["note"] or None))
    elif "at_tract" in name:
        for line, row in enumerate(csv_rows(member), start=2):
            where = f"{member.name} line {line}"
            yield line, ("house_price_year", (
                "tract", row["tract"], int(row["year"]), None, row["state_abbr"], *(number(row[k], where) for k in ("annual_change", "hpi", "hpi1990", "hpi2000"))))
    else:
        yield from _price_workbook(member)


def _price_workbook(member: Member) -> Iterator[tuple[int, Row]]:
    import openpyxl

    level = next((key for key in _PRICE_CODE if f"hpi_at_{key}" in member.name.lower()), None)
    if level is None:
        raise DamagedFileError(f"{member.name}: unknown kind of area")
    names: list[str] = []
    # The workbook is a ZIP file itself, so it is opened as kept and not through ``Member.open``.
    with member.archive.open("rb") as raw, closing(openpyxl.load_workbook(raw, read_only=True, data_only=True)) as book:
        for line, values in enumerate(book.worksheets[0].iter_rows(values_only=True), start=1):
            if not names:
                if "Year" in values and "HPI" in values:
                    names = [str(value).strip() if value is not None else "" for value in values]
                continue
            row = dict(zip(names, values, strict=False))
            if row["Year"] is None:
                continue
            where = f"{member.name} line {line}"
            place = " ".join(str(row[key]) for key in ("County", "Name") if row.get(key)) or (str(row["State"]) if level == "state" else None)
            state = row.get("Abbreviation") or (row.get("State") if level == "county" else None)
            yield line, ("house_price_year", (
                level, str(row[_PRICE_CODE[level]]) if _PRICE_CODE[level] else "US", int(row["Year"]), place, state,
                *(number("" if row[key] is None else str(row[key]), where) for key in _PRICE_VALUES)))
    if not names:
        raise DamagedFileError(f"{member.name}: no column names found")


# Regional accounts (BEA)

_MARK = re.compile(r"\([A-Z]+\)")


def _economy_file(name: str) -> bool:
    """The file with all areas of each table. The archives repeat it state by state, except for three table families."""
    return re.search(r"__ALL_AREAS_|_(MSA|PORT|STATE)_\d", name) is not None and name.endswith(".csv")


def read_economy(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    lines = _lines(member)
    _, names = next(lines)
    years = [int(value) for value in names[8:]]
    if names[:8] != ["GeoFIPS", "GeoName", "Region", "TableName", "LineCode", "IndustryClassification", "Description", "Unit"] or years != list(range(years[0], years[0] + len(years))):
        raise DamagedFileError(f"{member.name}: unexpected columns")
    described: set[str] = set()
    for line, values in lines:
        if len(values) == 1:  # closing notes
            continue
        where = f"{member.name} line {line}"
        if len(values) != len(names):
            raise DamagedFileError(f"{where}: {len(values)} values for {len(names)} columns")
        geo, place, region, table, code, industry, description, unit = (value.strip(' "') for value in values[:8])
        if code not in described:
            described.add(code)
            yield line, ("regional_economy_line", (table, int(code), industry if industry != "..." else None, description, unit))
        marks = tuple(value if _MARK.fullmatch(value) else None for value in values[8:])
        numbers = tuple(None if mark else number(value, where, missing=()) for mark, value in zip(marks, values[8:], strict=True))
        yield line, ("regional_economy", (table, int(code), geo, place, region or None, years[0], numbers, marks if any(marks) else None))


STATISTICS: dict[str, Statistics] = {
    "poverty_and_income": Statistics(("poverty_estimate", "poverty_school_district"), _poverty_file, read_poverty, check=check_poverty, national_file=True),
    "health_insurance": Statistics(("health_insurance_estimate",), _insurance_file, read_insurance),
    "building_permits": Statistics(("building_permit",), _permit_file, read_permits),
    "house_prices": Statistics(("house_price_year", "house_price_period"), _price_file, read_prices, whole_history=True),
    "regional_economy": Statistics(("regional_economy_line", "regional_economy"), _economy_file, read_economy, whole_history=True),
    "national_accounts": Statistics(
        ("national_account_table", "national_account_series", "national_account_line", "national_account_value"),
        accounts_file, read_accounts, whole_history=True, check=check_accounts, national_file=True),
    "federal_reserve": Statistics(
        ("federal_reserve_series", "federal_reserve_group", "federal_reserve_attribute", "federal_reserve_value"),
        reserve_file, read_reserve, whole_history=True, check=check_reserve, national_file=True, file_by_file=True),
    "economic_indicators": Statistics(
        ("economic_indicator_program", "economic_indicator_code", "economic_indicator_value"),
        indicator_file, read_indicators, whole_history=True, check=check_indicators, national_file=True, file_by_file=True),
    "government_finances": Statistics(
        ("government_finance_unit", "government_finance_item", "government_finance_total", "government_finance_county", "government_finance_county_area"),
        finance_file, read_finance, check=check_finance),
    "county_population_by_age": Statistics(
        ("county_population_group", "county_population_single_age", "county_population_age_sex"), population_file, read_population, check=check_population),
    "voting_survey": Statistics(("cps_voting_person", "cps_voting_weight"), voting_file, read_voting, check=check_voting, national_file=True),
    "jobs_and_wages": Statistics(("jobs_and_wages_year",), jobs_file, None, check=check_jobs, national_file=True, bulk=load_jobs),
    "county_migration": Statistics(("county_migration",), migration_file, read_migration, check=check_migration, national_file=True),
    "county_income": Statistics(("county_income",), income_file, read_income, check=check_income, national_file=True),
    "election_results": Statistics(("election_line", "election_vote", "election_party"), results_file, read_results, check=check_results, national_file=True),
    "election_survey": Statistics(("election_survey_area", "election_survey_answer", "election_survey_item"), survey_file, read_survey, check=check_survey, national_file=True),
    "school_finances": Statistics(("school_finance", "school_finance_flag"), school_file, read_schools, check=check_schools, national_file=True),
    "government_finances_history": Statistics(
        ("finance_history", "finance_history_functions", "finance_history_debt", "finance_history_government", "finance_history_id_change", "school_finance_early"),
        history_file, read_history, whole_history=True, check=check_history, national_file=True),
    "population_groups": Statistics(
        ("population_group", "population_group_line", "population_group_count"), group_file, read_groups, check=check_groups, file_by_file=True),
    "medicaid_new_adult_group": Statistics(
        ("medicaid_new_adult_enrollment", "medicaid_new_adult_enrollment_nation", "medicaid_new_adult_spending", "medicaid_new_adult_spending_nation"),
        adult_file, read_adults, whole_history=True, check=check_adults, national_file=True,
        newest=(("medicaid_new_adult_enrollment", "month"), ("medicaid_new_adult_spending", "quarter_end"))),
    "jobs_and_wages_codes": Statistics(("jobs_and_wages_code",), code_file, read_codes, whole_history=True),
}


def _columns(table: str) -> list[str]:
    return [column.name for column in tables.SQLModel.metadata.tables[f"fact.{table}"].columns]


#: Records that two published files give differently. The one read first, from the state's own file, is kept.
#: Kalawao County (few residents, nobody poor), 1993 median income: 10,000 in Hawaii's file, 8,746 in the national one.
#: Yellowstone National Park, Montana, 1993 median income: 30,432 in Montana's file, 36,443 in the national one.
KNOWN_CONTRADICTIONS = {("poverty_estimate", 1993, "15", "005"), ("poverty_estimate", 1993, "30", "113")}


class _Keys:
    """Rows met more than once. A repeat is dropped, also when only the place's name differs, which is reported; a repeat with
    other values stops the load."""

    def __init__(self, names: Iterable[str]) -> None:
        self._where: dict[str, list[int]] = {}
        for name in names:
            columns = _columns(name)[2:]
            keys = [column.name for column in tables.SQLModel.metadata.tables[f"fact.{name}"].primary_key.columns]
            self._where[name] = [columns.index(key) for key in keys]
        self._name = {name: _columns(name)[2:].index("name") for name in names if "name" in _columns(name)}
        self._seen: dict[int, int] = {}  # hash of the key, not the key: millions of rows
        self._contents, self._names = array("q"), array("q")
        self.repeats = 0
        self.other_names: list[str] = []

    def forget(self) -> None:
        """Start anew, for a product whose files share no key."""
        self._seen.clear()
        del self._contents[:], self._names[:]

    def is_new(self, table: str, values: tuple[Any, ...], where: str) -> bool:
        key = (table, *(values[place] for place in self._where[table]))
        before = self._seen.setdefault(hash(key), len(self._seen))
        place = self._name.get(table)
        name = "" if place is None else values[place]
        content = hash(values if place is None else values[:place] + values[place + 1 :])
        if before == len(self._contents):
            self._contents.append(content)
            self._names.append(hash(name))
            return True
        if self._contents[before] != content and key not in KNOWN_CONTRADICTIONS:
            raise DamagedFileError(f"{where}: {key[1:]} was already read with other values")
        if (self._contents[before], self._names[before]) != (content, hash(name)):
            self.other_names.append(f"{where}: {name}")
        self.repeats += 1
        return False


def _comparable(values: Iterable[Any]) -> int:
    """A number that is equal for equal rows; the sum over a table does not depend on the order."""
    return hash(tuple(tuple(value) if isinstance(value, list) else value for value in values))


def _newest(conn: Connection[Any], kind: Statistics) -> dict[str, Any]:
    """The last period held in each table whose end must not move back."""
    found = {}
    for table, column in kind.newest:
        row = conn.execute(sql.SQL("SELECT max({}) AS last FROM fact.{}").format(sql.Identifier(column), sql.Identifier(table))).fetchone()
        found[f"fact.{table}"] = row and row["last"]
    return found


@traced()
def load(conn: Connection[Any], product: str, year: int, sources: list[Source], report: Callable[[str], None] = lambda text: None, kept: Collection[tuple[Any, str]] = ()) -> dict[str, Any]:
    """Replace one release of ``product`` in the caller's transaction; raise unless every stored value equals the files.

    Files in ``kept`` (artifact and member) stay as they are and are not among ``sources``."""
    kind = STATISTICS[product]
    replaced = "product = %s" if kind.whole_history else "product = %s AND release_year = %s"
    old = [row["file_no"] for row in conn.execute(
        f"SELECT file_no, source_artifact_id, member FROM fact.statistics_file WHERE {replaced}", (product,) if kind.whole_history else (product, year)).fetchall()
        if (row["source_artifact_id"], row["member"]) not in kept]
    if kind.bulk:
        return _load_bulk(conn, product, year, sources, old, report)
    assert kind.read is not None
    before = _newest(conn, kind)
    if old:
        for table in kind.tables:
            conn.execute(sql.SQL("DELETE FROM fact.{} WHERE file_no = ANY(%s)").format(sql.Identifier(table)), (old,))
        conn.execute("DELETE FROM fact.statistics_file WHERE file_no = ANY(%s)", (old,))
    keys, expected, counts, new = _Keys(kind.tables), dict.fromkeys(kind.tables, 0), dict.fromkeys(kind.tables, 0), []
    names = {table: sql.SQL(", ").join(map(sql.Identifier, _columns(table))) for table in kind.tables}
    copies = {table: sql.SQL("COPY fact.{} ({}) FROM STDIN").format(sql.Identifier(table), names[table]) for table in kind.tables}
    for position, source in enumerate(sources, start=1):
        name = source.member.name
        report(f"{product} {year}: file {position} of {len(sources)}, {name}")
        made = conn.execute(
            "INSERT INTO fact.statistics_file (product, release_year, source_artifact_id, member, row_count) VALUES (%s, %s, %s, %s, 0) RETURNING file_no",
            (product, year, source.artifact_id, name)).fetchone()
        assert made is not None
        new.append(made["file_no"])
        added = 0
        if kind.file_by_file:
            keys.forget()
        for table, batch in _batches(source.member, year, kind.read):
            fresh = [(new[-1], line, *values) for line, values in batch if keys.is_new(table, values, f"{name} line {line}")]
            with conn.cursor() as cur, cur.copy(copies[table]) as copy:
                for row in fresh:
                    copy.write_row([list(value) if isinstance(value, tuple) else value for value in row])
            expected[table] = (expected[table] + sum(map(_comparable, fresh))) % 2**64
            counts[table] += len(fresh)
            added += len(fresh)
        conn.execute("UPDATE fact.statistics_file SET row_count = %s WHERE file_no = %s", (added, new[-1]))
    if not kind.check and not all(counts.values()):
        raise IncompleteCoverageError(f"{product} {year}: no rows for {[table for table, n in counts.items() if not n]}")
    for table in kind.tables:
        report(f"{product} {year}: comparing fact.{table} with the files")
        found = total = 0
        with conn.cursor(name=f"proof_{table}", row_factory=tuple_row) as cur:
            cur.itersize = 20_000
            cur.execute(sql.SQL("SELECT {} FROM fact.{} WHERE file_no = ANY(%s)").format(names[table], sql.Identifier(table)), (new,))
            for row in cur:
                total = (total + _comparable(row)) % 2**64
                found += 1
        if (found, total) != (counts[table], expected[table]):
            raise RuntimeError(f"{product} {year}: fact.{table} does not hold what the files say; nothing was changed")
    for (place, held), now in zip(before.items(), _newest(conn, kind).values(), strict=True):
        if held is not None and (now is None or now < held):
            raise IncompleteCoverageError(f"{product} {year}: {place} ends at {now}, but the loaded release goes on to {held}; nothing was changed")
    if kind.check:
        for table in kind.tables:  # new rows have no statistics yet, and a check that joins them would get a very slow plan
            conn.execute(sql.SQL("ANALYZE fact.{}").format(sql.Identifier(table)))
        report(f"{product} {year}: checking the totals")
        kind.check(conn, year)
    return {"product": product, "year": year, "files": len(sources), "rows": counts, "repeated_rows_left_out": keys.repeats, "repeats_that_differ": keys.other_names[:20], "every_value_matches_source": True}


def _load_bulk(conn: Connection[Any], product: str, year: int, sources: list[Source], old: list[int], report: Callable[[str], None]) -> dict[str, Any]:
    """The same for a product that loads and proves its one yearly file itself."""
    kind = STATISTICS[product]
    assert kind.bulk is not None
    if len(sources) != 1:
        raise IncompleteCoverageError(f"{product} {year}: {len(sources)} files, expected one")
    source = sources[0]
    report(f"{product} {year}: {source.member.name}")
    conn.execute("DELETE FROM fact.statistics_file WHERE file_no = ANY(%s)", (old,))
    made = conn.execute(
        "INSERT INTO fact.statistics_file (product, release_year, source_artifact_id, member, row_count) VALUES (%s, %s, %s, %s, 0) RETURNING file_no",
        (product, year, source.artifact_id, source.member.name)).fetchone()
    assert made is not None
    counts = kind.bulk(conn, source.member, year, made["file_no"])
    conn.execute("UPDATE fact.statistics_file SET row_count = %s WHERE file_no = %s", (sum(counts.values()), made["file_no"]))
    if kind.check:
        kind.check(conn, year)
    return {"product": product, "year": year, "files": 1, "rows": counts, "every_value_matches_source": True}


def _batches(member: Member, year: int, read: Callable[[Member, int], Iterator[tuple[int, Row]]], size: int = 20_000) -> Iterator[tuple[str, list[tuple[int, tuple[Any, ...]]]]]:
    """Rows of one file grouped by table, so that each COPY serves one table."""
    waiting: dict[str, list[tuple[int, tuple[Any, ...]]]] = {}
    for line, (table, values) in read(member, year):
        batch = waiting.setdefault(table, [])
        batch.append((line, values))
        if len(batch) == size:
            yield table, waiting.pop(table)
    yield from waiting.items()


def published_members(path: Path, name: str) -> list[Member]:
    """What a kept file holds, under the names the publisher gave: the members of a ZIP archive, else the file itself."""
    return members(path) if path.suffix == ".zip" else [Member(path, name, path.stat().st_size)]


class NationalStatisticsConnector(BaseConnector):
    """Load one release of one product. Fetches the files when none are held, or with ``refresh`` when the publisher has newer ones."""

    def __init__(self, product: str, year: int, *, reload: bool = False, refresh: bool = False, fetch: Callable[[str, int], None] | None = None, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        catalog = products()
        if product not in STATISTICS:
            raise ValueError(f"unknown product {product}; choose from {', '.join(STATISTICS)}")
        if year not in catalog[product].years:
            raise ValueError(f"{product} has no {year} release; published: {catalog[product].years[0]}-{catalog[product].years[-1]}")
        self.source_id = catalog[product].dataset
        self.product, self.year, self.reload, self.refresh = product, year, reload, refresh
        self._report = report or (lambda text: None)
        self._fetch = fetch or (lambda name, when: run_connector(CensusFilesConnector(catalog[name], when, report=self._report, refresh=refresh)) and None)
        self.sources: list[Source] = []
        self._incomplete: IncompleteCoverageError | None = None

    def run_parameters(self) -> dict[str, Any]:
        return {"product": self.product, "year": self.year, "step": "load"}

    def _held(self) -> list[Source]:
        wanted = STATISTICS[self.product].wanted
        found, names = [], []
        for key, row in sorted(current_artifacts(self.source_id).items()):
            note = row["metadata"] or {}
            if note.get("product") == self.product and note.get("year") == self.year:
                names.append(key.rsplit("/", 1)[-1])
                found += [Source(row["artifact_id"], member) for member in published_members(Path(row["local_path"]), names[-1]) if wanted(member.name)]
        self._incomplete = None
        if found and not STATISTICS[self.product].national_file:
            try:
                for folder in products()[self.product].folders_for(self.year):
                    require_whole_country(names, folder, f"{self.product} {self.year}")
            except IncompleteCoverageError as exc:
                self._incomplete = exc
        return found

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        self.sources = [] if self.refresh else self._held()
        if not self.sources or self._incomplete:
            self._fetch(self.product, self.year)
            self.sources = self._held()
        if not self.sources:
            raise RuntimeError(f"no {self.product} files for {self.year} are held; run `research-db download-census {self.product} --year {self.year}`")
        if self._incomplete:
            raise self._incomplete
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        with connect() as conn:
            loaded = {(row["source_artifact_id"], row["member"]) for row in conn.execute(
                "SELECT source_artifact_id, member FROM fact.statistics_file WHERE product = %s AND release_year = %s", (self.product, self.year)).fetchall()}
            complete = loaded == {(source.artifact_id, source.member.name) for source in self.sources}
            if complete and STATISTICS[self.product].bulk:
                # Compressed rows are not in the backup, so a restored database lists the file but does not hold its rows.
                [table] = STATISTICS[self.product].tables
                complete = conn.execute(sql.SQL("SELECT 1 FROM fact.{} WHERE year = %s LIMIT 1").format(sql.Identifier(table)), (self.year,)).fetchone() is not None
            if complete and not self.reload:
                self.result = {"product": self.product, "year": self.year, "already_loaded": True}
                return ctx
            newest = conn.execute("SELECT max(release_year) AS year FROM fact.statistics_file WHERE product = %s", (self.product,)).fetchone()
            if STATISTICS[self.product].whole_history and newest and (newest["year"] or 0) > self.year:
                raise ValueError(f"{self.product}: the {newest['year']} release is loaded and holds the whole history; {self.year} is older")
            held = {(source.artifact_id, source.member.name) for source in self.sources}
            kept = loaded & held if STATISTICS[self.product].file_by_file and not self.reload else set()
            changed = [source for source in self.sources if (source.artifact_id, source.member.name) not in kept]
            self.result = load(conn, self.product, self.year, changed, self._report, kept)
            conn.commit()
            for table in STATISTICS[self.product].tables:
                conn.execute(sql.SQL("ANALYZE fact.{}").format(sql.Identifier(table)))
            conn.commit()
        run.record_count = sum(self.result["rows"].values())
        return ctx
