"""Reader for IRS income by county: every figure from tax returns, by county, size of income and tax year.

1989-2009 are one workbook per state with six figures for a county. Since 2010 one national CSV per year has up to 163 figures for
each class of adjusted gross income, and another the totals. ``inventory/irs_county_income_columns.csv`` lists the figures under the
publisher's own names, with their meaning and years, taken from the documentation guide of each year.
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from functools import cache
from pathlib import Path
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .census_files import STATE_FIPS, IncompleteCoverageError

Row = tuple[str, tuple[Any, ...]]

TABLE = "county_income"
COLUMNS_FILE = Path(__file__).resolve().parents[3] / "inventory" / "irs_county_income_columns.csv"
KEYS = ("statefips", "state", "countyfips", "countyname", "agi_stub")
#: Lower and upper bound in dollars of each class of adjusted gross income; class 0 is every return.
CLASSES_2010 = {0: (None, None), 1: (None, 1), 2: (1, 25_000), 3: (25_000, 50_000), 4: (50_000, 75_000), 5: (75_000, 100_000), 6: (100_000, 200_000), 7: (200_000, None)}
CLASSES_2012 = {0: (None, None), 1: (None, 1), 2: (1, 10_000), 3: (10_000, 25_000), 4: (25_000, 50_000), 5: (50_000, 75_000), 6: (75_000, 100_000), 7: (100_000, 200_000), 8: (200_000, None)}
#: A word of each heading in the old workbooks, and the figure below it. Their interest includes tax-exempt interest, unlike ``a00300``.
HEADINGS = {"RETURNS": "n1", "EXEMPTIONS": "n2", "GROSS INCOME": "a00100", "SALARIES": "a00200", "DIVIDENDS": "a00600", "INTEREST": "interest_all", "GROSS RENTS": "gross_rents"}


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


def income_file(name: str) -> bool:
    """The state workbooks through 2009 and the national CSV files after; the other copies of 1989 and 2010 repeat them."""
    base = name.rsplit("/", 1)[-1].lower()
    return re.fullmatch(r"(1\d|2\d)(in)?cyall(no)?agi\.csv", base) is not None or (base.endswith(".xls") and re.match(r"10incy", base) is None)


def _number(value: Any, where: str) -> Decimal | None:
    """A figure exactly as published; an empty cell stays empty."""
    text = str(value).replace(",", "").strip()
    if not text:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise DamagedFileError(f"{where}: {text!r} is not a number") from None
    if not number.is_finite():
        raise DamagedFileError(f"{where}: {text!r} is not a number")
    return number.to_integral_value() if number == number.to_integral_value() else number.normalize()


def _code(value: Any) -> int | None:
    """A state or county number from a cell; ``None`` when the cell is empty or holds words."""
    text = str(value).strip()
    return int(float(text)) if re.fullmatch(r"\d{1,3}(\.0)?", text) else None


def _row(year: int, state: int, county: int, income_class: int, postal: str | None, name: str | None, figures: dict[str, Decimal | None]) -> Row:
    classes = CLASSES_2010 if year < 2012 else CLASSES_2012
    return TABLE, (year, f"{state:02d}", f"{county:03d}", income_class, *classes[income_class], postal, name, *(figures.get(column) for column in columns()))


def _headings(sheet: Any, first: int, name: str) -> dict[str, int]:
    """Column of each figure, from the words printed above the first line of figures."""
    places: dict[str, int] = {}
    for column in range(sheet.ncols):
        text = " ".join(str(sheet.cell_value(row, column)).upper() for row in range(4, first))
        for word, figure in HEADINGS.items():
            if word in text and not (word == "RETURNS" and "NUMBER" not in text):
                if figure in places:
                    raise DamagedFileError(f"{name}: two columns headed {word}")
                places[figure] = column
    if missing := set(HEADINGS.values()) - {"gross_rents"} - set(places):
        raise DamagedFileError(f"{name}: no column for {sorted(missing)}")
    return places


def _figure(value: Any, where: str) -> Decimal | None:
    """A figure of the old workbooks: ``-1`` and ``d`` mean withheld. Two state totals of 2001 have a word instead of a figure."""
    if str(value).strip() in ("d", "RECEIVED *", "TOTAL"):  # Kentucky's interest and Massachusetts' returns
        return None
    return None if (number := _number(value, where)) == -1 else number


def _workbook(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    """One state: its total and its counties. A withheld figure was added to a neighbouring county by the publisher."""
    import xlrd

    with member.open() as raw:
        sheet = next((sheet for sheet in xlrd.open_workbook(file_contents=raw.read()).sheets() if sheet.nrows), None)
    lines = [] if sheet is None else [(number + 1, sheet.row_values(number)) for number in range(sheet.nrows)]
    figures_of = {number: sum(isinstance(value, float) for value in values) for number, values in lines}
    numbered = [number for number, values in lines if values[-6:] == [-1.0, -2.0, -3.0, -4.0, -5.0, -6.0]]  # column numbers of 2008 and 2009
    first = next((number for number, count in figures_of.items() if count >= 5 and number not in numbered), None)
    if sheet is None or first is None:
        raise DamagedFileError(f"{member.name}: no figures found")
    places = _headings(sheet, first - 1, member.name)
    left = min(places.values())
    found: list[tuple[int, int, int, str | None, dict[str, Decimal | None]]] = []
    unnamed: list[tuple[int, dict[str, Decimal | None]]] = []
    for number, values in lines[first - 1 :]:
        codes = [_code(value) for value in values[:left]]
        numbers = [code for code in codes if code is not None]
        words = [str(value) for value, code in zip(values[:left], codes, strict=True) if code is None and str(value).strip()]
        where = f"{member.name} line {number}"
        if len(numbers) != 2 and figures_of[number] == 0:
            continue  # notes and empty lines
        if len(numbers) not in (0, 2) or len(words) > 1:
            raise DamagedFileError(f"{where}: expected a state, a county and a name, found {values[:left]}")
        cells = {figure: values[column] for figure, column in places.items()}
        if spilled := re.fullmatch(r"([A-Za-z]+) {3,}(\d+)", str(cells["n1"])):  # the end of a long name in front of the first figure (Alaska, 2007)
            words, cells["n1"] = [words[0] + spilled[1]], spilled[2]
        figures = {figure: _figure(cell, where) for figure, cell in cells.items()}
        if year == 1989 and figures["n1"] == 1:  # four counties are printed with 1 return and no income: withheld
            figures = dict.fromkeys(figures)
        if numbers:
            found.append((number, *numbers, words[0].strip() if words else None, figures))
        else:
            unnamed.append((number, figures))
    if not found:
        raise DamagedFileError(f"{member.name}: no county found")
    [(state, count)] = Counter(line[1] for line in found).most_common(1)
    if len(found) - count > 1:
        raise DamagedFileError(f"{member.name}: counties of several states")  # one is known: a Georgia county in Missouri's 2003 file
    for number, figures in unnamed:
        if number == first:
            found.insert(0, (number, state, 0, None, figures))  # the state's own line has no codes in 1990
        elif any(value != sum(line[4][figure] or 0 for line in found) for figure, value in figures.items()):
            raise DamagedFileError(f"{member.name} line {number}: figures without a county")  # South Dakota 1991 ends with a sum of all lines
    for number, printed, county, name, figures in found:
        yield number, _row(year, 6 if (year, printed) == (1989, 90) else printed, county, 0, None, name, figures)  # California is printed as 90 in 1989


def _national(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    with member.open() as raw:
        lines = csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""))
        header = [value.strip().lower().removeprefix("ï»¿") for value in next(lines)]
        expected = {name for name, (_, years) in columns().items() if year in years}
        if tuple(header[:5]) != KEYS or set(header[5:]) != expected or len(header) != len(expected) + 5:
            raise DamagedFileError(f"{member.name}: columns differ from the list for {year}: {sorted(set(header[5:]) ^ expected)[:8]}")
        for values in lines:
            if not values:
                continue
            where = f"{member.name} line {lines.line_num}"
            state, county, income_class = (_code(values[index]) for index in (0, 2, 4)) if len(values) == len(header) else (None, None, None)
            if state is None or county is None or income_class not in (CLASSES_2010 if year < 2012 else CLASSES_2012):
                raise DamagedFileError(f"{where}: unexpected codes or number of values")
            figures = {name: _number(value, where) for name, value in zip(header[5:], values[5:], strict=True)}
            yield lines.line_num, _row(year, state, county, income_class, values[1].strip(), values[3].strip(), figures)


def read_income(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    """Rows of ``fact.county_income`` from one published file."""
    yield from (_national if member.name.lower().endswith(".csv") else _workbook)(member, year)


def check_income(conn: Connection[Any], year: int) -> None:
    """Every state has its own line and counties, and since 2010 the income classes add up to the total number of returns."""
    for kind, condition in (("state totals", "= '000'"), ("counties", "<> '000'")):
        found = {row["state_fips"] for row in conn.execute(
            f"SELECT DISTINCT state_fips FROM fact.{TABLE} WHERE year = %s AND agi_class = 0 AND a00100 IS NOT NULL AND county_fips {condition}", (year,)).fetchall()}
        if missing := sorted(STATE_FIPS - found):
            raise IncompleteCoverageError(f"county income {year}, {kind}: {len(missing)} states missing: {', '.join(missing)}")
    if year >= 2010:
        wrong = conn.execute(
            f"""SELECT state_fips || county_fips AS area FROM fact.{TABLE} WHERE year = %s GROUP BY 1
            HAVING abs(coalesce(sum(n1) FILTER (WHERE agi_class > 0), 0) - coalesce(sum(n1) FILTER (WHERE agi_class = 0), 0)) > 0.01 ORDER BY 1""", (year,)).fetchall()
        if wrong:
            raise DamagedFileError(f"county income {year}: classes do not add up to the total in {len(wrong)} areas, first {wrong[0]['area']}")
