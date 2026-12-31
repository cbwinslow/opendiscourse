"""Reader for the detailed race, ethnicity and tribe counts of the 2020 census: the files Detailed DHC-A (people) and DHC-B (homes).

Three kinds of file become three tables: the publisher's list of groups, the API's list of what each line of a table means, and the
ten files of counts. Census prints a sex-by-age line as a sex and two ages, the other tables as a line number; both become the line
number of the API. An area appears in the tables that its group is large enough for, so a line that is not there was not published;
it is not a zero.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Iterator
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .census_files import IncompleteCoverageError

Row = tuple[str, tuple[Any, ...]]

COUNTS, GROUPS, LINES = "population_group_count", "population_group", "population_group_line"
#: Lower ends of the age classes of each sex-by-age table; a class ends one year before the next one, the last at 115.
AGES = {
    "T02001": (0, 18, 45, 65),
    "T02002": (0, 5, 18, 25, 35, 45, 55, 65, 75),
    "T02003": (0, 5, 10, 15, 18, 20, 21, 22, 25, 30, 35, 40, 45, 50, 55, 60, 62, 65, 67, 70, 75, 80, 85),
}
OLDEST = 115
#: Lines of every table. The sex-by-age tables have a total, and for each sex a sum and its age classes.
TABLE_LINES = {"T01001": 1, "T03001": 1, "T03002": 3, "T03003": 7, "T03004": 9, "T04001": 1, "T04002": 4} | {
    table: 1 + 2 * (1 + len(ages)) for table, ages in AGES.items()}
PLACE = ["REGION_TYPE", "REGION_ID", "GEOID", "ST", "ITERID"]
#: What Census prints in place of a count it withholds, always with the annotation X.
WITHHELD = "-888888888"
_SEXES = {"Male": 1, "Female": 2}


def group_file(name: str) -> bool:
    """The ten files of counts, the list of groups and the two lists of lines; the documentation is kept but not read."""
    base = name.rsplit("/", 1)[-1]
    return re.fullmatch(r"ddhc[ab]_t\d{5}\.csv|ddhc[ab]-variables\.json|2020-census-hispanic-origin-and-race-iterations-list\.xlsx", base) is not None


def _age_lines(table: str) -> dict[tuple[str, str, str], int]:
    """The line of each printed (sex, first age, last age)."""
    lines = {("", "", ""): 1}
    for sex in (1, 2):
        lines[str(sex), "*", "*"] = len(lines) + 1
        for first, following in zip(AGES[table], [*AGES[table][1:], OLDEST + 1], strict=True):
            lines[str(sex), str(first), str(following - 1)] = len(lines) + 1
    return lines


def read_groups(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    """Any wanted file of the release, by its name."""
    base = member.name.rsplit("/", 1)[-1]
    if base.endswith(".xlsx"):
        yield from _group_list(member, year)
    elif base.endswith(".json"):
        yield from _line_list(member, year)
    else:
        yield from _counts(member, base.split("_")[1][:-4].upper(), year)


def _group_list(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    """Groups under the heading they are printed below. ``*`` marks a regional group, which has wider margins of error; a digit is a footnote."""
    from openpyxl import load_workbook

    book = load_workbook(member.archive, read_only=True, data_only=True)  # a workbook is itself a ZIP archive, so ``open`` would look inside it
    heading = None
    for line, cells in enumerate(book.worksheets[0].iter_rows(values_only=True), start=1):
        code, name, races = (str(cell).strip() if cell is not None else "" for cell in cells[:3])
        if code == "Iteration Number" or not (code or races):  # a header, printed twice, or a note at the end
            continue
        where = f"{member.name} line {line}"
        if not code:
            heading = name
            continue
        found = re.fullmatch(r"([^*]*?)(\*?)([12]?)", name)
        if not re.fullmatch(r"\d{4}", code) or found is None or not found[1] or not races or heading is None:
            raise DamagedFileError(f"{where}: not a group with a number, a name and its race codes")
        yield line, (GROUPS, (year, code, found[1].strip(), heading, races, bool(found[2])))


def _line_list(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    """What each line of a table counts, in the words of Census's API."""
    with member.open() as raw:
        variables = json.load(raw)["variables"]
    for position, (name, item) in enumerate(sorted(variables.items()), start=1):
        found = re.fullmatch(r"(T\d{5})_(\d{3})N\s*", name)
        if found is None:
            continue
        table, line_no = found[1], int(found[2])
        parts = [part.rstrip(":").strip() for part in item["label"].split("!!") if part.strip()]
        sex = first = last = None
        if table in AGES:
            if len(parts) > 1:
                sex = _SEXES.get(parts[1])
            if len(parts) > 2:
                first, last = _ages(parts[2], f"{member.name} {name}")
            printed = ("" if sex is None else str(sex), *(("", "") if sex is None else ("*", "*") if first is None else (str(first), str(last))))
            if _age_lines(table).get(printed) != line_no:
                raise DamagedFileError(f"{member.name}: {name.strip()} is {item['label']!r}, not the line this loader expects")
        yield position, (LINES, (year, table, line_no, item["concept"].strip(), " / ".join(parts), sex, first, last))


def _ages(text: str, where: str) -> tuple[int, int]:
    numbers = [int(number) for number in re.findall(r"\d+", text)]
    if text.startswith("Under ") and len(numbers) == 1:
        return 0, numbers[0] - 1
    if text.endswith(" and over") and len(numbers) == 1:
        return numbers[0], OLDEST
    if len(numbers) in (1, 2):
        return numbers[0], numbers[-1]
    raise DamagedFileError(f"{where}: {text!r} is not an age")


def _counts(member: Member, table: str, year: int) -> Iterator[tuple[int, Row]]:
    """One line of a table for one group in one area. A withheld count is NULL."""
    if table not in TABLE_LINES:
        raise DamagedFileError(f"{member.name}: unknown table {table}")
    keys = ["AGE_START", "AGE_END", "SEX"] if table in AGES else [] if table == "T01001" else ["LINENO"]
    lines = _age_lines(table) if table in AGES else {}
    with member.open() as raw:
        rows = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""), strict=True)
        header = next(rows, [])
        if header != [*PLACE, *keys, "COUNT", "ANN"]:
            raise DamagedFileError(f"{member.name}: unexpected columns {header}")
        for line, cells in enumerate(rows, start=2):
            where = f"{member.name} line {line}"
            if len(cells) != len(header):
                raise DamagedFileError(f"{where}: {len(cells)} cells, expected {len(header)}")
            geoid, group, count, note = cells[2], cells[4], cells[-2], cells[-1]
            if table in AGES:
                line_no = lines.get((cells[7], cells[5], cells[6]), 0)
            else:
                line_no = int(cells[5]) if keys and cells[5].isdecimal() else 0 if keys else 1
            if not 1 <= line_no <= TABLE_LINES[table]:
                raise DamagedFileError(f"{where}: no line of {table} is {cells[5:-2]}")
            if (count == WITHHELD) != (note == "X") or (note != "X" and (note or not count.isdecimal())):
                raise DamagedFileError(f"{where}: count {count!r} with annotation {note!r}")
            if not re.fullmatch(r"\d{4}", group) or "US" not in geoid:
                raise DamagedFileError(f"{where}: group {group!r} in area {geoid!r}")
            yield line, (COUNTS, (year, table, group, line_no, geoid, None if note else int(count)))


def check_groups(conn: Connection[Any], year: int) -> None:
    """All ten tables with all their lines, and a name for every group."""
    expected = {table: list(range(1, lines + 1)) for table, lines in TABLE_LINES.items()}
    held = {row["table_id"]: row["lines"] for row in conn.execute(
        "SELECT table_id, array_agg(DISTINCT line_no ORDER BY line_no) AS lines FROM fact.population_group_count WHERE census_year = %s GROUP BY 1", (year,)).fetchall()}
    described = {row["table_id"]: row["lines"] for row in conn.execute(
        "SELECT table_id, array_agg(line_no ORDER BY line_no) AS lines FROM fact.population_group_line WHERE census_year = %s GROUP BY 1", (year,)).fetchall()}
    for what, found in (("counts", held), ("descriptions", described)):
        if found != expected:
            wrong = sorted(table for table in expected.keys() | found.keys() if found.get(table) != expected.get(table))
            raise IncompleteCoverageError(f"population groups {year}: {what} missing or too many in {', '.join(wrong)}")
    unnamed = [row["group_code"] for row in conn.execute(
        """SELECT DISTINCT group_code FROM fact.population_group_count c WHERE census_year = %s
        AND NOT EXISTS (SELECT 1 FROM fact.population_group g WHERE g.census_year = c.census_year AND g.group_code = c.group_code) ORDER BY 1 LIMIT 10""", (year,)).fetchall()]
    if unnamed:
        raise IncompleteCoverageError(f"population groups {year}: no name for {', '.join(unnamed)}")
