"""Every table of the 2020 census of American Samoa, Guam, the Northern Mariana Islands and the U.S. Virgin Islands.

The national files leave these four out. Census asked their people more questions (income, work, schooling, birthplace, homes) and printed three files for
each: the housing count down to the block, 462 to 509 detailed tables down to the block group, and the 121 tables of the demographic profile. A table
number often means something else in another territory, and something else again in the national census, so each territory is a product of its own
(``decennial_island_gu``) and ``fact.decennial_numbers`` reads it only when asked for that territory.

The steps and the proof of every table are those of ``decennial_areas``. What differs:

* the three files number their lines differently, so a line finds its area by GEOID; the housing count lists every area that the other two have;
* order and size of the tables come from the publisher's workbook; names, universes and labels of the detailed tables from the API's list, and both must give
  every table the same size. The profile is in the workbook alone;
* the profile has a few small places that the detailed tables leave out. The area lists give people and homes only in the profile. So the first figure of each table about all people or all homes is compared with tables P1 and H1, and
  these with the profile's totals;
* a part may leave out block groups and their pieces (levels 090, 091 and 150), all of them or none.
"""

from __future__ import annotations

import json
import re
import shutil
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import openpyxl
from psycopg import Connection

from ..files import DamagedFileError, members
from ..models.decennial_area import AREA_COLUMNS_2020
from ..spans import traced
from .decennial_areas import (
    _IDENTITY,
    ISLANDS,
    Census,
    CensusTable,
    DecennialAreasConnector,
    table_key,
)

#: The download that keeps the files of all four.
DOWNLOAD = "decennial_islands"
#: How the publisher's workbooks name each territory.
NAMES = {"as": "american-samoa", "gu": "guam", "mp": "cnmi", "vi": "usvi"}
#: Hundred thousands added to the table keys of 2020, after 0 to 3 for the census, the later Congresses and the redistricting file.
SHIFTS = {"as": 4, "gu": 5, "mp": 6, "vi": 7}
#: The profile's four parts follow the 43 of the detailed tables.
PROFILE = 50
#: A figure that the workbook prints under the next table.
MISFILED = {"DPGU0650001": "GU65"}
#: Levels that a part may leave out: block groups and their pieces.
SMALLEST = ("090", "091", "150")
#: What may differ between the three area lists: file name, line number, and the totals that only the profile prints.
_OWN_COLUMNS = {"fileid", "logrecno", "pop100", "hu100"}


@dataclass(frozen=True)
class IslandCensus(Census):
    """The three files of one territory; ``archive`` is the housing count, which has the full list of areas."""

    code: str = ""

    def file_of(self, part: str) -> tuple[str, str, str]:
        """Which kept file has a part, what the part is called in it, and the ending of its name."""
        number = 0 if part == "geo" else int(part)
        if number <= 1:
            return self.code, part, "h1.dhc"
        return (f"{self.code}-detail", part, "dhc") if number < PROFILE else (f"{self.code}-profile", f"{number - PROFILE:05d}", "dp")


def _rows(book: Any, sheet: str, start: int) -> list[list[str]]:
    return [[" ".join(str(cell).split()) if cell is not None else "" for cell in row] for row in book[sheet].iter_rows(min_row=start, values_only=True)]


def _in_order(path: Path, listed: list[tuple[int, int, str, int]]) -> dict[str, tuple[int, int, int, int]]:
    """Part, order, size and place of the first figure of each table; the order within a part must run 1, 2, 3."""
    placed: dict[str, tuple[int, int, int, int]] = {}
    place, last = defaultdict[int, int](lambda: 1), defaultdict[int, int](int)
    for part, order, name, size in sorted(listed):
        if order != last[part] + 1 or name in placed:
            raise DamagedFileError(f"{path.name}: table {name} is out of order in part {part}")
        placed[name] = (part, order, size, place[part])
        place[part] += size
        last[part] = order
    return placed


def read_detailed_tables(workbook: Path, groups: Path, variables: Path, shift: int) -> list[CensusTable]:
    """The housing count and the detailed tables: places from the workbook, names and labels from the API's list."""
    book = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    listed = []
    for row in _rows(book, "Table Segments", 3):
        for cells in (row[0:4], row[5:9]):  # the housing count on the left, everything else on the right
            if len(cells) == 4 and cells[1]:
                listed.append((int(cells[0]), int(cells[3]), cells[1], int(cells[2])))
    book.close()
    figures: dict[str, dict[int, tuple[str, str]]] = defaultdict(dict)
    for field, about in json.loads(variables.read_text("utf-8"))["variables"].items():
        if found := re.fullmatch(r"([A-Z]+\d+[A-Z]*)_(\d{3})N", field):
            figures[found[1]][int(found[2])] = (field, " ".join(about["label"].split()).strip("! "))
    about = {group["name"]: {key.strip(): " ".join(str(value).split()) for key, value in group.items()} for group in json.loads(groups.read_text("utf-8"))["groups"]}
    placed = _in_order(workbook, listed)
    tables = []
    for name, (part, order, size, first) in placed.items():
        if name not in about or not about[name].get("universe") or sorted(figures[name]) != list(range(1, size + 1)):
            raise DamagedFileError(f"{workbook.name}: the workbook and the list of figures disagree about table {name}")
        fields = tuple(figures[name][n] for n in range(1, size + 1))
        tables.append(CensusTable(table_key(2020, part, order) + shift * 100_000, name, about[name]["description"], about[name]["universe"], part, fields, first))
    if absent := figures.keys() - placed.keys():
        raise DamagedFileError(f"{workbook.name}: {len(absent)} tables are in no file part: {sorted(absent)[:5]}")
    return tables


def read_profile_tables(workbook: Path, shift: int) -> list[CensusTable]:
    """The tables of the demographic profile. A line without a figure, such as "Median age --", belongs to the labels after it.

    The workbook has slips in the names of some figures (DPGU0009003 for DPGU0090003). Only swapped zeros are put right; any other name stops the load.
    """
    book = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    placed = _in_order(workbook, [(int(row[0]), int(row[1]), row[2].upper(), int(row[3])) for row in _rows(book, "Table Segments", 2) if row[0]])
    titles: dict[str, str] = {}
    universes: dict[str, str] = {}
    fields: dict[str, list[tuple[str, str]]] = defaultdict(list)
    heading = ""
    for row in _rows(book, "Table Matrix", 3):
        name, words, field = MISFILED.get(row[2], row[0].upper()), row[1], row[2]
        if name not in placed:
            continue
        if field:
            number = f"{int(name[2:]):03d}{len(fields[name]) + 1:04d}"
            if field[:4] != f"DP{name[:2]}" or len(field) != 11 or field[4:].replace("0", "") != number.replace("0", ""):
                raise DamagedFileError(f"{workbook.name}: figure {field} stands where DP{name[:2]}{number} belongs")
            fields[name].append((f"DP{name[:2]}{number}", f"{heading}!!{words}" if heading else words))
        elif name not in titles:
            titles[name], heading = re.sub(r"\s*\[\d+\]$", "", words), ""
        elif words.startswith("Universe"):
            universes[name] = words.split(":", 1)[1].strip()
        elif words:
            heading = words
    book.close()
    tables = []
    for name, (part, order, size, first) in placed.items():
        if not universes.get(name) or len(fields[name]) != size:
            raise DamagedFileError(f"{workbook.name}: the two sheets disagree about table {name}")
        tables.append(CensusTable(table_key(2020, PROFILE + part, order) + shift * 100_000, name, titles[name], universes[name], PROFILE + part, tuple(fields[name]), first))
    return tables


class IslandAreasConnector(DecennialAreasConnector):
    """Load the 2020 census of one territory; finished tables are left alone unless ``reload``."""

    def __init__(self, code: str, *, reload: bool = False, parts: int | None = None, report: Callable[[str], None] | None = None) -> None:
        if code not in ISLANDS:
            raise ValueError(f"the territories are {', '.join(ISLANDS)}, not {code}")
        super().__init__(2020, reload=reload, parts=parts, report=report)
        name = NAMES[code]
        self._books = (f"2020-iac-dhc-{name}-table-matrix.xlsx", f"2020-iac-{name}-table-matrix.xlsx")
        self._lists = (f"dhc{code}-groups.json", f"dhc{code}-variables.json")
        self.code = code
        self.census = IslandCensus(f"decennial_island_{code}", "{code}2020.h1.dhc.zip", "", (*self._lists, *self._books), "|", code=code)
        self.places = {code: ISLANDS[code]}
        self._own = f"census_year = 2020 AND area_no / 10000000 = {ISLANDS[code]}"

    def _downloads(self) -> list[str]:
        return [DOWNLOAD]

    def _wanted(self) -> dict[str, str]:
        return super()._wanted() | {f"{self.code}-detail": f"{self.code}2020.dhc.zip", f"{self.code}-profile": f"{self.code}2020.dp.zip"}

    def _tables(self) -> list[CensusTable]:
        shift = SHIFTS[self.code]
        tables = read_detailed_tables(self._path(self._books[0]), *(self._path(name) for name in self._lists), shift) + read_profile_tables(self._path(self._books[1]), shift)
        self._totals = {table.table_id: table for table in tables if table.table_id in ("P1", "H1")}
        return sorted(tables, key=lambda table: table.key)

    def _member(self, kept: str, part: str, ending: str, work: Path) -> str:
        """One part of one of the three files, unpacked."""
        wanted = f"{self.code}{part}2020.{ending}"
        found = members(self._path(kept), lambda name: name.rsplit("/", 1)[-1].lower() == wanted)
        if len(found) != 1:
            raise DamagedFileError(f"{self._path(kept).name}: {len(found)} files named {wanted}")
        folder = work / "files"
        folder.mkdir(exist_ok=True)
        return str(found[0].copy_to(folder / f"{wanted}.txt"))

    def _extract(self, part: str, work: Path) -> list[str]:
        shutil.rmtree(work / "files", ignore_errors=True)
        assert isinstance(self.census, IslandCensus)
        return [self._member(*self.census.file_of(part), work)]

    def _printed_part(self, part: int) -> int:
        return part - PROFILE if part > PROFILE else part

    def _first_figure(self, table: CensusTable, work: Path) -> str:
        """A query with line number and total of every area of table P1 or H1."""
        assert isinstance(self.census, IslandCensus)
        path = self._member(*self.census.file_of(f"{table.part:05d}"), work)
        size = max(t.first + len(t.fields) - 1 for t in self._tables() if t.part == table.part)
        columns = dict.fromkeys(_IDENTITY, "VARCHAR") | dict.fromkeys((f"c{n}" for n in range(1, size + 1)), "VARCHAR")
        return f"(SELECT logrecno, {table.columns[0]}::DOUBLE AS total FROM {self._reader([path], columns)})"

    @traced()
    def _load_areas(self, conn: Connection[Any], db: duckdb.DuckDBPyConnection, work: Path) -> tuple[int, int]:
        """Read the three area lists, which must describe each area alike; store the full one with the totals of the profile."""
        self._report(f"{self.census.product}: reading the area lists")
        columns, number = AREA_COLUMNS_2020, ISLANDS[self.code]
        files = {"count": (self.code, "h1.dhc"), "detail": (f"{self.code}-detail", "dhc"), "profile": (f"{self.code}-profile", "dp")}
        for name, (kept, ending) in files.items():
            path = self._member(kept, "geo", ending, work)
            source = self._reader([path], dict.fromkeys(columns, "VARCHAR"), ", encoding = 'latin-1'")
            db.execute(f"CREATE TABLE {name} AS SELECT * REPLACE (nullif(pop100, '.') AS pop100, nullif(hu100, '.') AS hu100) FROM {source}")
        described = ", ".join(c for c in columns if c not in _OWN_COLUMNS)
        for name in files:
            lines, areas, known, other = db.execute(  # type: ignore[misc]
                f"SELECT count(*), count(DISTINCT f.geoid), count(*) FILTER (WHERE hash({', '.join('f.' + c for c in described.split(', '))}) = hash({', '.join('c.' + c for c in described.split(', '))})), "
                f"count(*) FILTER (WHERE f.stusab <> '{self.code.upper()}' OR f.state <> '{number}') FROM {name} f LEFT JOIN count c ON c.geoid = f.geoid").fetchone()
            if not lines or lines != areas or lines != known or other:
                raise DamagedFileError(f"area lists of {self.code}: {lines} lines in the {name} file, {areas} different, {known} described as in the housing count, {other} of another state")
        db.execute(f"CREATE TABLE area AS SELECT {number} * 10000000 + c.logrecno::INTEGER AS area_no, '{self._area_file(self.code)}' AS artifact, "
                   f"c.* REPLACE (p.pop100 AS pop100, p.hu100 AS hu100) FROM count c LEFT JOIN profile p USING (geoid)")
        # Every line of every file with its area, and the totals that the tables must repeat.
        homes, people = (self._first_figure(self._totals[name], work) for name in ("H1", "P1"))
        db.execute(f"CREATE TABLE total AS SELECT a.geoid, p.total AS counted, coalesce(p.total, a.pop100::DOUBLE) AS pop100, h.total AS hu100 FROM area a LEFT JOIN {homes} h USING (logrecno) "
                   f"LEFT JOIN detail d USING (geoid) LEFT JOIN {people} p ON p.logrecno = d.logrecno")
        uncounted, differing = db.execute(  # type: ignore[misc]
            "SELECT count(*) FILTER (WHERE t.hu100 IS NULL OR (d.geoid IS NOT NULL AND t.counted IS NULL)), count(*) FILTER (WHERE a.pop100::DOUBLE <> t.pop100 OR a.hu100::DOUBLE <> t.hu100) "
            "FROM total t JOIN area a USING (geoid) LEFT JOIN detail d USING (geoid)").fetchone()
        if uncounted or differing:
            raise DamagedFileError(f"area lists of {self.code}: {uncounted} areas without a count of people or homes, {differing} whose count differs from the profile's")
        for name in files:
            db.execute(f"CREATE TABLE keep_{name} AS SELECT a.area_no, a.geoid, a.sumlev, f.stusab, f.logrecno, t.pop100, t.hu100, NULL::INTEGER AS twin, false AS wrong "
                       f"FROM {name} f JOIN area a USING (geoid) JOIN total t USING (geoid)")
        db.execute("CREATE TABLE keep AS SELECT * FROM keep_count")
        kept = db.execute("SELECT count(*) FROM keep").fetchone()[0]  # type: ignore[index]
        self._store_areas(conn, db, work, columns, int(kept))
        shutil.rmtree(work / "files", ignore_errors=True)
        return int(kept), 0

    def _read_part(self, db: duckdb.DuckDBPyConnection, part: int, group: list[CensusTable], work: Path, title: str) -> dict[int, tuple[int, int]]:
        """Read a part against the area list of its own file; what it leaves out must be every block group or nothing."""
        db.execute(f"CREATE OR REPLACE TABLE keep AS SELECT * FROM keep_{'profile' if part > PROFILE else 'detail' if part > 1 else 'count'}")
        proofs = super()._read_part(db, part, group, work, title)
        left_out = db.execute("SELECT sumlev, count(p.area_no), count(*) FROM keep k LEFT JOIN part p USING (area_no) GROUP BY 1 HAVING count(p.area_no) < count(*) ORDER BY 1").fetchall()
        if left_out and (any(present for _, present, _ in left_out) or tuple(level for level, _, _ in left_out) != SMALLEST):
            raise DamagedFileError(f"part {part}: areas are missing at the levels {', '.join(f'{level} ({every - present} of {every})' for level, present, every in left_out)}")
        return proofs


def load_islands(reload: bool = False, parts: int | None = None, report: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Load all four territories one after another; what each one gave, by code."""
    from .connector import run_connector

    results = {}
    for code in ISLANDS:
        connector = IslandAreasConnector(code, reload=reload, parts=parts, report=report)
        run_connector(connector)
        results[code] = connector.result
    return results
