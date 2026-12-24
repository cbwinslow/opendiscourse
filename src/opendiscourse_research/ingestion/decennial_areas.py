"""Every table of the 2010 and 2020 censuses for every published area, down to the block.

Reads the 53 files kept by ``download-census`` (``decennial_sf1``, ``decennial_dhc``): one for the nation and one for each state, DC and Puerto
Rico. Every file has an area list and 44 or 47 parts; a part holds the figures of up to 37 tables side by side, without a
header, so the publisher's table list says where each table starts. One part is read from all files at once, and its
tables are then copied, compressed where TimescaleDB is installed, proved and committed one by one. An interrupted load
loses at most one table, and a rerun continues.

What is proved before a table is committed:

* the publisher's two table lists agree on every table's part, size and order (for 2010, the packing list in each file and the API's list);
* a 2010 part has as many lines as the packing lists say;
* a part states its own number, and every line has exactly the figures its tables need;
* a table about all people or all homes opens with the total that the area list prints for that area, which would
  expose figures shifted into the wrong table;
* an area printed in both the national and a state file has the same figures in both, so one copy is kept;
* the figures read back from the database equal those in the files, in order, for every area.

Figures stay as published. The one marker is ``.`` (no figure), which becomes NULL; anything else stops the load.

The area list of 2010 has no GEOID. ``inventory/census_2010.yaml`` says which codes make it up for each level.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

import duckdb
import openpyxl
import yaml
from psycopg import Connection

from ..capacity import GiB, RemoteObject, storage_preview
from ..config import PROJECT_ROOT, settings
from ..db import connect
from ..files import DamagedFileError, members
from ..models.decennial_area import AREA_COLUMNS_2020, AREA_NUMBERS
from ..repositories.artifacts import current_artifacts
from ..repositories.compression import (
    Layout,
    available,
    clear_range,
    compress_range,
    is_compressed,
    prepare,
    write_direct,
)
from ..spans import traced
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "census.decennial"
FREE_SPACE_FLOOR = 300 * GiB
MATRIX = "2020-dhc-table-matrix.xlsx"
FACTS_2010 = PROJECT_ROOT / "inventory" / "census_2010.yaml"
#: One table is one compressed range, so the uncompressed copy never holds more than one table.
VALUES = Layout("fact", "decennial_value", "table_key", 1, "table_key", "area_no", direct=True)
#: File code to state number; 0 is the national file.
_CODES = """
    al:01 ak:02 az:04 ar:05 ca:06 co:08 ct:09 de:10 dc:11 fl:12 ga:13 hi:15 id:16 il:17 in:18 ia:19 ks:20 ky:21 la:22 me:23 md:24 ma:25 mi:26
    mn:27 ms:28 mo:29 mt:30 ne:31 nv:32 nh:33 nj:34 nm:35 ny:36 nc:37 nd:38 oh:39 ok:40 or:41 pa:42 ri:44 sc:45 sd:46 tn:47 tx:48 ut:49 vt:50
    va:51 wa:53 wv:54 wi:55 wy:56 pr:72"""
FILES = {"us": 0} | {code: int(fips) for code, fips in (item.split(":") for item in _CODES.split())}
_IDENTITY = ("fileid", "stusab", "chariter", "cifsn", "logrecno")
#: The areas of one universe share a total with the area list, except where a table opens with a median.
_TOTALS = {"total population": "pop100", "housing units": "hu100"}


@dataclass(frozen=True)
class CensusTable:
    """One published table and where its figures sit."""

    key: int
    table_id: str
    title: str
    universe: str
    part: int
    fields: tuple[tuple[str, str], ...]  # published name and label
    first: int  # place of the first figure among the figures of its part, from 1

    @property
    def columns(self) -> list[str]:
        return [f"c{self.first + n}" for n in range(len(self.fields))]

    @property
    def total(self) -> str | None:
        """The column of the area list that the first figure must equal."""
        return _TOTALS.get(self.universe.lower()) if self.fields[0][1].lower().startswith("total") else None


@dataclass(frozen=True)
class Census:
    """How the files of one census are named and written."""

    product: str
    ending: str  # of the file names inside an archive
    archive: str
    lists: tuple[str, ...]  # files that name the tables
    separator: str

    def archive_of(self, code: str) -> str:
        return f"{code}{self.archive}"


CENSUSES = {
    2010: Census("decennial_sf1", "2010.ur1", "2010.ur1.zip", ("groups.json", "variables.json"), ","),
    2020: Census("decennial_dhc", "2020.dhc", "2020.dhc.zip", (MATRIX,), "|"),
}
#: Columns and widths of the 2010 area list, from chapter 2 of its documentation; ``-`` marks columns that are blank in every file.
_WIDTHS_2010 = """
    fileid:6 stusab:2 sumlev:3 geocomp:2 chariter:3 -cifsn:2 logrecno:7 region:1 division:1 state:2 county:3 countycc:2 countysc:2 cousub:5
    cousubcc:2 cousubsc:2 place:5 placecc:2 placesc:2 tract:6 blkgrp:1 block:4 -iuc:2 concit:5 concitcc:2 concitsc:2 aianhh:4 aianhhfp:5
    aianhhcc:2 aihhtli:1 aitsce:3 aitsfp:5 aitscc:2 ttract:6 btbg:1 anrc:5 anrccc:2 cbsa:5 cbsasc:2 metdiv:5 csa:3 necta:5 nectasc:2 nectadiv:5
    cnecta:3 cbsapci:1 nectapci:1 ua:5 uasc:2 uatype:1 ur:1 cd111:2 sldu10:3 sldl10:3 vtd:6 vtdi:1 -reserve2:3 zcta:5 submcd:5 submcdcc:2
    sdelm:5 sdsec:5 sduni:5 arealand:14 areawatr:14 name:90 funcstat:1 gcuni:1 pop100:9 hu100:9 intptlat:11 intptlon:12 lsadc:2 partflag:1
    -reserve3:6 uga:5 statens:8 countyns:8 cousubns:8 placens:8 concitns:8 aianhhns:8 aitsns:8 anrcns:8 submcdns:8 -cd113:2 -cd114:2 -cd115:2
    -sldu2:3 -sldu3:3 -sldu4:3 -sldl2:3 -sldl3:3 -sldl4:3 aianhhsc:2 csasc:2 cnectasc:2 memi:1 nmemi:1 puma:5 -reserved:18
"""


def table_key(year: int, part: int, order: int) -> int:
    """Census year, file part and place in the part: table 3 of part 6 in 2020 gives 2020006003."""
    if not (0 < part < 1000 and 0 < order < 1000):
        raise ValueError(f"part {part}, table {order} does not fit the key")
    return year * 1_000_000 + part * 1000 + order


def packing_list(archive: Path) -> tuple[dict[str, tuple[int, int]], dict[int, int]]:
    """What a 2010 file says of itself: part and size of every table in printed order, and the number of lines of every part."""
    [note] = members(archive, lambda name: name.lower().endswith("packinglist.txt"))
    with note.open() as handle:
        text = handle.read().decode("latin-1")
    tables = {name.upper(): (int(part), int(size)) for name, part, size in re.findall(r"^([a-z]+\d+[a-z]*)\|(\d+):(\d+)\|\s*$", text, re.MULTILINE)}
    lines = {int(part): int(count) for part, count in re.findall(r"^[a-z]{2}(\d{5})2010\.ur1\|[^|]*\|\d+\|(\d+)\|\s*$", text, re.MULTILINE)}
    if not tables or lines.keys() != {part for part, _ in tables.values()}:
        raise DamagedFileError(f"{archive.name}: its packing list is not in the known form")
    return tables, lines


def read_tables_2010(groups: Path, variables: Path, packed: dict[str, tuple[int, int]]) -> list[CensusTable]:
    """Every table of 2010: names and labels from the API's list, places from the packing list; both must give the same sizes."""
    titles = {g["name"]: " ".join(g["description"].split()) for g in json.loads(groups.read_text("utf-8"))["groups"]}
    figures: dict[str, dict[int, tuple[str, str]]] = defaultdict(dict)
    for field, about in json.loads(variables.read_text("utf-8"))["variables"].items():
        if re.fullmatch(r"[A-Z]+\d{3}[A-Z]?\d{3}", field):
            figures[about["group"]][int(field[-3:])] = (field, about["label"])
    universes = {table: text for text, tables in yaml.safe_load(FACTS_2010.read_text("utf-8"))["universes"].items() for table in tables}
    found: list[CensusTable] = []
    place: dict[int, int] = defaultdict(lambda: 1)
    order: dict[int, int] = defaultdict(int)
    for name, (part, count) in packed.items():
        if name not in titles or name not in universes or sorted(figures[name]) != list(range(1, count + 1)):
            raise DamagedFileError(f"the packing list and the list of figures disagree about table {name}")
        order[part] += 1
        fields = tuple(figures[name][n] for n in range(1, count + 1))
        found.append(CensusTable(table_key(2010, part, order[part]), name, titles[name], universes[name], part, fields, place[part]))
        place[part] += count
    return sorted(found, key=lambda table: table.key)


def _areas_2010(path_list: str) -> str:
    """The fixed-width area lists of 2010 as columns, with the GEOID put together the way Census's API writes it."""
    start, columns = 1, []
    for item in _WIDTHS_2010.split():
        name, width = item.split(":")
        value = f"nullif(trim(substr(line, {start}, {width})), '')"
        columns.append(f"{value} AS {name}" if name[0] != "-" else f"{value} AS blank_{name[1:]}")
        start += int(width)
    codes = " ".join(
        f"WHEN sumlev IN ({', '.join(repr(level) for level in levels)}) THEN {' || '.join(parts.split()) if parts != 'nation' else repr('')}"
        for parts, levels in yaml.safe_load(FACTS_2010.read_text("utf-8"))["area_codes"].items())
    version = ("CASE WHEN left(sumlev, 1) = '3' THEN 'M1' WHEN left(sumlev, 1) = '4' OR sumlev IN ('085', '090') OR geocomp IN ('01', '43') THEN 'C1' WHEN left(sumlev, 1) = '5' THEN '11' "
               "WHEN sldu10 IS NOT NULL AND left(sumlev, 1) = '6' THEN 'U2' WHEN sldl10 IS NOT NULL AND left(sumlev, 1) = '6' THEN 'L2' ELSE '00' END")
    blanks = ", ".join(f"blank_{item[1:].split(':')[0]}" for item in _WIDTHS_2010.split() if item[0] == "-")
    return (f"(SELECT sumlev || {version} || geocomp || 'US' || CASE {codes} END AS geoid, "
            f"* EXCLUDE ({blanks}), concat_ws('', length(line) - {start - 1}, {blanks}) <> '0' AS odd "
            f"FROM (SELECT line, {', '.join(columns)} FROM read_csv([{path_list}], auto_detect = false, header = false, delim = '\x01', quote = '', "
            "escape = '', ignore_errors = false, encoding = 'latin-1', columns = {'line': 'VARCHAR'})))")


def read_tables(path: Path, year: int) -> list[CensusTable]:
    """Every table from the publisher's workbook; its list of sizes and its list of figures must tell the same story."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    figures: dict[str, list[tuple[str, int, str]]] = defaultdict(list)
    headings: dict[str, list[str]] = defaultdict(list)
    loose = ""  # the title of PCT9G is printed without its table number, on the line above the table
    for row in book["DHC Table Matrix"].iter_rows(min_row=3, values_only=True):
        table, words = str(row[1] or "").strip(), " ".join(str(row[5] or "").split())
        if row[2]:
            figures[table].append((str(row[2]).strip(), int(str(row[3])), words))
        elif table and words:
            headings[table] += [loose, words] if loose and not headings[table] else [words]
            loose = ""
        elif words:
            loose = words
    sizes = [(str(r[0]).strip(), int(r[1]), int(r[2]), int(r[3])) for r in book["DHC Table_Segments"].iter_rows(min_row=2, values_only=True) if r[0]]
    book.close()
    if differing := {name for name, *_ in sizes} ^ figures.keys():
        raise DamagedFileError(f"{path.name}: tables in one list only: {sorted(differing)[:10]}")
    found: list[CensusTable] = []
    for part in sorted({size[1] for size in sizes}):
        place = 1
        for number, (name, _, count, order) in enumerate(sorted((s for s in sizes if s[1] == part), key=lambda s: s[3]), 1):
            listed, words = figures[name], headings[name]
            numbers = [int(re.sub(r"^.*[A-Z]", "", field)[-3:]) for field, _, _ in listed]  # P0120001, PCT012A001 and P012AA01
            if order != number or len(listed) != count or {p for _, p, _ in listed} != {part} or numbers != list(range(1, count + 1)):
                raise DamagedFileError(f"{path.name}: the two lists disagree about table {name}")
            universe = next((w.split(":", 1)[1].strip() for w in words if w.startswith("Universe:")), "")
            if not universe or words[0].startswith("Universe:"):
                raise DamagedFileError(f"{path.name}: table {name} has no title or universe")
            title = re.sub(r"\s*\[\d+\]$", "", words[0])
            found.append(CensusTable(table_key(year, part, order), name, title, universe, part, tuple((f, label) for f, _, label in listed), place))
            place += count
    return found


class DecennialAreasConnector(BaseConnector):
    """Load one census; tables already loaded from the same files are left alone unless ``reload``."""

    source_id = SOURCE_ID

    def __init__(self, year: int, *, reload: bool = False, parts: int | None = None, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        if year not in CENSUSES:
            raise ValueError(f"this reader covers the censuses of {', '.join(map(str, CENSUSES))}, not {year}")
        self.census = CENSUSES[year]
        self._lines: dict[int, int] = {}
        self.year, self.reload, self.parts = year, reload, parts
        self._report = report or (lambda text: None)
        self._kept: dict[str, dict[str, Any]] = {}
        self._digest = ""

    def run_parameters(self) -> dict[str, Any]:
        return {"census_year": self.year, "product": self.census.product}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        """Find the table list and the file of the nation and of every state; a missing one stops the load."""
        kept = {key.rsplit("/", 1)[-1]: row for key, row in current_artifacts(SOURCE_ID).items() if key.startswith(f"{self.census.product}:{self.year}:")}
        wanted = {name: name for name in self.census.lists} | {code: self.census.archive_of(code) for code in FILES}
        missing = [name for name in wanted.values() if not (name in kept and kept[name]["local_path"] and Path(kept[name]["local_path"]).is_file())]
        if missing:
            raise FileNotFoundError(f"{len(missing)} files are not kept ({', '.join(missing[:5])}): run `research-db download-census {self.census.product} --year {self.year}` first")
        self._kept = {part: kept[name] for part, name in wanted.items()}
        self._digest = sha256("\n".join(sorted(str(row["checksum_sha256"]) for row in self._kept.values())).encode()).hexdigest()
        ctx.artifact_urls = tuple(row["remote_url"] for row in self._kept.values())
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        """Refuse to start without room for the rows, the working files of one part and the free-space floor."""
        with connect() as conn:
            packed = is_compressed(conn, VALUES) or available(conn)
        # Measured on Vermont: 35 MB zipped is 54 MB compressed and 1.5 GB as an ordinary table; the area list comes on top.
        preview = storage_preview(
            [RemoteObject(row["remote_url"], self._path(part).stat().st_size) for part, row in self._kept.items()],
            stage_multiplier=1.0, database_multiplier=2.0 if packed else 45.0, reserve_bytes=FREE_SPACE_FLOOR,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def _path(self, part: str) -> Path:
        return Path(self._kept[part]["local_path"])

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        tables = self._tables()
        by_part: dict[int, list[CensusTable]] = defaultdict(list)
        for table in tables:
            by_part[table.part].append(table)
        rows = done = 0
        runtime = Path(settings.data_root) / "runtime"  # not part of the kept files, and not backed up
        runtime.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=f"census-{self.year}-", dir=runtime))
        try:
            with connect() as conn, duckdb.connect(str(work / "work.duckdb")) as db:
                if not conn.execute("SELECT pg_try_advisory_lock(hashtext('fact.decennial_value')) AS got").fetchone()["got"]:  # type: ignore[index]
                    raise RuntimeError("another census load is running")
                db.execute("SET threads = 6")
                db.execute("SET memory_limit = '12GB'")
                db.execute(f"SET temp_directory = '{work / 'spill'}'")
                compressed = prepare(conn, VALUES)
                self._clear_older(conn)
                areas, repeated = self._load_areas(conn, db, work)
                conn.commit()
                held = self._held(conn)
                waiting = [part for part, group in sorted(by_part.items()) if {t.table_id for t in group} - held]
                for number, part in enumerate(waiting[: self.parts], 1):
                    title = f"{self.year}: part {number} of {len(waiting)}"
                    proofs = self._read_part(db, part, by_part[part], work, title)
                    for table in by_part[part]:
                        if table.table_id in held:
                            continue
                        self._report(f"{title}, table {table.table_id}")
                        rows += self._load_table(conn, db, table, proofs[table.key], work)
                        conn.commit()
                        done += 1
                    db.execute("DROP TABLE part")
                    db.execute("CHECKPOINT")
                conn.execute("ANALYZE fact.decennial_table")
                conn.execute("ANALYZE fact.decennial_field")
                total = len(self._held(conn))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        run.record_count = rows
        run.record_target("fact.decennial_value", f"census={self.year}", parsed=rows, inserted=rows)
        self.result = {
            "census_year": self.year, "tables_loaded": done, "rows_loaded": rows, "tables_held": total, "tables_published": len(tables), "areas": areas,
            "areas_printed_twice_and_equal": repeated, "compressed": compressed, "every_value_matches_source": True,
        }
        return ctx

    def _tables(self) -> list[CensusTable]:
        """The publisher's list of tables; for 2010 every one of the 53 packing lists must say the same."""
        if self.year == 2020:
            return read_tables(self._path(MATRIX), self.year)
        lists = {code: packing_list(self._path(code)) for code in FILES}
        packed = lists["us"][0]
        if differing := [code for code, (tables, _) in lists.items() if list(tables.items()) != list(packed.items())]:
            raise DamagedFileError(f"the packing lists of {differing[:5]} name other tables than the national one")
        self._lines = {part: sum(lines[part] for _, lines in lists.values()) for part in lists["us"][1]}
        return read_tables_2010(self._path("groups.json"), self._path("variables.json"), packed)

    def _held(self, conn: Connection[Any]) -> set[str]:
        """Tables already loaded and proved from these very files."""
        return {row["table_id"] for row in conn.execute(
            "SELECT table_id FROM fact.decennial_table WHERE census_year = %s AND product = %s AND source_digest = %s", (self.year, self.census.product, self._digest))}

    def _clear_older(self, conn: Connection[Any]) -> None:
        """Other files, or ``reload``, clear the census: line numbers may have moved."""
        held = conn.execute("SELECT table_key, source_digest FROM fact.decennial_table WHERE census_year = %s", (self.year,)).fetchall()
        national = conn.execute("SELECT DISTINCT source_artifact_id::text AS id FROM fact.decennial_area WHERE census_year = %s", (self.year,)).fetchall()
        files = {str(self._kept[code]["artifact_id"]) for code in FILES}
        if not self.reload and all(row["source_digest"] == self._digest for row in held) and {row["id"] for row in national} <= files:
            return
        for row in held:
            clear_range(conn, VALUES, row["table_key"])
        conn.execute("DELETE FROM fact.decennial_table WHERE census_year = %s", (self.year,))
        conn.execute("DELETE FROM fact.decennial_area WHERE census_year = %s", (self.year,))
        conn.commit()

    def _extract(self, suffix: str, work: Path) -> list[str]:
        """One part of every file, unpacked side by side."""
        folder = work / "files"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        paths = []
        for code in FILES:
            found = members(self._path(code), lambda name, end=f"{code}{suffix}": name.rsplit("/", 1)[-1].lower() == end)
            if len(found) != 1:
                raise DamagedFileError(f"{self._path(code).name}: {len(found)} files named {code}{suffix}")
            paths.append(str(found[0].copy_to(folder / f"{code}.txt")))
        return paths

    @staticmethod
    def _reader(paths: list[str], columns: dict[str, str], extra: str = "", separator: str = "|") -> str:
        """A strict DuckDB reader: a line with another number of values is an error."""
        names = ", ".join(f"'{name}': '{kind}'" for name, kind in columns.items())
        return (f"read_csv([{', '.join(repr(path) for path in paths)}], auto_detect = false, header = false, delim = '{separator}', quote = '', escape = '', "
                f"null_padding = false, ignore_errors = false, columns = {{{names}}}{extra})")

    @traced()
    def _load_areas(self, conn: Connection[Any], db: duckdb.DuckDBPyConnection, work: Path) -> tuple[int, int]:
        """Read the 53 area lists; keep each area once, and store them unless they are already held."""
        self._report(f"{self.year}: reading the area lists")
        paths = self._extract(f"geo{self.census.ending}", work)
        # The lists are in the older Latin-1 text encoding: Doña Ana County would be unreadable otherwise.
        if self.year == 2010:
            columns = ["geoid", *(item.split(":")[0] for item in _WIDTHS_2010.split() if item[0] != "-")]
            source = _areas_2010(", ".join(repr(path) for path in paths))
            if odd := db.execute(f"SELECT count(*) FROM {source} WHERE odd").fetchone()[0]:  # type: ignore[index]
                raise DamagedFileError(f"area lists: {odd} lines of another width, or with text in a column that is documented as empty")
        else:
            columns = AREA_COLUMNS_2020
            source = self._reader(paths, dict.fromkeys(columns, "VARCHAR"), ", encoding = 'latin-1'")
        codes = ", ".join(f"('{code.upper()}', {number}, '{self._kept[code]['artifact_id']}')" for code, number in FILES.items())
        db.execute(f"CREATE TABLE area AS SELECT f.no * 10000000 + g.logrecno::INTEGER AS area_no, f.no AS file_no, f.artifact, {', '.join('g.' + c for c in columns)} "
                   f"FROM {source} g JOIN (VALUES {codes}) f (code, no, artifact) ON f.code = g.stusab")
        described = ", ".join(c for c in columns if c not in _IDENTITY)
        counts = db.execute(
            f"""SELECT (SELECT count(*) FROM {source}), (SELECT count(*) FROM area), (SELECT count(DISTINCT area_no) FROM area),
                       (SELECT count(DISTINCT file_no) FROM area), (SELECT count(*) FROM area WHERE geoid IS NULL OR strpos(concat_ws('|', {described}), '\\') > 0),
                       (SELECT count(*) FROM area s JOIN area n ON n.geoid = s.geoid AND n.file_no = 0 WHERE s.file_no > 0 AND hash({', '.join('s.' + c for c in described.split(', '))})
                          <> hash({', '.join('n.' + c for c in described.split(', '))}))""").fetchone()
        assert counts is not None
        if counts[0] != counts[1] or counts[1] != counts[2] or counts[3] != len(FILES) or counts[4] or counts[5]:
            raise DamagedFileError(f"area lists: {counts[0]} lines, {counts[1]} from known files, {counts[2]} different, {counts[3]} files, "
                                   f"{counts[4]} unreadable, {counts[5]} described differently by the nation and a state")
        db.execute("CREATE TABLE keep AS SELECT area_no, geoid, stusab, logrecno, pop100::DOUBLE AS pop100, hu100::DOUBLE AS hu100, twin FROM "
                   "(SELECT a.*, CASE WHEN a.file_no > 0 THEN n.area_no END AS twin FROM area a "
                   "LEFT JOIN (SELECT geoid, area_no FROM area WHERE file_no = 0) n ON n.geoid = a.geoid)")  # a condition on ``a`` inside ON is quadratic
        kept, repeated = db.execute("SELECT count(*) FILTER (WHERE twin IS NULL), count(twin) FROM keep").fetchone()  # type: ignore[misc]
        stored = conn.execute("SELECT count(*) AS n FROM fact.decennial_area WHERE census_year = %s", (self.year,)).fetchone()
        if stored and stored["n"] != kept:
            self._report(f"{self.year}: storing {kept:,} areas")
            conn.execute("DELETE FROM fact.decennial_area WHERE census_year = %s", (self.year,))
            chosen = f"SELECT a.area_no, a.artifact, {', '.join('a.' + c for c in columns)} FROM area a JOIN keep k USING (area_no) WHERE k.twin IS NULL ORDER BY 1"
            path = work / "areas.txt"
            db.execute(f"COPY ({chosen}) TO '{path}' (FORMAT csv, HEADER false, DELIMITER '|', QUOTE '', ESCAPE '', NULLSTR '')")
            names = ["area_no", "source_artifact_id", *columns]
            conn.execute(f"ALTER TABLE fact.decennial_area ALTER COLUMN census_year SET DEFAULT {self.year}")  # type: ignore[arg-type]
            self._copy_in(conn, f"COPY fact.decennial_area ({', '.join(names)}) FROM STDIN (DELIMITER '|', NULL '')", path)
            conn.execute("ALTER TABLE fact.decennial_area ALTER COLUMN census_year DROP DEFAULT")
            kinds = {name: "DOUBLE" if name in AREA_NUMBERS else "VARCHAR" for name in names} | {"area_no": "INTEGER"}
            before = self._sum(db, [str(path)], kinds)
            self._copy_out(conn, f"COPY (SELECT {', '.join(names)} FROM fact.decennial_area WHERE census_year = {self.year}) TO STDOUT (DELIMITER '|', NULL '')", path)
            if before != self._sum(db, [str(path)], kinds) or before[0] != kept:
                raise RuntimeError("the stored areas differ from the files; nothing was kept")
            path.unlink()
            conn.commit()
            conn.execute("ANALYZE fact.decennial_area")
        db.execute("DROP TABLE area")
        return int(kept), int(repeated)

    def _sum(self, db: duckdb.DuckDBPyConnection, paths: list[str], columns: dict[str, str]) -> tuple[int, int]:
        """(rows, checksum) of a file; each row's checksum ties its area to every value in order."""
        row = db.execute(f"SELECT count(*), coalesce(sum(hash({', '.join(columns)})), 0) FROM {self._reader(paths, columns)}").fetchone()
        assert row is not None
        return int(row[0]), int(row[1])

    @staticmethod
    def _copy_in(conn: Connection[Any], statement: str, path: Path) -> None:
        with conn.cursor() as cur, cur.copy(statement) as copy, path.open("rb") as source:  # type: ignore[arg-type]
            while block := source.read(1 << 20):
                copy.write(block)

    @staticmethod
    def _copy_out(conn: Connection[Any], statement: str, path: Path) -> None:
        with conn.cursor() as cur, cur.copy(statement) as copy, path.open("wb") as out:  # type: ignore[arg-type]
            for block in copy:
                out.write(block)

    @traced()
    def _read_part(self, db: duckdb.DuckDBPyConnection, part: int, group: list[CensusTable], work: Path, title: str) -> dict[int, tuple[int, int]]:
        """Read one part of every file, test it, and checksum each of its tables for the later proof."""
        self._report(f"{title}, reading {len(FILES)} files")
        paths = self._extract(f"{part:05d}{self.census.ending}", work)
        cells = [column for table in group for column in table.columns]
        source = self._reader(paths, dict.fromkeys(_IDENTITY, "VARCHAR") | dict.fromkeys(cells, "VARCHAR"), separator=self.census.separator)
        db.execute(f"CREATE TABLE part AS SELECT k.area_no, k.twin, k.geoid, s.cifsn, {', '.join('s.' + c for c in cells)} "
                   f"FROM {source} s JOIN keep k USING (stusab, logrecno)")
        same = f"hash({', '.join('s.' + c for c in cells)}) = hash({', '.join('n.' + c for c in cells)})"
        totals = [f"count(*) FILTER (WHERE p.{t.columns[0]}::DOUBLE IS DISTINCT FROM k.{t.total})" for t in group if t.total]
        found = db.execute(
            f"""SELECT (SELECT count(*) FROM {source}), (SELECT count(*) FROM part), (SELECT count(DISTINCT area_no) FROM part),
                       (SELECT count(*) FROM part WHERE cifsn::INTEGER <> {part}),
                       (SELECT count(*) FROM part s LEFT JOIN part n ON n.area_no = s.twin WHERE s.twin IS NOT NULL AND ({same}) IS NOT TRUE)""").fetchone()
        assert found is not None
        if found[0] != found[1] or found[1] != found[2] or not found[0] or found[3] or found[4]:
            raise DamagedFileError(f"part {part}: {found[0]} lines, {found[1]} of listed areas, {found[2]} different, {found[3]} from another part, "
                                   f"{found[4]} areas whose figures differ between the nation and a state")
        if found[0] != self._lines.get(part, found[0]):
            raise DamagedFileError(f"part {part}: {found[0]} lines, but the packing lists promise {self._lines[part]}")
        if totals:
            wrong = db.execute(f"SELECT {', '.join(totals)} FROM part p JOIN keep k USING (area_no)").fetchone()
            assert wrong is not None
            if any(wrong):
                names = [t.table_id for t in group if t.total]
                raise DamagedFileError(f"part {part}: the first figure is not the area's printed total: {dict(zip(names, wrong, strict=True))}")
        # Read the files a second time, as numbers: the rows above go to the database as text, so the proof does not repeat their path.
        numbers = self._reader(paths, dict.fromkeys(_IDENTITY, "VARCHAR") | dict.fromkeys(cells, "DOUBLE"), ", nullstr = '.'", self.census.separator)
        sums = ", ".join(f"sum(hash(k.geoid, {', '.join('s.' + c for c in table.columns)}))" for table in group)
        row = db.execute(f"SELECT count(*), {sums} FROM {numbers} s JOIN keep k USING (stusab, logrecno) WHERE k.twin IS NULL").fetchone()
        assert row is not None
        shutil.rmtree(work / "files")
        return {table.key: (int(row[0]), int(value)) for table, value in zip(group, row[1:], strict=True)}

    @traced()
    def _load_table(self, conn: Connection[Any], db: duckdb.DuckDBPyConnection, table: CensusTable, proof: tuple[int, int], work: Path) -> int:
        """Copy, compress and prove one table inside the caller's transaction; any difference raises and undoes it."""
        clear_range(conn, VALUES, table.key)
        conn.execute("DELETE FROM fact.decennial_table WHERE table_key = %s", (table.key,))
        path = work / "table.txt"
        cells = ", ".join(f"CASE {c} WHEN '.' THEN 'NULL' ELSE coalesce({c}, '') END" for c in table.columns)
        db.execute(f"COPY (SELECT {table.key}, area_no, '{{' || concat_ws(',', {cells}) || '}}' FROM part WHERE twin IS NULL ORDER BY area_no) "
                   f"TO '{path}' (FORMAT csv, HEADER false, DELIMITER '|', QUOTE '', ESCAPE '')")
        write_direct(conn, VALUES)
        self._copy_in(conn, "COPY fact.decennial_value (table_key, area_no, figures) FROM STDIN (DELIMITER '|')", path)
        compress_range(conn, VALUES, table.key)
        self._copy_out(conn, "COPY (SELECT concat_ws('|', a.geoid, array_to_string(v.figures, '|', '.')) FROM fact.decennial_value v "
                       f"JOIN fact.decennial_area a ON a.census_year = {self.year} AND a.area_no = v.area_no WHERE v.table_key = {table.key}) TO STDOUT", path)
        columns = {"geoid": "VARCHAR"} | dict.fromkeys(table.columns, "DOUBLE")
        row = db.execute(f"SELECT count(*), coalesce(sum(hash({', '.join(columns)})), 0) FROM {self._reader([str(path)], columns, ', nullstr = ' + repr('.'))}").fetchone()
        assert row is not None
        path.unlink()
        if (int(row[0]), int(row[1])) != proof:
            raise RuntimeError(f"{table.table_id}: stored figures differ from the files ({row[0]} of {proof[0]} areas); this table was undone")
        conn.execute(
            "INSERT INTO fact.decennial_table (table_key, census_year, product, table_id, title, universe, file_part, field_count, area_count, source_digest, "
            "source_artifact_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (table.key, self.year, self.census.product, table.table_id, table.title, table.universe, table.part, len(table.fields), proof[0], self._digest,
             self._kept[self.census.lists[-1]]["artifact_id"]))
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO fact.decennial_field (table_key, position, field_id, label) VALUES (%s, %s, %s, %s)",
                            [(table.key, n, field, label) for n, (field, label) in enumerate(table.fields, 1)])
        return proof[0]
