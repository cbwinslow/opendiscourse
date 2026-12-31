"""Reader for Medicaid's new adult group (section 2001 of Public Law 111-148): people by state and month, spending by state and quarter.

CMS prints one row per state and one for the nation. The national row goes into a table of its own, so that a sum over states is right.
A blank, ``N/A`` and 0 are three different things: not reported, not applicable because the state has not expanded, and none. Blank and
``N/A`` are stored without a number, and ``not_applicable`` names the columns that print ``N/A``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member, csv_rows
from .census_files import IncompleteCoverageError

Row = tuple[str, tuple[Any, ...]]

ENROLLMENT, SPENDING = "medicaid_new_adult_enrollment", "medicaid_new_adult_spending"
#: The nation's row of each table.
NATION = {ENROLLMENT: f"{ENROLLMENT}_nation", SPENDING: f"{SPENDING}_nation"}
_PEOPLE = {
    "Total Medicaid Enrollees": "medicaid", "Total VIII Group Enrollees": "new_adults",
    "Total VIII Group Newly Eligible Enrollees": "newly_eligible", "Total VIII Group Not Newly Eligible Enrollees": "not_newly_eligible",
}
_GROUPS = {
    "All Medical Assistance": "medicaid", "VIII Group": "new_adults", "VIII Group Newly Eligible": "newly_eligible",
    "VIII Group Not Newly Eligible": "not_newly_eligible",
}
_DOLLARS = {f"Total {printed} {group} Expenditures": f"{name}_{part}" for group, name in _GROUPS.items()
            for printed, part in (("Computable", "total"), ("Federal Share", "federal"))}
PEOPLE_COLUMNS, DOLLAR_COLUMNS = tuple(_PEOPLE.values()), tuple(_DOLLARS.values())
_STATES = (
    "01 Alabama,02 Alaska,04 Arizona,05 Arkansas,06 California,08 Colorado,09 Connecticut,10 Delaware,11 District of Columbia,12 Florida,13 Georgia,"
    "15 Hawaii,16 Idaho,17 Illinois,18 Indiana,19 Iowa,20 Kansas,21 Kentucky,22 Louisiana,23 Maine,24 Maryland,25 Massachusetts,26 Michigan,27 Minnesota,"
    "28 Mississippi,29 Missouri,30 Montana,31 Nebraska,32 Nevada,33 New Hampshire,34 New Jersey,35 New Mexico,36 New York,37 North Carolina,38 North Dakota,"
    "39 Ohio,40 Oklahoma,41 Oregon,42 Pennsylvania,44 Rhode Island,45 South Carolina,46 South Dakota,47 Tennessee,48 Texas,49 Utah,50 Vermont,51 Virginia,"
    "53 Washington,54 West Virginia,55 Wisconsin,56 Wyoming,60 American Samoa,66 Guam,69 N. Mariana Islands,72 Puerto Rico,78 Virgin Islands"
)
#: Printed name in lower case to state code. CMS also writes "Dist. Of Col." and "Amer. Samoa".
STATE_CODES = {name.lower(): code for code, name in (entry.split(" ", 1) for entry in _STATES.split(","))} | {"dist. of col.": "11", "amer. samoa": "60"}
AREAS = frozenset(STATE_CODES.values())


def adult_file(name: str) -> bool:
    return name in ("enrollment.csv", "spending.csv")


def _figure(text: str, where: str) -> int | None:
    """A whole number as CMS prints it: ``9``, ``9,999``, ``9.0``, or ``(9,999)`` for a negative amount."""
    text = text.strip()
    if text in ("", "N/A"):
        return None
    found = re.fullmatch(r"(-?)(\d+|\d{1,3}(?:,\d{3})+)(?:\.0+)?|\((\d+|\d{1,3}(?:,\d{3})+)\)", text)
    if not found:
        raise DamagedFileError(f"{where}: {text!r} is not a whole number")
    if found[3]:
        return -int(found[3].replace(",", ""))
    return int(found[1] + found[2].replace(",", ""))


def _updated(row: dict[str, str], where: str) -> tuple[int, int]:
    """Year and month of the last correction. Some rows print the two in each other's column."""
    year, month = int(row["Updated Year"]), int(row["Updated Month"])
    if year <= 12:
        year, month = month, year
    if not (2014 <= year <= 2100 and 1 <= month <= 12):
        raise DamagedFileError(f"{where}: updated in year {row['Updated Year']}, month {row['Updated Month']}")
    return year, month


def _quarter_end(text: str, where: str) -> date:
    month, day, year = (int(part) for part in text.strip().split("/"))
    if (month, day) not in ((3, 31), (6, 30), (9, 30), (12, 31)):
        raise DamagedFileError(f"{where}: {text!r} is not the end of a quarter")
    return date(year, month, day)


def read_adults(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    """Either file, by its name. A new or missing column stops the load."""
    people = member.name.rsplit("/", 1)[-1] == "enrollment.csv"
    table, columns = (ENROLLMENT, _PEOPLE) if people else (SPENDING, _DOLLARS)
    period = ("Enrollment Year", "Enrollment Month") if people else ("Quarter End Date",)
    expected = {"State", *columns, *period, "Updated Year", "Updated Month", "Notes"}
    for line, printed in enumerate(csv_rows(member), start=2):
        row = {name.strip(' "'): value for name, value in printed.items()}
        where = f"{member.name} line {line}"
        if line == 2 and set(row) != expected:
            raise DamagedFileError(f"{member.name}: unexpected columns {sorted(set(row) ^ expected)}")
        name = " ".join(row["State"].split())
        when = date(int(row[period[0]]), int(row[period[1]]), 1) if people else _quarter_end(row[period[0]], where)
        absent = tuple(stored for title, stored in columns.items() if row[title].strip() == "N/A")
        values = (*(_figure(row[title], where) for title in columns), absent or None, *_updated(row, where), row["Notes"].strip() or None)
        if name in ("Totals", "National Totals"):
            yield line, (NATION[table], (when, *values))
            continue
        code = STATE_CODES.get(name.rstrip("* ").lower())
        if code is None:
            raise DamagedFileError(f"{where}: unknown state {name!r}")
        yield line, (table, (code, when, name, *values))


def check_adults(conn: Connection[Any], year: int) -> None:
    """Every month since January 2014 and every quarter must list all 56 states and areas."""
    for table, column, step in ((ENROLLMENT, "month", "1 month"), (SPENDING, "quarter_end", "3 months")):
        rows = conn.execute(
            f"SELECT p.period::date AS period, count(DISTINCT t.state_fips) AS n FROM (SELECT max({column}) AS last FROM fact.{table}) s "
            f"CROSS JOIN LATERAL generate_series(date '2014-01-01', date_trunc('month', s.last), interval '{step}') p(period) "
            f"LEFT JOIN fact.{table} t ON t.{column} >= p.period AND t.{column} < p.period + interval '{step}' GROUP BY 1 HAVING count(DISTINCT t.state_fips) <> %s ORDER BY 1",
            (len(AREAS),)).fetchall()
        held = conn.execute(f"SELECT EXISTS (SELECT 1 FROM fact.{table}) AS any, EXISTS (SELECT 1 FROM fact.{NATION[table]}) AS nation").fetchone()
        if not held or not held["any"] or not held["nation"]:
            raise IncompleteCoverageError(f"{table}: the states or the national rows are missing")
        if rows:
            raise IncompleteCoverageError(f"{table}: {len(rows)} periods without all {len(AREAS)} states and areas, the first is {rows[0]['period']} with {rows[0]['n']}")
