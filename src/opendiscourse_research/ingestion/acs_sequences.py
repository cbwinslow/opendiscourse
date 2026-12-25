"""Every ACS table for every published area, from the older sequence files (one-year releases 2007-2019, five-year 2009-2020).

Until 2019 the publisher cut each release into about 180 sequences. A sequence holds several tables side by side, in one
file of estimates (``e``) and one of margins (``m``) per state; a row names its place by state and record number, which only
the release's place list explains. The table list says which columns belong to which table.

The result goes into the same tables as the later releases, with the same proof before commit. What differs:

- An empty table for a place means that it was not published there: no row is stored. A single ``.`` is a figure that could
  not be computed: it becomes NULL. The two never occur together in one table of one place, and the loader insists on that.
- ``geo_id`` is written the way later releases print it (``0500000US51059``, printed ``05000US51059`` then), so that years
  join; ``published_geo_id`` keeps the printed one.
- In 2009 and 2010 the list names 80 tables twice, in two sequences and with the same description. In 2009 the second copy holds
  Puerto Rico's rows; in 2010 it repeats the first in full. Both become one table: a copy whose rows and checksum equal an
  earlier one is not read again, and any other place that occurs twice stops the load.
- From 2010 on every file has a line for every listed place, empty or not, so a file that was cut short stops the load. The
  files of 2007 to 2009 leave out places without figures; there a missing line cannot be told from an unpublished table.
- 2007 and 2008 come as two files per state, and the table list as a workbook. The load is tied to a small list of those files with
  their checksums, kept beside them. They also print a standard error for every figure; it is the margin of error divided by
  1.645 and rounded, so it is not stored.
- A five-year release comes in two archives, one for census tracts and block groups and one for all other places. Each has its
  own lines under the same file names, so together they have one line per place. From 2010 on the place lists come in a file of
  their own; where the archives repeat them, the copies must be the same.
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import tempfile
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from hashlib import sha256
from pathlib import Path
from typing import Any

import duckdb
from psycopg import Connection

from ..artifact_storage import retain_downloaded_bytes, retained_path
from ..files import DamagedFileError, Package
from ..models.acs_area import AREA_COLUMNS, OLDER_COLUMNS
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from ..spans import traced
from .acs_areas import AreaTablesConnector, Header, Loaded, pg_array, table_key
from .bulk import data_root
from .connector import ConnectorContext

YEARS = {1: range(2007, 2020), 5: range(2009, 2021)}
_TRACTS = {2009: "zip", 2010: "zip", **dict.fromkeys(range(2011, 2017), "tar.gz"), 2017: "tar"}
_STATES = 53  # the nation, 50 states, DC and Puerto Rico
#: Tables that the 2009 list places in Puerto Rico's own sequences, although the files and the publisher's templates leave them out.
#: Lines that a list numbers wrongly: the third and fourth line of a table with three figures.
_MISNUMBERED = {(2008, "B23020"): {3.0: 2.0, 4.0: 3.0}, (2008, "B25010"): {3.0: 2.0, 4.0: 3.0}}
#: Columns after the described ones: sequence 10 of 2007 ends with C08601, C08602 and C08603, which the list gives in sequence 43.
#: The figures are the same in both, and sequence 43 has more places (compared for every place, 2026-12-25).
_REPEATED_COLUMNS = {(2007, 10): 32}
LISTED_ONLY = {(2009, 1): frozenset({("C05001", 169), ("C07202", 175), ("C07203", 175)})}
_NUMBERS = re.compile(r"([em])(\d{4})([15])([a-z]{2})(\d{4})000\.txt$")
_ERRORS = re.compile(r"s\d{5}[a-z]{2}\d{7}\.txt")  # standard errors, only before 2009
_PLACES = re.compile(r"g(\d{4})([15])([a-z]{2})\.(txt|csv)$")
_CELL_BYTES = b"0123456789.-,"
_BATCH = 2_000
#: The place list, field by field, with the width of each in the fixed-width edition. ``blank`` fields must stay empty.
_LAYOUT = """
    fileid:6 stusab:2 sumlevel:3 component:2 logrecno:7 us:1 region:1 division:1 statece:2 state:2 county:3 cousub:5 place:5 tract:6 blkgrp:1
    concit:5 aianhh:4 aianhhfp:5 aihhtli:1 aitsce:3 aits:5 anrc:5 cbsa:5 csa:3 metdiv:5 macc:1 memi:1 necta:5 cnecta:3 nectadiv:5 ua:5 blank:5
    cdcurr:2 sldu:3 sldl:3 blank:6 blank:3 zcta5:5 submcd:5 sdelm:5 sdsec:5 sduni:5 ur:1 pci:1 blank:6 blank:5 puma5:5 blank:5 geo_id:40 name:1000
    bttr:6 btbg:1 blank:44"""
_LAYOUT_BEFORE_2009 = """
    fileid:6 stusab:2 sumlevel:3 component:2 logrecno:7 us:1 region:1 division:1 statece:2 state:2 county:3 cousub:5 place:5 tract:6 blkgrp:1
    concit:5 aianhh:4 aianhhfp:5 aihhtli:1 aitsce:3 aits:5 anrc:5 cbsa:5 csa:3 metdiv:5 macc:1 memi:1 necta:5 cnecta:3 nectadiv:5 ua:5 blank:5
    cdcurr:2 sldu:3 sldl:3 blank:6 blank:3 zcta5:5 submcd:2 sdelm:5 sdsec:5 sduni:5 ur:1 pci:1 blank:6 blank:5 puma5:5 blank:5 geo_id:40 name:200
    blank:52"""
#: Older field names for the same thing in ``fact.acs_area``.
_RENAMED = {"aitsce": "aits", "aits": "aitsfp"}


def _widths(layout: str) -> tuple[tuple[str, int], ...]:
    return tuple((name, int(width)) for name, _, width in (item.partition(":") for item in layout.split()))


PLACE_LAYOUT, PLACE_LAYOUT_BEFORE_2009 = _widths(_LAYOUT), _widths(_LAYOUT_BEFORE_2009)


_LIST_HEADS = (["File ID", "Table ID", "Sequence Number", "Line Number", "Start Position"],
               ["fileid", "Table ID", "seq", "Line Number Decimal M Lines", "position"])  # 2011, and five-year 2012


@dataclass(frozen=True)
class Part:
    """Where one table sits in one sequence: the first column after the six identifying ones, and how many follow."""

    sequence: int
    start: int
    cells: int


@dataclass
class SequenceTable:
    """One table of the list: where it sits, and its description lines.

    An edition is one complete copy of the table's columns, in one or more sequences. A second one adds rows or repeats the first.
    """

    table_id: str
    editions: list[list[Part]]
    lines: list[list[Any]]  # the shape AreaTablesConnector records: table, line, indent, field, label, title, universe, type
    subject: str = ""
    year_window: str = ""

    @property
    def cells(self) -> int:
        return sum(part.cells for part in self.editions[0])

    @property
    def name(self) -> str:
        """The files it came from, one pattern per sequence."""
        return ", ".join(f"[em]{self.year_window}*{part.sequence:04d}000.txt" for parts in self.editions for part in parts)


def _text(data: bytes) -> str:
    """The publisher mixes UTF-8 and Windows text between files of one release."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def table_list(data: bytes, listed_only: frozenset[tuple[str, int]] = frozenset()) -> dict[str, SequenceTable]:
    """Read the publisher's list of tables, sequences and lines.

    A table's lines either continue in the next sequence or start again at 1; the second is another edition of it.
    """
    tables: dict[str, SequenceTable] = {}
    ends: dict[int, int] = defaultdict(lambda: 6)
    heading: tuple[str, int] | None = None
    title = universe = subject = ""
    start_at = columns = 0
    fresh = False
    written: dict[str, list[list[list[Any]]]] = defaultdict(list)  # description lines of each edition
    rows = csv.reader(io.StringIO(_text(data)))
    if [cell.strip() for cell in next(rows, [])][:5] not in _LIST_HEADS:
        raise DamagedFileError("the table list has other columns than expected")
    for number, row in enumerate(rows, 2):
        cells = [cell.strip() for cell in row]
        if not any(cells):
            continue
        if len(cells) != 9 or cells[0] != "ACSSF":
            raise DamagedFileError(f"table list line {number}: {row[:4]}")
        _, table, sequence, line, start, total, _, label, topic = cells
        if line in ("", ".") and start not in ("", "."):
            heading, fresh = (table, int(sequence)), True
            title, universe, subject, start_at, columns = label, "", topic, int(start) - 1, int(total.split()[0])
            continue
        if line in ("", "."):
            universe = re.sub(r"^universe:\s*", "", label, flags=re.IGNORECASE)
            continue
        if heading != (table, int(sequence)):
            raise DamagedFileError(f"table list line {number}: a line of {table} without its heading")
        place = float(line)
        if fresh:
            fresh = False
            one = tables.setdefault(table, SequenceTable(table, [], [], subject))
            if not written[table] or place <= float(written[table][-1][-1][1]):  # line numbers start again
                written[table].append([])
                one.editions.append([])
            if heading not in listed_only:
                if start_at < ends[heading[1]]:
                    raise DamagedFileError(f"table list line {number}: {table} overlaps the table before it")
                one.editions[-1].append(Part(heading[1], ends[heading[1]], columns))
                ends[heading[1]] += columns
        first = written[table][-1][0] if written[table][-1] else None
        written[table][-1].append([table, line, None, f"{table}_{int(place):03d}" if place == int(place) else None, label,
                                   first[5] if first else title, first[6] if first else universe, None])
    for table_id, one in tables.items():
        one.lines = written[table_id][0]
        if any([[str(c).strip(" :") for c in line] for line in lines] != [[str(c).strip(" :") for c in line] for line in one.lines] for lines in written[table_id][1:]):
            raise DamagedFileError(f"{table_id}: the list describes two different tables under one name")
        one.editions = [parts for parts in one.editions if parts]
        fields = [line[3] for line in one.lines if line[3]]
        if fields != [f"{table_id}_{n:03d}" for n in range(1, len(fields) + 1)] or not one.editions or any(sum(p.cells for p in parts) != len(fields) for parts in one.editions):
            raise DamagedFileError(f"{table_id}: the columns do not fit the {len(fields)} described numbers")
    return tables


def workbook_list(path: Path, year: int) -> bytes:
    """The table list of 2007 or 2008, a workbook, as the text file later releases have."""
    import xlrd

    sheet = xlrd.open_workbook(str(path)).sheet_by_index(0)
    out = io.StringIO()
    write = csv.writer(out, lineterminator="\n").writerow
    write([*_LIST_HEADS[0], "", "", "", ""])
    titles: dict[str, str] = {}
    for number in range(1, sheet.nrows):
        file, table, sequence, line, start, cells, _, label, topic = sheet.row_values(number)
        place = _MISNUMBERED.get((year, table), {}).get(line or 0.0, line or 0.0)
        if start:
            title = titles.setdefault(table, label)
            write([file, table, int(sequence), ".", int(start), cells, ".", title, topic])  # a continued table may put its first line here
        if place or not start:
            write([file, table, int(sequence), f"{place:g}" if place else ".", ".", "", ".", label, ""])
    return out.getvalue().encode()


def straighten_quality_2007(line: bytes) -> bytes:
    """Put the sample and coverage figures of 2007 (sequence 141) under the columns the table list gives them.

    The nation's line is as described. Every state has one empty column too many in the coverage rates by race, which are published
    for the nation only. Puerto Rico also lacks the empty column for its housing coverage rate, so its three population rates stand
    one column early: 82.8, 81.3 and 84.2 are total, male and female, as 80.4, 78.3 and 82.3 are in 2008, where the column is there.
    """
    cells = line.split(b",")
    head, figures = cells[:6], cells[6:]
    if head[2] == b"us" and len(figures) == 37:
        return line
    if head[2] == b"pr" and len(figures) == 37 and all(figures[:7]) and not any(figures[7:16]):
        return b",".join([*head, *figures[:4], b"", *figures[4:7], *figures[8:]])
    if len(figures) in (36, 38) and not any(figures[8:17]) and figures[17]:
        return b",".join([*head, *figures[:8], *figures[9:]])
    raise DamagedFileError(f"sequence 141 of 2007 has a line of another shape: {line[:60]!r}")


def place_rows(package: Package, layout: tuple[tuple[str, int], ...] = PLACE_LAYOUT) -> Iterator[dict[str, str]]:
    """Every place of the release; the comma edition where there is one, else the fixed-width one."""
    found = {match[4] + match[3]: name for name in package if (match := _PLACES.fullmatch(name))}
    states = sorted({key[3:] for key in found})
    if len(states) != _STATES:
        raise DamagedFileError(f"place lists of {len(states)} instead of {_STATES} states")
    for state in states:
        comma = found.get("csv" + state)
        copies = package.pieces(comma or found["txt" + state])
        if any(copy != copies[0] for copy in copies):
            raise DamagedFileError(f"the archives hold different place lists of {state}")
        text = _text(copies[0])
        if comma:
            rows: Iterator[list[str]] = csv.reader(io.StringIO(text))
        else:
            rows = (_cut(line, layout) for line in text.splitlines())
        for number, cells in enumerate(rows, 1):
            if len(cells) != len(layout):
                raise DamagedFileError(f"place list of {state}, line {number}: {len(cells)} fields for {len(layout)}")
            row = {_RENAMED.get(name, name): cell.strip() for (name, _), cell in zip(layout, cells, strict=True) if name != "blank"}
            # The Census Bureau's own state code. Only 2020 fills it, for legislative and tribal areas, and there it repeats the state.
            other_state = row.pop("statece") not in ("", row["state"])
            head = row["sumlevel"] + row["component"] + "US"
            unnamed = [cell for (name, _), cell in zip(layout, cells, strict=True) if name == "blank" and cell.strip()]
            if unnamed or other_state or row["stusab"].lower() != state or not row["geo_id"].startswith(head) or not re.fullmatch(r"\d{7}", row["logrecno"]):
                raise DamagedFileError(f"place list of {state}, line {number}: unexpected content {cells[:5]} {row['geo_id']} {unnamed}")
            row["published_geo_id"] = row["geo_id"]
            row["geo_id"] = f"{row['sumlevel']}00{row['component']}US{row['geo_id'].removeprefix(head)}"
            yield row


def _cut(line: str, layout: tuple[tuple[str, int], ...] = PLACE_LAYOUT) -> list[str]:
    cells, at = [], 0
    for _, width in layout:
        cells.append(line[at:at + width])
        at += width
    return cells


@traced()
def published_fingerprint(files: list[tuple[Path, Path, Part]], places: Path, *, spill: Path) -> tuple[int, int]:
    """(rows, checksum) of one table straight from the publisher's files, comparable with ``acs_areas.fingerprint``.

    DuckDB joins estimates, margins and places by itself, so it shares neither the row pairing nor the parsing of the load.
    """
    sources, joins, numbers = [], [], {"e": [], "m": []}  # type: ignore[var-annotated]
    for at, (estimates, margins, part) in enumerate(files):
        for kind, path in (("e", estimates), ("m", margins)):
            alias = f"{kind}{at}"
            sources.append((alias, path))
            joins.append(f"JOIN {alias} ON {alias}.c2 = p.state AND {alias}.c5 = p.record")
            numbers[kind] += [f"{alias}.c{n}" for n in range(part.start, part.start + part.cells)]
    cells = numbers["e"] + numbers["m"]
    values = ", ".join(f"CAST(nullif(nullif({cell}, '.'), '') AS DOUBLE)" for cell in cells)
    with duckdb.connect() as db:
        db.execute("SET threads = 4")
        db.execute("SET memory_limit = '4GB'")
        db.execute(f"SET temp_directory = '{spill}'")
        for alias, path in sources:
            with path.open("rb") as source:
                width = source.readline().count(b",") + 1
            columns = "{" + ", ".join(f"'c{n}': 'VARCHAR'" for n in range(width)) + "}"
            db.execute(f"CREATE VIEW {alias} AS SELECT * FROM read_csv('{path}', auto_detect = false, header = false, delim = ',', quote = '', escape = '', nullstr = '\\N', columns = {columns})")
        row = db.execute(
            f"SELECT count(*), coalesce(sum(hash(p.geo_id, {values})), 0) FROM read_csv(?, auto_detect = false, header = false, delim = '|', quote = '', "
            f"escape = '', columns = {{'state': 'VARCHAR', 'record': 'VARCHAR', 'geo_id': 'VARCHAR'}}) p {' '.join(joins)} "
            f"WHERE concat({', '.join(cells)}) <> ''", [str(places)]).fetchone()
    assert row is not None
    return int(row[0]), int(row[1])


def _rows(files: list[tuple[Path, Path, Part]], key: int, table_id: str, areas: dict[bytes, int], counted: list[int], seen: set[int],
          *, places: int | None = None) -> Iterator[bytes]:
    """The rows of one edition as COPY text, reading all its files side by side; ``places`` is how many lines they must have."""
    number = 0
    opened = [path.open("rb") for estimates, margins, _ in files for path in (estimates, margins)]
    batch: list[bytes] = []
    try:
        for number, group in enumerate(zip(*opened, strict=True), 1):
            lines = [line.rstrip(b"\r\n").split(b",") for line in group]
            state, record = lines[0][2], lines[0][5]
            if any((cells[2], cells[5]) != (state, record) for cells in lines):
                raise DamagedFileError(f"{table_id} row {number}: the files list different places")
            estimates: list[bytes] = []
            margins: list[bytes] = []
            for at, (_, _, part) in enumerate(files):
                estimates += lines[2 * at][part.start:part.start + part.cells]
                margins += lines[2 * at + 1][part.start:part.start + part.cells]
            cells = estimates + margins
            if not any(cells):
                continue  # not published for this place
            area = areas.get(state + b"," + record)
            if area is None or not all(cells) or len(cells) != 2 * sum(part.cells for *_, part in files) or b",".join(cells).translate(None, _CELL_BYTES):
                raise DamagedFileError(f"{table_id} row {number}: unlisted place, missing value or not a number: {state!r} {record!r} {cells[:4]}")
            if area in seen:
                raise DamagedFileError(f"{table_id} row {number}: {state!r} {record!r} has two rows")
            seen.add(area)
            batch.append(b"%d\t%d\t%b\t%b\n" % (key, area, pg_array([b"" if c == b"." else c for c in estimates]), pg_array([b"" if c == b"." else c for c in margins])))
            if len(batch) == _BATCH:
                counted[0] += _BATCH
                yield b"".join(batch)
                batch = []
    except ValueError as exc:
        if isinstance(exc, DamagedFileError):
            raise
        raise DamagedFileError(f"{table_id}: estimates and margins have different numbers of rows") from exc
    finally:
        for one in opened:
            one.close()
    if places is not None and number != places:
        raise DamagedFileError(f"{table_id}: the files have {number} lines for {places} listed places")
    counted[0] += len(batch)
    yield b"".join(batch)


class SequenceTablesConnector(AreaTablesConnector):
    """Load one older release; everything but the reading of the files is inherited."""

    years = YEARS
    _package_folder: Path | None = None

    def _wanted(self) -> dict[str, str]:
        listed = "Sequence_Number_and_Table_Number_Lookup.txt" if self.year < 2013 else f"ACS_{self.window}yr_Seq_Table_Number_Lookup.txt"
        if self.window == 5:
            end = _TRACTS.get(self.year, "zip")
            return {"data": f"All_Geographies_Not_Tracts_Block_Groups.{end}", "tracts": f"Tracts_Block_Groups_Only.{end}", "descriptions": listed,
                    "places": f"All_Geographies_Not_Tracts_Block_Groups.{end}" if self.year == 2009 else f"{self.year}_ACS_Geography_Files.zip"}
        archive = "20091YRSF.zip" if self.year == 2009 else "All_Geographies.zip"
        return {"data": archive, "places": archive, "descriptions": "merge_5_6.txt" if self.year == 2009 else listed}

    @property
    def _by_state(self) -> bool:
        return self.year < 2009

    @property
    def _layout(self) -> tuple[tuple[str, int], ...]:
        return PLACE_LAYOUT_BEFORE_2009 if self._by_state else PLACE_LAYOUT

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        """Find the kept files; before 2009 that is an archive and a place list per state, and the table list."""
        if not self._by_state:
            return super().discover(ctx)
        kept = {key.rsplit("/", 1)[-1]: row for key, row in current_artifacts(self.source_id).items()
                if key.startswith(f"acs1_areas:{self.year}:") and row["local_path"] and Path(row["local_path"]).is_file()}
        listed = "merge_5_6_final.xls" if self.year == 2007 else "merge_5_6.xls"
        archives = sorted(name for name in kept if re.fullmatch(r"all_[a-z]{2}\.zip", name))
        places = sorted(name for name in kept if re.fullmatch(rf"g{self.year}1[a-z]{{2}}\.txt", name))
        if len(archives) != _STATES or len(places) != _STATES or listed not in kept:
            raise FileNotFoundError(f"{len(archives)} of {_STATES} states and {'the' if listed in kept else 'no'} table list of {self.year} are kept: "
                                    f"run `research-db download-census acs1_areas --year {self.year}` first")
        used = {name: kept[name] for name in (*archives, *places, listed)}
        self._state_files = [Path(used[name]["local_path"]) for name in archives]
        self._place_files = [Path(used[name]["local_path"]) for name in places]
        together = self._keep_file_list(used)
        self._kept = {"data": together, "places": together, "descriptions": used[listed]}
        ctx.artifact_urls = tuple(row["remote_url"] for row in used.values())
        return ctx

    def _keep_file_list(self, used: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """One record that stands for all files of the release: what they are and their checksums. The same files give the same record."""
        content = json.dumps({name: {"artifact_key": row["artifact_key"], "url": row["remote_url"], "sha256": row["checksum_sha256"]} for name, row in sorted(used.items())}, indent=1).encode()
        checksum = sha256(content).hexdigest()
        path = retain_downloaded_bytes(content, checksum, retained_path(data_root() / "census" / "acs_1" / "acs1_file_lists" / f"{self.year}.json", checksum))
        folder = f"https://www2.census.gov/programs-surveys/acs/summary_file/{self.year}/data/1_year/"
        row = register_artifact(self.source_id, folder, str(path), f"acs1_file_list:{self.year}", checksum_sha256=checksum, bytes_downloaded=len(content),
                                content_type="application/json", metadata={"made_by": "opendiscourse", "files": len(used)})
        return {"artifact_id": row["artifact_id"], "local_path": str(path), "remote_url": folder}

    def _archives(self) -> list[Path]:
        if self._by_state:
            return self._state_files
        return [self._path(part) for part in ("data", "tracts") if part in self._kept]

    @cached_property
    def _package(self) -> Package:
        folder = Path(tempfile.mkdtemp(prefix=f"package-{self.year}-{self.window}-", dir=self._runtime()))
        self._package_folder = folder
        return Package([*self._archives(), *self._place_files] if self._by_state else [*dict.fromkeys((*self._archives(), self._path("places")))], folder)

    def _second_artifact(self) -> str | None:
        return self._artifact("tracts") if "tracts" in self._kept else None

    def _clean_up(self) -> None:
        if "_package" in self.__dict__:
            self._package.close()
            del self.__dict__["_package"]
        if self._package_folder:
            shutil.rmtree(self._package_folder, ignore_errors=True)

    @cached_property
    def _list(self) -> dict[str, SequenceTable]:
        path = self._path("descriptions")
        listed = table_list(workbook_list(path, self.year) if self._by_state else path.read_bytes(), LISTED_ONLY.get((self.year, self.window), frozenset()))
        for table in listed.values():
            table.year_window = f"{self.year}{self.window}"
        return listed

    @cached_property
    def _files(self) -> dict[tuple[str, int], list[str]]:
        """The state files of each sequence, estimates and margins apart."""
        found: dict[tuple[str, int], list[str]] = defaultdict(list)
        for name in self._package:
            if match := _NUMBERS.fullmatch(name):
                if (int(match[2]), int(match[3])) != (self.year, self.window):
                    raise DamagedFileError(f"unexpected file {name}")
                found[match[1], int(match[5])].append(name)
            elif not _PLACES.fullmatch(name) and not name.endswith(".xlsx") and not (self._by_state and _ERRORS.fullmatch(name)):  # xlsx: the place lists again
                raise DamagedFileError(f"unexpected file {name} in the {self.year} package")
        wanted = {(kind, part.sequence) for table in self._list.values() for parts in table.editions for part in parts for kind in "em"}
        if wanted != found.keys() or any(len(names) != _STATES for names in found.values()):
            raise DamagedFileError(f"the {self.year} package and its table list name different sequences, or states are missing")
        if uneven := [name for names in found.values() for name in names if self._package.count(name) != (1 if self._by_state else len(self._archives()))]:
            raise DamagedFileError(f"files that are repeated or missing in one of the archives: {uneven[:5]}")
        # By state: rows are paired by position, and the archives of 2010 hold estimates and margins in different orders.
        return {key: sorted(names) for key, names in found.items()}

    def _tables(self) -> list[tuple[int, str, Any]]:
        assert self._files
        return [(table_key(self.year, n, self.window), table, self._list[table]) for n, table in enumerate(sorted(self._list), 1)]

    def _descriptions(self) -> dict[str, list[list[Any]]]:
        return {table: one.lines for table, one in self._list.items()}

    def _places(self) -> Iterator[list[str]]:
        for row in place_rows(self._package, self._layout):
            yield [row.get(name, "") for name in (*AREA_COLUMNS, *OLDER_COLUMNS)]

    def _place_keys(self, conn: Connection[Any]) -> dict[bytes, int]:
        return {f"{row['stusab'].lower()},{row['logrecno']}".encode(): row["area_no"] for row in conn.execute(
            "SELECT stusab, logrecno, area_no FROM fact.acs_area WHERE release_year = %s AND window_years = %s", (self.year, self.window))}

    def _combined(self, kind: str, sequence: int, work: Path) -> Path:
        """All states of one sequence in one file; kept until the next group, because its tables share sequences."""
        path = work / f"{kind}{sequence:04d}.txt"
        if not path.exists():
            self._package.combine(self._files[kind, sequence], path)
            if self._by_state:
                self._even_out(path, sequence)
        return path

    @cached_property
    def _described(self) -> dict[int, int]:
        """How many columns the table list describes in each sequence, with the six at the front."""
        ends: dict[int, int] = {}
        for part in (part for table in self._list.values() for parts in table.editions for part in parts):
            ends[part.sequence] = max(ends.get(part.sequence, 0), part.start + part.cells)
        return ends

    def _even_out(self, path: Path, sequence: int) -> None:
        """Give every line of 2007 and 2008 the same columns.

        2007 ends a line after the last table published for the place; the missing end is filled with empty cells, which mean the same.
        A line that ends inside a table then has cells missing, and the load refuses it. Columns that nobody describes would be
        left out unnoticed: they stop the load, except where they are known.
        """
        lines = path.read_bytes().splitlines()
        if (self.year, sequence) == (2007, 141):
            lines = [straighten_quality_2007(line) for line in lines]
        widths = [line.count(b",") + 1 for line in lines]
        described = self._described[sequence]
        widest = max(widths, default=0)
        if widest > described + _REPEATED_COLUMNS.get((self.year, sequence), 0):
            raise DamagedFileError(f"sequence {sequence} of {self.year} has {widest} columns, {described} are described")
        full = max(widest, described)
        path.write_bytes(b"".join(line + b"," * (full - width) + b"\n" for line, width in zip(lines, widths, strict=True)))

    def _start_group(self, work: Path) -> None:
        for path in work.glob("[em]*.txt"):
            path.unlink()
        places = work / "places.txt"
        if not places.exists():
            with places.open("w", encoding="utf-8", newline="\n") as out:
                out.writelines(f"{row['stusab'].lower()}|{row['logrecno']}|{row['geo_id']}\n" for row in place_rows(self._package, self._layout))

    @traced()
    def _copy(self, conn: Connection[Any], key: int, table: str, member: Any, areas: dict[bytes, int], work: Path) -> Loaded:
        editions = [[(self._combined("e", part.sequence, work), self._combined("m", part.sequence, work), part) for part in parts] for parts in member.editions]
        counted, seen = [0], set[int]()
        with ThreadPoolExecutor(1) as reader:
            pending = [reader.submit(published_fingerprint, files, work / "places.txt", spill=work / "spill") for files in editions]
            with conn.cursor() as cur, cur.copy("COPY fact.acs_area_value (table_key, area_no, estimates, margins) FROM STDIN") as copy:
                for at, files in enumerate(editions):
                    if at and pending[at].result() in [one.result() for one in pending[:at]]:
                        continue  # the same rows again
                    for block in _rows(files, key, table, areas, counted, seen, places=len(areas) if self.year > 2009 else None):
                        copy.write(block)
            proofs = [one.result() for one in pending]
        different = set(proofs)
        published = (sum(rows for rows, _ in different), sum(checksum for _, checksum in different))
        if counted[0] != published[0]:
            raise DamagedFileError(f"{table}: {counted[0]} rows copied, {published[0]} in the files")
        count = member.cells
        header = Header([f"{table}_{n:03d}" for n in range(1, count + 1)], list(range(1, count + 1)), list(range(count + 1, 2 * count + 1)))
        return Loaded(key, table, member, header, published)
