"""Every ACS table for every published area of the nation, one release at a time (2021 onward; ``acs_sequences`` reads the older format).

Reads the complete national package kept by ``download-census acs5_areas`` (five-year figures) or ``acs1_areas``
(one-year figures, for areas of 65,000 people or more): one text file per table, the publisher's place list and
its table descriptions. Tables load in groups of 10. A group is copied, compressed
where TimescaleDB is installed, read back and compared with the published files, and only then committed, so an
interrupted load loses at most one group and a rerun continues with the next.

Values stay as published, including the negative markers for withheld or unavailable numbers such as
``-666666666``. A blank becomes NULL. Tables without margins of error keep NULL instead of a list of margins.
"""

from __future__ import annotations

import re
import shutil
import tempfile
from collections import defaultdict
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from typing import Any

import duckdb
from psycopg import Connection

from ..capacity import RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..files import DamagedFileError, members
from ..models.acs_area import AREA_COLUMNS, OLDER_COLUMNS
from ..repositories.artifacts import current_artifacts
from ..repositories.census_places import add_acs_places
from ..repositories.compression import (
    Layout,
    available,
    clear_range,
    compress_range,
    is_compressed,
    prepare,
)
from ..spans import traced
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "census.acs_5_bulk"
#: Years a figure describes, and the dataset that keeps those files.
SOURCES = {5: SOURCE_ID, 1: "census.acs_1"}
#: Releases published as one file per table; earlier ones use another format and need their own reader.
YEARS = {5: range(2021, 2025), 1: range(2021, 2026)}
#: Tables the publisher describes in a release without giving them a file: Puerto Rico tables of very small groups.
NOT_PUBLISHED = {(2021, 1): frozenset({"B06004EPR", "B07004CPR", "B07004DPR", "B07004EPR", "B07203PR", "B07404EPR"})}
#: ``table_key`` is release, window and table number: 2022, 5, 17 gives 202250017. A range is 10 tables of one release.
VALUES = Layout("fact", "acs_area_value", "table_key", 10, "table_key", "area_no")
_MEMBER = re.compile(r"acsdt([15])y(\d{4})-([bc]\d+[a-z]*)\.dat$")
_COLUMN = re.compile(r"([BC]\d+[A-Z]*)_([EM])(\d{3,})")
_NUMBER_BYTES = b"0123456789.-|"
_BATCH = 2_000


def table_key(year: int, number: int, window: int = 5) -> int:
    """The short key of table ``number`` (1 upward) of one release."""
    if not 0 < number < 10_000:
        raise ValueError(f"table number {number} does not fit the key")
    return (year * 10 + window) * 10_000 + number


@dataclass(frozen=True)
class Header:
    """The columns of one table file: published names, and where each estimate and margin sits."""

    field_ids: list[str]
    estimates: list[int]
    margins: list[int]

    @property
    def width(self) -> int:
        return 1 + len(self.estimates) + len(self.margins)

    @property
    def names(self) -> list[str]:
        """DuckDB column names in file order: e1, m1, e2 ..."""
        named = {at: f"e{n}" for n, at in enumerate(self.estimates, 1)} | {at: f"m{n}" for n, at in enumerate(self.margins, 1)}
        return ["geo_id", *(named[at] for at in range(1, self.width))]


def parse_header(line: str, table_id: str) -> Header:
    """Read a header; an unknown, repeated or unpaired column stops the load."""
    cells = line.lstrip("\ufeff").rstrip("\r\n").split("|")
    places: dict[str, dict[str, int]] = {"E": {}, "M": {}}
    for at, name in enumerate(cells[1:], 1):
        found = _COLUMN.fullmatch(name)
        if not found or found[1] != table_id or found[3] in places[found[2]]:
            raise DamagedFileError(f"{table_id}: unexpected column {name!r}")
        places[found[2]][found[3]] = at
    if cells[0] != "GEO_ID" or not places["E"] or (places["M"] and places["M"].keys() != places["E"].keys()):
        raise DamagedFileError(f"{table_id}: the header does not pair estimates with margins")
    return Header([f"{table_id}_{n}" for n in places["E"]], list(places["E"].values()), [places["M"][n] for n in places["E"] if places["M"]])


def _pipe_rows(path: Path, columns: list[str]) -> Iterator[list[str]]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        header = [name.strip() for name in next(source, "").rstrip("\r\n").split("|")]
        if header != columns:
            raise DamagedFileError(f"{path.name}: columns are {header[:5]}..., not the {len(columns)} expected")
        for number, line in enumerate(source, 2):
            cells = line.rstrip("\r\n").split("|")
            if cells == [""]:
                continue
            if len(cells) != len(columns):
                raise DamagedFileError(f"{path.name} line {number}: {len(cells)} values for {len(columns)} columns")
            yield cells


def descriptions(path: Path) -> dict[str, list[list[str]]]:
    """The publisher's description lines of every table, in order."""
    tables: dict[str, list[list[str]]] = defaultdict(list)
    for row in _pipe_rows(path, ["Table ID", "Line", "Indent", "Unique ID", "Label", "Title", "Universe", "Type"]):
        tables[row[0]].append(row)
    return tables


def pg_array(cells: list[bytes]) -> bytes:
    return b"{" + b",".join(cells if all(cells) else [c or b"NULL" for c in cells]) + b"}"


def _lines(path: Path, key: int, table_id: str, header: Header, areas: dict[bytes, int], counted: list[int]) -> Iterator[bytes]:
    """File lines as COPY text; an unlisted place, a wrong width or anything but plain numbers stops the load."""
    paired = header.margins and header.estimates == list(range(1, header.width, 2)) and header.margins == list(range(2, header.width, 2))
    batch: list[bytes] = []
    with path.open("rb") as source:
        next(source)
        for number, line in enumerate(source, 2):
            place, _, rest = line.rstrip(b"\r\n").partition(b"|")
            cells = rest.split(b"|")
            area = areas.get(place)
            if area is None or len(cells) != header.width - 1 or rest.translate(None, _NUMBER_BYTES):
                raise DamagedFileError(f"{table_id} line {number}: unlisted place, wrong number of values or not a number: {line[:80]!r}")
            if paired:
                estimates, margins = pg_array(cells[0::2]), pg_array(cells[1::2])
            else:
                estimates = pg_array([cells[at - 1] for at in header.estimates])
                margins = pg_array([cells[at - 1] for at in header.margins]) if header.margins else rb"\N"
            batch.append(b"%d\t%d\t%b\t%b\n" % (key, area, estimates, margins))
            if len(batch) == _BATCH:
                counted[0] += _BATCH
                yield b"".join(batch)
                batch = []
    counted[0] += len(batch)
    yield b"".join(batch)


@traced()
def fingerprint(path: Path, header: Header, names: list[str], *, skip: int, spill: Path) -> tuple[int, int]:
    """(rows, checksum) of a pipe-delimited file; each row's checksum ties its place to every number in order.

    DuckDB reads both the publisher's file and what the database gives back, so this shares no code with the
    loading above: equal results mean every number arrived in its place.
    """
    ordered = ["geo_id", *(f"e{n + 1}" for n in range(len(header.estimates))), *(f"m{n + 1}" for n in range(len(header.margins)))]
    columns = "{" + ", ".join(f"'{name}': '{'VARCHAR' if name == 'geo_id' else 'DOUBLE'}'" for name in names) + "}"
    with duckdb.connect() as db:
        db.execute("SET threads = 4")
        db.execute("SET memory_limit = '4GB'")
        db.execute(f"SET temp_directory = '{spill}'")
        row = db.execute(
            f"SELECT count(*), coalesce(sum(hash({', '.join(ordered)})), 0) FROM read_csv(?, auto_detect = false, header = false, "
            f"skip = {skip}, delim = '|', quote = '', escape = '', columns = {columns})", [str(path)],
        ).fetchone()
    assert row is not None
    return int(row[0]), int(row[1])


@traced()
def stored_fingerprint(conn: Connection[Any], key: int, header: Header, work: Path) -> tuple[int, int]:
    """Export what the database holds for one table, with the published place codes, and checksum it the same way."""
    exported = work / "stored.txt"
    with conn.cursor() as cur, cur.copy(
        "COPY (SELECT concat_ws('|', a.geo_id, array_to_string(v.estimates, '|', ''), array_to_string(v.margins, '|', '')) "
        "FROM fact.acs_area_value v JOIN fact.acs_area a ON a.release_year = %s AND a.window_years = %s AND a.area_no = v.area_no "
        "WHERE v.table_key = %s) TO STDOUT", (key // 100_000, key // 10_000 % 10, key),
    ) as copy, exported.open("wb") as out:
        for block in copy:
            out.write(block)
    names = ["geo_id", *(f"e{n + 1}" for n in range(len(header.estimates))), *(f"m{n + 1}" for n in range(len(header.margins)))]
    try:
        return fingerprint(exported, header, names, skip=0, spill=work / "spill")
    finally:
        exported.unlink()


@dataclass(frozen=True)
class Loaded:
    """One copied table waiting for its proof."""

    key: int
    table_id: str
    member: Any  # anything with a ``name``: the file or files it came from
    header: Header
    published: tuple[int, int]


class AreaTablesConnector(BaseConnector):
    """Load one release; groups already loaded from the same package are left alone unless ``reload``."""

    years: dict[int, range] = YEARS

    def __init__(self, year: int, *, window: int = 5, reload: bool = False, groups: int | None = None, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        if window not in SOURCES:
            raise ValueError(f"the survey is published for 1 and for 5 years, not for {window}")
        covered = self.years.get(window, range(0))
        if year not in covered:
            raise ValueError(f"this reader covers the {window}-year releases {covered[0]}-{covered[-1]}, not {year}" if covered else f"this reader has no {window}-year releases")
        self.window, self.source_id = window, SOURCES[window]
        self.year, self.reload, self.groups = year, reload, groups
        self._report = report or (lambda text: None)
        self._kept: dict[str, dict[str, Any]] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"release_year": self.year, "window_years": self.window, "product": f"acs{self.window}_areas"}

    def _wanted(self) -> dict[str, str]:
        """The kept files of the release: numbers, places and table descriptions."""
        return {"data": f"{self.window}YRData.zip", "places": f"Geos{self.year}{self.window}YR.txt",
                "descriptions": f"ACS{self.year}{self.window}YR_Table_Shells.txt"}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        """Find the kept files of the release."""
        wanted = self._wanted()
        kept = {key: row for key, row in current_artifacts(self.source_id).items() if key.startswith(f"acs{self.window}_areas:{self.year}:")}
        for part, name in wanted.items():
            found = [row for key, row in kept.items() if key.endswith(f"/{name}") and row["local_path"] and Path(row["local_path"]).is_file()]
            if len(found) != 1:
                raise FileNotFoundError(f"{name} of {self.year} is not kept: run `research-db download-census acs{self.window}_areas --year {self.year}` first")
            self._kept[part] = found[0]
        ctx.artifact_urls = tuple(row["remote_url"] for row in self._kept.values())
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        """Refuse to start without room for the rows, one uncompressed group and the free-space floor."""
        with connect() as conn:
            packed = is_compressed(conn, VALUES) or available(conn)
        size = sum(archive.stat().st_size for archive in self._archives())
        # Measured on 2022: 12.3 GB zipped is about 28 GB compressed and 159 GB as an ordinary table.
        preview = storage_preview(
            [RemoteObject(self._kept["data"]["remote_url"], size)],
            stage_multiplier=1.0, database_multiplier=3.0 if packed else 14.0,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def _path(self, part: str) -> Path:
        return Path(self._kept[part]["local_path"])

    def _archives(self) -> list[Path]:
        """The files with the numbers."""
        return [self._path("data")]

    def _second_artifact(self) -> str | None:
        """The other file with numbers, in releases that have two."""
        return None

    def _artifact(self, part: str) -> str:
        return str(self._kept[part]["artifact_id"])

    def _descriptions(self) -> dict[str, list[list[Any]]]:
        """The description lines of every listed table."""
        return descriptions(self._path("descriptions"))

    def _known_gaps(self) -> frozenset[str]:
        """Tables the publisher lists without giving them any numbers."""
        return NOT_PUBLISHED.get((self.year, self.window), frozenset())

    def _places(self) -> Iterator[list[str]]:
        """The place list, in the order of AREA_COLUMNS and OLDER_COLUMNS."""
        for cells in _pipe_rows(self._path("places"), [name.upper() for name in AREA_COLUMNS]):
            yield [*cells, *("" for _ in OLDER_COLUMNS)]

    def _place_keys(self, conn: Connection[Any]) -> dict[bytes, int]:
        """How the number files name a place, and its number in the database."""
        return {row["geo_id"].encode(): row["area_no"] for row in conn.execute(
            "SELECT geo_id, area_no FROM fact.acs_area WHERE release_year = %s AND window_years = %s", (self.year, self.window))}

    def _start_group(self, work: Path) -> None:
        """Make the working folder ready for the next group."""

    def _tables(self) -> list[tuple[int, str, Any]]:
        """(key, table id, file) of every table in the package, numbered in table order."""
        found = []
        for member in members(self._path("data")):
            match = _MEMBER.search(member.name)
            if not match or (int(match[1]), int(match[2])) != (self.window, self.year):
                raise DamagedFileError(f"unexpected file {member.name} in the {self.year} package")
            found.append((match[3].upper(), member))
        found.sort(key=itemgetter(0))
        if len({table for table, _ in found}) != len(found) or not found:
            raise DamagedFileError(f"the {self.year} package is empty or repeats a table")
        return [(table_key(self.year, n, self.window), table, member) for n, (table, member) in enumerate(found, 1)]

    def _runtime(self) -> Path:
        """Where working files go: not part of the kept files, and not backed up."""
        runtime = Path(settings.data_root) / "runtime"
        runtime.mkdir(parents=True, exist_ok=True)
        return runtime

    def _clean_up(self) -> None:
        """Close and remove what reading the package needed."""

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        try:
            return self._publish(ctx)
        finally:
            self._clean_up()

    def _publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        tables, lines = self._tables(), self._descriptions()
        without_file = lines.keys() - {table for _, table, _ in tables}
        known = self._known_gaps()
        if differing := ({table for _, table, _ in tables} - lines.keys()) | (without_file - known):
            raise DamagedFileError(f"tables without a file or without a description: {sorted(differing)[:10]}")
        rows = done = 0
        work = Path(tempfile.mkdtemp(prefix=f"areas-{self.year}-{self.window}-", dir=self._runtime()))
        try:
            with connect() as conn:
                if not conn.execute("SELECT pg_try_advisory_lock(hashtext('fact.acs_area_value')) AS got").fetchone()["got"]:  # type: ignore[index]
                    raise RuntimeError("another area-table load is running")
                compressed = prepare(conn, VALUES)
                self._load_areas(conn, tables)
                added = add_acs_places(conn, self.year, self.window)
                areas = self._place_keys(conn)
                conn.commit()
                held = self._held(conn)
                waiting = [group for _, items in groupby(tables, key=lambda t: VALUES.span(t[0])[0]) for group in [list(items)]
                           if {table for _, table, _ in group} - held]
                for number, group in enumerate(waiting[: self.groups], 1):
                    rows += self._load_group(conn, group, lines, areas, work, f"{self.year}: group {number} of {len(waiting)}")
                    conn.commit()
                    done += len(group)
                conn.execute("ANALYZE fact.acs_area_table")
                conn.execute("ANALYZE fact.acs_area_field")
                total = len(self._held(conn))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        run.record_count = rows
        run.record_target("fact.acs_area_value", f"release={self.year} window={self.window}", parsed=rows, inserted=rows)
        self.result = {
            "release_year": self.year, "window_years": self.window, "tables_loaded": done, "rows_loaded": rows, "tables_held": total, "tables_published": len(tables),
            "tables_listed_without_a_file": sorted(without_file), "areas": len(areas), "places_added": added, "compressed": compressed, "every_value_matches_source": True,
        }
        return ctx

    def _held(self, conn: Connection[Any]) -> set[str]:
        """Tables already loaded and proved from this very package."""
        return {row["table_id"] for row in conn.execute(
            "SELECT table_id FROM fact.acs_area_table WHERE release_year = %s AND window_years = %s AND source_artifact_id = %s AND second_artifact_id IS NOT DISTINCT FROM %s::uuid",
            (self.year, self.window, self._artifact("data"), self._second_artifact()))}

    def _load_areas(self, conn: Connection[Any], tables: list[tuple[int, str, Any]]) -> None:
        """Load the place list; a new list, a new package or ``reload`` clears the release, because place numbers may move."""
        release = (self.year, self.window)
        current = {
            (table, str(row["id"])) for table in ("acs_area", "acs_area_table") for row in conn.execute(
                f"SELECT DISTINCT source_artifact_id AS id FROM fact.{table} WHERE release_year = %s AND window_years = %s", release)
        }
        current |= {("second", str(row["id"])) for row in conn.execute(
            "SELECT DISTINCT second_artifact_id AS id FROM fact.acs_area_table WHERE release_year = %s AND window_years = %s", release)}
        places = ("acs_area", self._artifact("places"))
        if not self.reload and places in current and current <= {places, ("acs_area_table", self._artifact("data")), ("second", str(self._second_artifact()))}:
            return
        for low in sorted({VALUES.span(key)[0] for key, _, _ in tables} | {VALUES.span(row["table_key"])[0] for row in conn.execute(
                "SELECT table_key FROM fact.acs_area_table WHERE release_year = %s AND window_years = %s", release)}):
            clear_range(conn, VALUES, low)
        conn.execute("DELETE FROM fact.acs_area_table WHERE release_year = %s AND window_years = %s", release)
        conn.execute("DELETE FROM fact.acs_area WHERE release_year = %s AND window_years = %s", release)
        self._report(f"{self.year}: loading the place list")
        with conn.cursor() as cur, cur.copy(
            f"COPY fact.acs_area (release_year, window_years, area_no, source_artifact_id, {', '.join((*AREA_COLUMNS, *OLDER_COLUMNS))}) FROM STDIN"
        ) as copy:
            for number, cells in enumerate(self._places(), 1):
                copy.write_row((*release, number, self._artifact("places"), *(cell or None for cell in cells)))
        conn.commit()
        conn.execute("ANALYZE fact.acs_area")

    def _load_group(self, conn: Connection[Any], group: list[tuple[int, str, Any]], lines: dict[str, list[list[Any]]],
                    areas: dict[bytes, int], work: Path, title: str) -> int:
        """Copy, compress and prove one group inside the caller's transaction; any difference raises and undoes it."""
        low, high = VALUES.span(group[0][0])
        clear_range(conn, VALUES, low)
        conn.execute("DELETE FROM fact.acs_area_table WHERE table_key >= %s AND table_key < %s", (low, high))
        self._start_group(work)
        copied = []
        for key, table, member in group:
            self._report(f"{title}, loading {table}")
            copied.append(self._copy(conn, key, table, member, areas, work))
        self._report(f"{title}, compressing")
        compress_range(conn, VALUES, low)
        for item in copied:
            self._report(f"{title}, checking every value of {item.table_id}")
            stored = stored_fingerprint(conn, item.key, item.header, work)
            if stored != item.published:
                raise RuntimeError(f"{item.table_id}: stored values differ from the file ({stored[0]} of {item.published[0]} rows); this group was undone")
            self._record(conn, item, lines[item.table_id])
        return sum(item.published[0] for item in copied)

    @traced()
    def _copy(self, conn: Connection[Any], key: int, table: str, member: Any, areas: dict[bytes, int], work: Path) -> Loaded:
        path = member.copy_to(work / "source.dat")
        try:
            with path.open(encoding="utf-8") as source:
                header = parse_header(source.readline(), table)
            counted = [0]
            with ThreadPoolExecutor(1) as reader:  # checksum the file while the database takes it in
                pending = reader.submit(fingerprint, path, header, header.names, skip=1, spill=work / "spill")
                with conn.cursor() as cur, cur.copy("COPY fact.acs_area_value (table_key, area_no, estimates, margins) FROM STDIN") as copy:
                    for block in _lines(path, key, table, header, areas, counted):
                        copy.write(block)
                published = pending.result()
        finally:
            path.unlink()
        # Nothing is published for some very small groups in Puerto Rico in a single year: a header without places.
        may_be_empty = self.window == 1 and table.endswith("PR")
        if counted[0] != published[0] or not (counted[0] or may_be_empty):
            raise DamagedFileError(f"{table}: {counted[0]} lines copied, {published[0]} in the file")
        return Loaded(key, table, member, header, published)

    def _record(self, conn: Connection[Any], item: Loaded, lines: list[list[Any]]) -> None:
        """Write what the table is and what each position means, from the publisher's description."""
        places = {field: n for n, field in enumerate(item.header.field_ids, 1)}
        if sorted(line[3] for line in lines if line[3]) != sorted(places) or len({(line[5], line[6]) for line in lines}) != 1:
            raise DamagedFileError(f"{item.table_id}: the description names other numbers than the file")
        conn.execute(
            "INSERT INTO fact.acs_area_table (table_key, release_year, window_years, table_id, title, universe, source_member, field_count, "
            "has_margins, area_count, source_artifact_id, second_artifact_id, subject) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (item.key, self.year, self.window, item.table_id, lines[0][5], lines[0][6] or None, item.member.name, len(places),
             bool(item.header.margins), item.published[0], self._artifact("data"), self._second_artifact(),
             getattr(item.member, "subject", None) or None),
        )
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO fact.acs_area_field (table_key, line, position, field_id, indent, label, value_type) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [(item.key, line[1], places.get(line[3]), line[3] or None, None if line[2] is None else int(line[2]), line[4], line[7]) for line in lines],
            )


def connector_for(year: int, window: int = 5, **options: Any) -> AreaTablesConnector:
    """The reader for one release: the publisher changed its files in 2021."""
    from .acs_sequences import SequenceTablesConnector

    kind = SequenceTablesConnector if year in SequenceTablesConnector.years.get(window, ()) else AreaTablesConnector
    return kind(year, window=window, **options)
