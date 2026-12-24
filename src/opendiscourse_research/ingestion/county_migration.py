"""County-to-county migration from tax returns (IRS Statistics of Income): who moved where, 1990-1991 to 2023-2024.

A return counts as moved when its address changed between two filing years; ``year`` is the second one. The IRS printed the same
table in four forms: text reports (1990-1992), one workbook per state (1992-2004), national text files (2004-2011) and national
CSV files (2011 on). The codes of the other place are kept as printed. They name a county, or a group such as a total or "other
flows", and the groups differ before 1995.
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from collections.abc import Iterator
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .census_files import STATE_FIPS, IncompleteCoverageError

TABLE = "county_migration"
_FLOW = r"(\d{2}) (\d{3})\s+(.*?)\s+(\w\w)\s+"
_COUNT, _SHARE = r"(-?\d+|d)", r"(?:(?<=\s)\d+[.]\d\d|(?<=\s)[.]\d\d|-[\d.]+|(?<=\s)d|[*]+)"
_PRINTED = {
    "total": re.compile(rf"^{_FLOW}{_COUNT}\s+{_COUNT}\s*$"),
    "flow": re.compile(rf"^\s+{_FLOW}{_COUNT}\s*{_SHARE}\s+{_COUNT}\s*{_SHARE}\s*$"),
    "stayed": re.compile(rf"^\s+\d{{2}} \d{{3}}\s+(County Non-Migrants)\s+{_COUNT}\s+{_COUNT}\s*$"),
    "group": re.compile(rf"^\s+([A-Z][\w:,. ]*?)\s+{_COUNT}\s*{_SHARE}\s+{_COUNT}\s*{_SHARE}\s*$"),
}
#: The text reports print groups without a code. These are the codes the 1992-1995 workbooks give the same groups.
_GROUPS = {"Same State": "010", "Region 1: Northeast": "011", "Region 2: Midwest": "012", "Region 3: South": "013", "Region 4: West": "014",
           "Foreign": "015", "Same Region, Diff. State": "021", "Different Region": "022", "All Migration Flows": "030"}
_NATIONAL = re.compile(r"^(\d{2}) (\d{3}) (\d{2}) (\d{3}) (.{2}) (.*?)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)(?:\s+(-?\d+))?\s*$")
#: One name of 2004 ends in a zero where the others have the letter o.
_DIRECTION = re.compile(r"(?:county(in|out)|c([io])\d{4}us|\d{3,4}[a-z]{2}([io0])r?\.)", re.IGNORECASE)

def migration_file(name: str) -> bool:
    """The archives of 2004-2011 repeat the national text file as workbooks and CSV; only the text file is read."""
    base = name.rsplit("/", 1)[-1].lower()
    return base.endswith(".dat") or ("CountyMigration/" in name and base.endswith((".xls", ".txt"))) or base.startswith(("countyinflow", "countyoutflow"))\
        and base.endswith(".csv") and int(re.sub(r"\D", "", base)[:2] or 0) >= 11


def _direction(name: str) -> str:
    found = _DIRECTION.search(name.rsplit("/", 1)[-1])
    if not found:
        raise DamagedFileError(f"{name}: the name does not say inflow or outflow")
    return "in" if next(filter(None, found.groups())).lower().startswith("i") else "out"


def _amount(value: Any, where: str) -> int | None:
    """A printed count or amount; ``d`` marks a withheld one and ``r`` a revised one."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    text = re.sub(r"^r\s+", "", str(value).strip())
    if text == "d":
        return None
    if not re.fullmatch(r"-?\d+(\.0+)?", text):
        raise DamagedFileError(f"{where}: {value!r} is not a whole number")
    return int(text.split(".")[0])


def _code(value: Any, width: int) -> str:
    text = str(int(value)) if isinstance(value, float) and value.is_integer() else str(value).strip()
    return text.zfill(width) if text else ""


def _row(year: int, direction: str, codes: list[str], postal: Any, name: Any, amounts: list[Any], where: str) -> tuple[str, tuple[Any, ...]]:
    returns, people, income, median = (None if value is None else _amount(value, where) for value in [*amounts, None, None][:4])
    name = " ".join(str(name).split())
    withheld = returns is None or returns == -1
    if withheld and any(value not in (None, -1) for value in (people, income, median)):
        raise DamagedFileError(f"{where}: the number of returns is withheld but other figures are not")
    if withheld:
        returns = people = income = median = None
    if name.startswith("Total Mig"):  # a state's own total; the 2004 inflow file of Illinois prints one with a county's code
        codes[1] = "000"
    return TABLE, (year, direction, *codes, 1, withheld, str(postal).strip().upper(), name, returns, people, income, None if median == -1 else median)


def _printed(member: Member, year: int, direction: str) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    """The text reports: a county's total, then where its movers came from or went to, which must add up to that total."""
    place: list[str] = []
    rest = (0, 0)
    label = ""
    unknown = False

    def finish() -> None:
        if place and not unknown and rest != (0, 0):
            raise DamagedFileError(f"{member.name}: the flows of {label} differ from its total by {rest}")

    with member.open() as raw:
        for line, text in enumerate(io.TextIOWrapper(raw, encoding="latin-1"), start=1):
            text, where = text.rstrip("\r\n\x1a"), f"{member.name} line {line}"
            if not text.strip():
                continue
            kind, found = next(((kind, found) for kind, pattern in _PRINTED.items() if (found := pattern.match(text))), ("", None))
            if found is None:
                raise DamagedFileError(f"{where}: not a line of the report: {text[:60]!r}")
            values = list(found.groups())
            amounts = values[-2:]
            counted = tuple(None if (count := _amount(value, where)) == -1 else count for value in amounts)
            if kind == "total":
                finish()
                place, label, unknown = values[:2], values[2], None in counted
                rest = (counted[0] or 0, counted[1] or 0)
                yield line, _row(year, direction, [*place, "00", "001"], values[3], values[2], amounts, where)
                continue
            if not place:
                raise DamagedFileError(f"{where}: a flow before the first county")
            if kind == "stayed":
                yield line, _row(year, direction, [*place, "63", "050"], "XX", values[0], amounts, where)
                continue
            unknown = unknown or None in counted
            rest = (rest[0] - (counted[0] or 0), rest[1] - (counted[1] or 0))
            if kind == "flow":
                yield line, _row(year, direction, [*place, *values[:2]], values[3], values[2], amounts, where)
                continue
            group = " ".join(values[0].split())
            if group not in _GROUPS:
                raise DamagedFileError(f"{where}: unknown group {group!r}")
            yield line, _row(year, direction, [*place, "63", _GROUPS[group]], "XX", group, amounts, where)
    finish()
    if not place:
        raise DamagedFileError(f"{member.name}: no county found")


def _workbook(member: Member, year: int, direction: str) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    """One state, or the nation. A few lines of 1994 and 2002 print a wrong or empty code for the state itself; they get the file's.
    Alabama's file of 1997 starts with the national totals, state 00, which stay national."""
    import xlrd

    with member.open() as raw:
        book = xlrd.open_workbook(file_contents=raw.read())
    lines: list[tuple[int, list[str], list[Any]]] = []
    line = 0
    for sheet in book.sheets():
        median = any("Median" in str(value) for row in range(min(8, sheet.nrows)) for value in sheet.row_values(row)[9:10])
        for number in range(sheet.nrows):
            line += 1
            values = sheet.row_values(number)
            codes = [_code(value, width) for value, width in zip(values[:4], (2, 3, 2, 3), strict=False)]
            if len(codes) == 4 and all(re.fullmatch(r"\d{2,3}", code) for code in codes[1:]):
                lines.append((line, codes, [*values[4:6], *values[6 : 10 if median else 9]]))
            elif any(isinstance(value, float) for value in values[6:9]):
                raise DamagedFileError(f"{member.name} line {line}: figures without the codes of two places")
    if not lines:
        raise DamagedFileError(f"{member.name}: no migration flow found")
    states = Counter(codes[0] for _, codes, _ in lines if codes[:2] != ["00", "000"])
    state, count = next(iter(states.most_common(1)), ("00", 0))  # the file of the nation has only its own lines
    if not re.fullmatch(r"\d{2}", state) or states.total() - count > 5:
        raise DamagedFileError(f"{member.name}: one state expected, found {dict(states.most_common(4))}")
    for line, codes, values in lines:
        own = "00" if codes[:2] == ["00", "000"] else state
        yield line, _row(year, direction, [own, *codes[1:]], values[0], values[1], values[2:], f"{member.name} line {line}")


def _national(member: Member, year: int, direction: str) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    with member.open() as raw:
        for line, text in enumerate(io.TextIOWrapper(raw, encoding="latin-1"), start=1):
            if not text.strip("\r\n\x1a "):
                continue
            if not (found := _NATIONAL.match(text)):
                raise DamagedFileError(f"{member.name} line {line}: not a migration flow: {text[:60]!r}")
            values = list(found.groups())
            yield line, _row(year, direction, values[:4], values[4], values[5], [value for value in values[6:] if value is not None], f"{member.name} line {line}")


def _csv(member: Member, year: int, direction: str) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    own, other = ("y2", "y1") if direction == "in" else ("y1", "y2")
    wanted = [f"{own}_statefips", f"{own}_countyfips", f"{other}_statefips", f"{other}_countyfips", f"{other}_state", f"{other}_countyname", "n1", "n2", "agi"]
    with member.open() as raw:
        data = raw.read()
    text = data.decode("utf-8-sig") if data.startswith(b"\xef\xbb\xbf") else data.decode("latin-1")
    lines = csv.reader(io.StringIO(text, newline=""))
    if [name.strip().lower() for name in next(lines, [])] != wanted:
        raise DamagedFileError(f"{member.name}: unexpected columns")
    # 2012 and 2013 print two lines "Foreign - Other flows" for some counties. Both count towards the county's total from abroad.
    printed: dict[tuple[Any, ...], list[tuple[Any, ...]]] = {}
    for values in lines:
        if not any(values):
            continue
        where = f"{member.name} line {lines.line_num}"
        if len(values) != len(wanted):
            raise DamagedFileError(f"{where}: {len(values)} values for {len(wanted)} columns")
        table, row = _row(year, direction, [_code(value, width) for value, width in zip(values[:4], (2, 3, 2, 3), strict=True)], values[4], values[5], values[6:], where)
        if row[4] == "57":
            same = printed.setdefault(row[2:6], [])
            if row not in same:
                same.append(row)
            row = (*row[:6], same.index(row) + 1, *row[7:])
        yield lines.line_num, (table, row)


def read_migration(member: Member, year: int) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    """Rows of one published file, whatever its form."""
    direction, suffix = _direction(member.name), member.name.rsplit(".", 1)[-1].lower()
    return {"txt": _printed, "xls": _workbook, "dat": _national, "csv": _csv}[suffix](member, year, direction)


def check_migration(conn: Connection[Any], year: int) -> None:
    """Both directions must cover every state and DC."""
    for direction in ("in", "out"):
        found = {row["state_fips"] for row in conn.execute(
            f"SELECT DISTINCT state_fips FROM fact.{TABLE} WHERE year = %s AND direction = %s AND county_fips <> '000'", (year, direction)).fetchall()}
        if missing := sorted(STATE_FIPS - found):
            raise IncompleteCoverageError(f"county migration {year}, {direction}: {len(missing)} states missing: {', '.join(missing)}")
