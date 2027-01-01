"""Every table of the 2000, 2010 and 2020 censuses for every published area, down to the block.

Reads the 53 sets of files kept by ``download-census`` (``decennial_sf1``, ``decennial_dhc``): one for the nation and one for each state, DC and Puerto
Rico. Every set has an area list and 39 to 48 parts; a part holds the figures of up to 37 tables side by side, without a
header, so the publisher's table list says where each table starts. One part is read from all files at once, and its
tables are then copied, compressed where TimescaleDB is installed, proved and committed one by one. An interrupted load
loses at most one table, and a rerun continues.

What is proved before a table is committed:

* the publisher's two table lists agree on every table's part, size and order (for 2010, the packing list in each file and the API's list; for 2000,
  the API's list fills every part exactly);
* a 2010 part has as many lines as the packing lists say;
* a part states its own number, and every line has exactly the figures its tables need;
* a table about all people or all homes opens with the total that the area list prints for that area, which would
  expose figures shifted into the wrong table;
* an area printed in both the national and a state file has the same figures in both, so one copy is kept;
* the figures read back from the database equal those in the files, in order, for every area.

Figures stay as published. The one marker is ``.`` (no figure), which becomes NULL; anything else stops the load.

The 2020 census was also printed for the districts of the 118th and 119th Congress and the state legislative districts of those years (``decennial_cd118``,
``decennial_cd119``): the same tables for the new districts and their parts, one file per state and none for the nation. The one area they share with the census,
the state, must have the same description and the same figures in every table, which proves that the tables stand in the same order.

The redistricting file of 2020 (``decennial_pl``) came out two years before the census tables. Five of its six tables are tables of the census under another
number, and the sixth adds up one of them; what it alone has is the same figures for voting districts and their parts. So every area that both have is
proved equal, figure by figure and block by block, and only the other areas are stored.

The area lists of 2000 and 2010 have no GEOID. ``inventory/census_<year>.yaml`` says which codes make it up for each level, and holds the other facts
that the files do not state.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from typing import Any

import duckdb
import openpyxl
import yaml
from psycopg import Connection

from ..capacity import RemoteObject, storage_preview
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
MATRIX = "2020-dhc-table-matrix.xlsx"
#: One table is one compressed range, so the uncompressed copy never holds more than one table.
VALUES = Layout("fact", "decennial_value", "table_key", 1, "table_key", "area_no", direct=True)
#: File code to state number; 0 is the national file.
_CODES = """
    al:01 ak:02 az:04 ar:05 ca:06 co:08 ct:09 de:10 dc:11 fl:12 ga:13 hi:15 id:16 il:17 in:18 ia:19 ks:20 ky:21 la:22 me:23 md:24 ma:25 mi:26
    mn:27 ms:28 mo:29 mt:30 ne:31 nv:32 nh:33 nj:34 nm:35 ny:36 nc:37 nd:38 oh:39 ok:40 or:41 pa:42 ri:44 sc:45 sd:46 tn:47 tx:48 ut:49 vt:50
    va:51 wa:53 wv:54 wi:55 wy:56 pr:72"""
FILES = {"us": 0} | {code: int(fips) for code, fips in (item.split(":") for item in _CODES.split())}
#: The island territories have tables of their own (``decennial_islands``); their areas stand beside the nation's and are never touched from here.
ISLANDS = {"as": 60, "gu": 66, "mp": 69, "vi": 78}
_IDENTITY = ("fileid", "stusab", "chariter", "cifsn", "logrecno")
#: The areas of one universe share a total with the area list, except where a table opens with a median.
_TOTALS = {"total population": "pop100", "housing units": "hu100"}
#: Tables of the redistricting file by file part, and the census table with the same figures. P5 is the sum of the sexes and ages of P18.
REDISTRICTING = {1: ("P1", "P2"), 2: ("P3", "P4", "H1"), 3: ("P5",)}
SAME_IN_CENSUS = {"P1": "P8", "P2": "P9", "P3": "P10", "P4": "P11", "P5": "P18", "H1": "H3"}
_UNIVERSES = {"P1": "Total population", "P2": "Total population", "P3": "Total population 18 years and over", "P4": "Total population 18 years and over",
              "P5": "Population in group quarters", "H1": "Housing units"}
#: What an area of the redistricting file and the same area of the census must agree on. Census has since corrected some names and points inside an area.
_LASTING = ["pop100", "hu100", "arealand", "areawatr", "state", "county", "cousub", "place", "tract", "blkgrp", "block", "vtd", "aianhh", "cbsa", "cd116", "sldu18", "sldl18",
            "sdelm", "sdsec", "sduni"]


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
    archive: str  # name of a zip: the file of one place, or one part of it
    member: str  # name of a part inside a zip
    lists: tuple[str, ...]  # files that name the tables
    separator: str
    zip_per_part: int = 0  # number of parts, when each has a zip of its own
    congress: int = 0  # for the districts of a later Congress; 0 is the census itself
    redistricting: bool = False

    @property
    def shift(self) -> int:
        """What keeps the numbers of a product that repeats the census apart from it: 1 for the 118th Congress, 2 for the 119th, 3 for the redistricting file."""
        return 3 if self.redistricting else self.congress and self.congress - 117

    @property
    def repeats(self) -> bool:
        """Whether these are tables of the census again, for other areas."""
        return self.shift > 0

    @property
    def lines(self) -> tuple[int, int]:
        """Where the area numbers of this product lie among the ten million of a state: the census below five million, each later Congress one million, the redistricting file the last three."""
        if self.redistricting:
            return 7_000_000, 10_000_000
        return (4_000_000 + self.shift * 1_000_000, 5_000_000 + self.shift * 1_000_000) if self.congress else (0, 5_000_000)

    def archives(self, code: str) -> dict[str, str]:
        """The kept files of one place: key and name."""
        if not self.zip_per_part:
            return {code: self.archive.format(code=code, end=_ending(code))}
        return {f"{code}{part}": self.archive.format(code=code, part=part) for part in ("geo", *(f"{n:05d}" for n in range(1, self.zip_per_part + 1)))}


def _ending(code: str) -> str:
    """The redistricting file of the nation has an ending of its own."""
    return "npl" if code == "us" else "pl"


_API_LISTS = ("groups.json", "variables.json")
CENSUSES = {
    2000: Census("decennial_sf1", "{code}{part}_uf1.zip", "{code}{part}.uf1", _API_LISTS, ",", zip_per_part=39),
    2010: Census("decennial_sf1", "{code}2010.ur1.zip", "{code}{part}2010.ur1", _API_LISTS, ","),
    2020: Census("decennial_dhc", "{code}2020.dhc.zip", "{code}{part}2020.dhc", (MATRIX,), "|"),
}
#: The 2020 census again, for the districts of later Congresses.
DISTRICTS = {number: Census(f"decennial_cd{number}", f"{{code}}2020.cd{number % 100}.zip", f"{{code}}{{part}}2020.cd{number % 100}", (MATRIX,), "|", congress=number)
             for number in (118, 119)}
REDISTRICTING_2020 = Census("decennial_pl", "{code}2020.{end}.zip", "{code}{part}2020.{end}", _API_LISTS, "|", redistricting=True)


def facts(year: int) -> dict[str, Any]:
    """What the files of 2000 or 2010 do not say of themselves: universes, codes of each level, columns of the area list."""
    return yaml.safe_load((PROJECT_ROOT / "inventory" / f"census_{year}.yaml").read_text("utf-8"))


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


def _api_figures(variables: Path) -> dict[str, dict[int, tuple[str, str]]]:
    """Name and label of every figure of every table in the API's list, by table and number."""
    figures: dict[str, dict[int, tuple[str, str]]] = defaultdict(dict)
    for field, about in json.loads(variables.read_text("utf-8"))["variables"].items():
        if re.fullmatch(r"[A-Z]+\d{3}[A-Z]?\d{3}", field):
            figures[about["group"]][int(field[-3:])] = (field, about["label"])
    return figures


def fill_parts(names: list[str], sizes: dict[str, int], parts: list[int]) -> dict[str, tuple[int, int]]:
    """Part and size of every table of 2000, whose files have no packing list: in the printed order they must fill every part exactly."""
    def printed(name: str) -> tuple[int, bool, str]:
        kind, number, race = re.fullmatch(r"([A-Z]+?)(\d+)([A-Z]?)", name).groups()  # type: ignore[union-attr]
        return ("P", "PCT", "H").index(kind), bool(race), number + race

    waiting, packed = sorted(names, key=printed), {}
    for part, room in enumerate(parts, 1):
        while room > 0 and waiting:
            name = waiting.pop(0)
            packed[name] = (part, sizes[name])
            room -= sizes[name]
        if room:
            raise DamagedFileError(f"the tables do not fill part {part} exactly")
    if waiting:
        raise DamagedFileError(f"no part is left for table {waiting[0]}")
    return packed


def read_api_tables(year: int, groups: Path, variables: Path, packed: dict[str, tuple[int, int]] | None = None) -> list[CensusTable]:
    """Every table of 2000 or 2010: names and labels from the API's list, places from the packing list; both must give the same sizes."""
    known, figures = facts(year), _api_figures(variables)
    titles = {g["name"]: re.sub(r"\s*\[\d+\]$", "", " ".join(g["description"].split())) for g in json.loads(groups.read_text("utf-8"))["groups"]}
    if packed is None:
        packed = fill_parts(list(titles), {name: len(figures[name]) for name in titles}, known["part_sizes"])
    universes = {table: text for text, tables in known["universes"].items() for table in tables}
    found: list[CensusTable] = []
    place: dict[int, int] = defaultdict(lambda: 1)
    order: dict[int, int] = defaultdict(int)
    for name, (part, count) in packed.items():
        if name not in titles or name not in universes or sorted(figures[name]) != list(range(1, count + 1)):
            raise DamagedFileError(f"the packing list and the list of figures disagree about table {name}")
        order[part] += 1
        fields = tuple(figures[name][n] for n in range(1, count + 1))
        found.append(CensusTable(table_key(year, part, order[part]), name, titles[name], universes[name], part, fields, place[part]))
        place[part] += count
    return sorted(found, key=lambda table: table.key)


#: What Census puts between level and part of area: the version of districts, and for 2010 of metro and urban areas.
_VERSIONS = {2000: "CASE WHEN left(sumlev, 1) = '5' THEN '06' ELSE '00' END", 2010: (
    "CASE WHEN left(sumlev, 1) = '3' THEN 'M1' WHEN left(sumlev, 1) = '4' OR sumlev IN ('085', '090') OR geocomp IN ('01', '43') THEN 'C1' "
    "WHEN left(sumlev, 1) = '5' THEN '11' WHEN sldu10 IS NOT NULL AND left(sumlev, 1) = '6' THEN 'U2' "
    "WHEN sldl10 IS NOT NULL AND left(sumlev, 1) = '6' THEN 'L2' ELSE '00' END")}


def _fixed_areas(year: int, path_list: str) -> tuple[list[str], str]:
    """The fixed-width area lists of 2000 or 2010: their columns, and a query with the GEOID put together the way Census's API writes it."""
    known, start, kept, blank, columns = facts(year), 1, [], [], []
    for item in known["area_list"].split():
        name, width = item.split(":")
        value = f"nullif(trim(substr(line, {start}, {width})), '')"
        if name[0] == "-":
            name = f"blank_{name[1:]}"
            blank.append(name)
        else:
            kept.append(name)
        if year == 2000 and name in ("intptlat", "intptlon"):  # printed as +44023032 for 44.023032 degrees
            value = f"left({value}, -6) || '.' || right({value}, 6)"
        columns.append(f"{value} AS {name}")
        start += int(width)
    codes = " ".join(
        f"WHEN sumlev IN ({', '.join(repr(level) for level in levels)}) THEN {' || '.join(parts.split()) if parts != 'nation' else repr('')}"
        for parts, levels in known["area_codes"].items())
    level = "replace(sumlev, '101', '100')" if year == 2000 else "sumlev"  # the API calls blocks 100 in every census
    return ["geoid", *kept], (
        f"(SELECT {level} || {_VERSIONS[year]} || geocomp || 'US' || CASE {codes} END AS geoid, "
        f"* EXCLUDE ({', '.join(blank)}), concat_ws('', length(line) - {start - 1}, {', '.join(blank)}) <> '0' AS odd "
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


def read_redistricting_tables(groups: Path, variables: Path) -> list[CensusTable]:
    """The six tables of the 2020 redistricting file: names and labels from the API's list, places from the file's documentation."""
    titles = {group["name"]: " ".join(group["description"].split()) for group in json.loads(groups.read_text("utf-8"))["groups"]}
    figures: dict[str, dict[int, tuple[str, str]]] = defaultdict(dict)
    for field, about in json.loads(variables.read_text("utf-8"))["variables"].items():
        if found := re.fullmatch(r"([PH]\d)_(\d{3})N", field):
            figures[found[1]][int(found[2])] = (field, about["label"].strip(" !"))
    if titles.keys() != SAME_IN_CENSUS.keys() or figures.keys() != titles.keys():
        raise DamagedFileError(f"{groups.name}: tables {sorted(titles)} instead of {sorted(SAME_IN_CENSUS)}")
    tables = []
    for part, names in REDISTRICTING.items():
        place = 1
        for order, name in enumerate(names, 1):
            if sorted(figures[name]) != list(range(1, len(figures[name]) + 1)):
                raise DamagedFileError(f"{variables.name}: figures of table {name} are missing")
            fields = tuple(figures[name][n] for n in sorted(figures[name]))
            tables.append(CensusTable(table_key(2020, part, order), name, titles[name], _UNIVERSES[name], part, fields, place))
            place += len(fields)
    return tables


class DecennialAreasConnector(BaseConnector):
    """Load one census; tables already loaded from the same files are left alone unless ``reload``."""

    source_id = SOURCE_ID

    def __init__(self, year: int, *, congress: int = 0, redistricting: bool = False, reload: bool = False, parts: int | None = None, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        if year not in CENSUSES:
            raise ValueError(f"this reader covers the censuses of {', '.join(map(str, CENSUSES))}, not {year}")
        if congress and (year != 2020 or congress not in DISTRICTS):
            raise ValueError(f"the 2020 census was printed again for the districts of Congress {' and '.join(map(str, DISTRICTS))}, not {congress} of {year}")
        if redistricting and (year != 2020 or congress):
            raise ValueError("the redistricting file is read for 2020, without a Congress")
        self.census = REDISTRICTING_2020 if redistricting else DISTRICTS[congress] if congress else CENSUSES[year]
        self.places = {code: number for code, number in FILES.items() if number or not congress}
        low, high = self.census.lines
        self._own = f"census_year = {year} AND mod(area_no, 10000000) >= {low} AND mod(area_no, 10000000) < {high} AND area_no / 10000000 <> ALL ('{{{','.join(map(str, ISLANDS.values()))}}}')"
        self._lines: dict[int, int] = {}
        self._corrected = 0
        self._facts = facts(year) if year < 2020 else {}
        self.year, self.reload, self.parts = year, reload, parts
        self._report = report or (lambda text: None)
        self._kept: dict[str, dict[str, Any]] = {}
        self._digest = ""

    def run_parameters(self) -> dict[str, Any]:
        return {"census_year": self.year, "product": self.census.product}

    def _downloads(self) -> list[str]:
        """The downloads that hold the files; the table list of the 2020 census is kept once."""
        return list(dict.fromkeys((CENSUSES[self.year].product, self.census.product)))

    def _wanted(self) -> dict[str, str]:
        """The files this load needs: what it calls them, and their published names."""
        return {name: name for name in self.census.lists} | {key: name for code in self.places for key, name in self.census.archives(code).items()}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        """Find the table list and the file of the nation and of every state; a missing one stops the load."""
        wanted_from = [f"{product}:{self.year}:" for product in self._downloads()]
        kept = {key.rsplit("/", 1)[-1]: row for key, row in current_artifacts(SOURCE_ID).items() if key.startswith(tuple(wanted_from))}
        wanted = self._wanted()
        missing = [name for name in wanted.values() if not (name in kept and kept[name]["local_path"] and Path(kept[name]["local_path"]).is_file())]
        if missing:
            raise FileNotFoundError(f"{len(missing)} files are not kept ({', '.join(missing[:5])}): run `research-db download-census {self._downloads()[-1]} --year {self.year}` first")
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
            stage_multiplier=1.0, database_multiplier=2.0 if packed else 45.0,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def _area_file(self, code: str) -> str:
        """The kept file that has the area list of one place."""
        return str(self._kept[f"{code}geo" if self.census.zip_per_part else code]["artifact_id"])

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
                if self.census.repeats:
                    self._require_census(conn, tables)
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
            "census_year": self.year, "product": self.census.product, "tables_loaded": done, "rows_loaded": rows, "tables_held": total, "tables_published": len(tables), "areas": areas,
            "areas_printed_twice_and_equal": repeated, "areas_corrected_by_the_national_file": self._corrected, "compressed": compressed, "every_value_matches_source": True,
        }
        return ctx

    def _tables(self) -> list[CensusTable]:
        """The publisher's list of tables; for 2010 every one of the 53 packing lists must say the same."""
        if self.year == 2020:
            tables = read_redistricting_tables(self._path("groups.json"), self._path("variables.json")) if self.census.redistricting else read_tables(self._path(MATRIX), self.year)
            return [replace(table, key=table.key + self.census.shift * 100_000) for table in tables]
        if self.census.zip_per_part:
            return read_api_tables(self.year, self._path("groups.json"), self._path("variables.json"))
        lists = {code: packing_list(self._path(code)) for code in FILES}
        packed = lists["us"][0]
        if differing := [code for code, (tables, _) in lists.items() if list(tables.items()) != list(packed.items())]:
            raise DamagedFileError(f"the packing lists of {differing[:5]} name other tables than the national one")
        self._lines = {part: sum(lines[part] for _, lines in lists.values()) for part in lists["us"][1]}
        return read_api_tables(self.year, self._path("groups.json"), self._path("variables.json"), packed)

    def _require_census(self, conn: Connection[Any], tables: list[CensusTable]) -> None:
        """What repeats the census is proved against the census itself, so the tables with the same figures have to be there."""
        wanted = [SAME_IN_CENSUS[t.table_id] if self.census.redistricting else t.table_id for t in tables]
        row = conn.execute("SELECT count(*) AS n FROM fact.decennial_table WHERE census_year = %s AND product = %s AND table_id = ANY(%s)",
                           (self.year, CENSUSES[self.year].product, wanted)).fetchone()
        if not row or row["n"] != len(wanted):
            raise RuntimeError(f"{row['n'] if row else 0} of {len(wanted)} tables of the {self.year} census are loaded: run `research-db load-decennial --year {self.year}` first")

    def _held(self, conn: Connection[Any]) -> set[str]:
        """Tables already loaded and proved from these very files."""
        return {row["table_id"] for row in conn.execute(
            "SELECT table_id FROM fact.decennial_table WHERE census_year = %s AND product = %s AND source_digest = %s", (self.year, self.census.product, self._digest))}

    def _clear_older(self, conn: Connection[Any]) -> None:
        """Other files, or ``reload``, clear the census: line numbers may have moved."""
        held = conn.execute("SELECT table_key, source_digest FROM fact.decennial_table WHERE census_year = %s AND product = %s", (self.year, self.census.product)).fetchall()
        national = conn.execute(f"SELECT DISTINCT source_artifact_id::text AS id FROM fact.decennial_area WHERE {self._own}").fetchall()  # type: ignore[arg-type]
        files = {self._area_file(code) for code in self.places}
        if not self.reload and all(row["source_digest"] == self._digest for row in held) and {row["id"] for row in national} <= files:
            return
        for row in held:
            clear_range(conn, VALUES, row["table_key"])
        conn.execute("DELETE FROM fact.decennial_table WHERE census_year = %s AND product = %s", (self.year, self.census.product))
        conn.execute(f"DELETE FROM fact.decennial_area WHERE {self._own}")  # type: ignore[arg-type]
        conn.commit()

    def _extract(self, part: str, work: Path) -> list[str]:
        """One part of every file, unpacked side by side."""
        folder = work / "files"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        paths = []
        for code in self.places:
            archive, wanted = self._path(f"{code}{part}" if self.census.zip_per_part else code), self.census.member.format(code=code, part=part, end=_ending(code))
            found = members(archive, lambda name, end=wanted: name.rsplit("/", 1)[-1].lower() == end)
            if len(found) != 1:
                raise DamagedFileError(f"{archive.name}: {len(found)} files named {wanted}")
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
        paths = self._extract("geo", work)
        # The lists are in the older Latin-1 text encoding: Doña Ana County would be unreadable otherwise.
        if self.year < 2020:
            columns, source = _fixed_areas(self.year, ", ".join(repr(path) for path in paths))
            if odd := db.execute(f"SELECT count(*) FROM {source} WHERE odd").fetchone()[0]:  # type: ignore[index]
                raise DamagedFileError(f"area lists: {odd} lines of another width, or with text in a column that is documented as empty")
        else:
            columns = AREA_COLUMNS_2020
            source = self._reader(paths, dict.fromkeys(columns, "VARCHAR"), ", encoding = 'latin-1'")
        codes = ", ".join(f"('{code.upper()}', {number}, '{self._area_file(code)}')" for code, number in self.places.items())
        first, beyond = self.census.lines
        db.execute(f"CREATE TABLE area AS SELECT f.no * 10000000 + {first} + g.logrecno::INTEGER AS area_no, f.no AS file_no, f.artifact, {', '.join('g.' + c for c in columns)} "
                   f"FROM {source} g JOIN (VALUES {codes}) f (code, no, artifact) ON f.code = g.stusab")
        wrong = "false"  # areas for which the state files are known to be wrong and the nation's file is right
        if known := self._facts.get("wrong_in_states"):
            wrong = f"(s.sumlev IN ({', '.join(repr(level) for level in known['levels'])}) AND s.geocomp <> '{known['whole']}')"
        described = ", ".join(c for c in columns if c not in _IDENTITY and c not in self._facts.get("revised", ()))
        counts = db.execute(
            f"""SELECT (SELECT count(*) FROM {source}), (SELECT count(*) FROM area), (SELECT count(DISTINCT area_no) FROM area),
                       (SELECT count(DISTINCT file_no) FROM area), (SELECT count(*) FROM area WHERE geoid IS NULL),
                       (SELECT count(*) FROM area s JOIN area n ON n.geoid = s.geoid AND n.file_no = 0 WHERE s.file_no > 0 AND NOT {wrong} AND hash({', '.join('s.' + c for c in described.split(', '))})
                          <> hash({', '.join('n.' + c for c in described.split(', '))}))""").fetchone()
        assert counts is not None
        if counts[0] != counts[1] or counts[1] != counts[2] or counts[3] != len(self.places) or counts[4] or counts[5]:
            raise DamagedFileError(f"area lists: {counts[0]} lines, {counts[1]} from known files, {counts[2]} different, {counts[3]} files, "
                                   f"{counts[4]} unreadable, {counts[5]} described differently by the nation and a state")
        if db.execute(f"SELECT count(*) FROM area WHERE logrecno::INTEGER >= {beyond - first}").fetchone()[0]:  # type: ignore[index]
            raise DamagedFileError(f"area lists: a line number of {beyond - first:,} or more does not fit the area numbers")
        if self.census.redistricting:
            self._match_census_areas(conn, db, work)
        else:
            self._find_census_areas(conn, db, described)
        if absent := self._facts.get("not_in_states"):
            levels = ", ".join(repr(level) for level in absent["levels"])
            every, fewer = db.execute(f"SELECT count(*), count(*) FILTER (WHERE file_no = 0 OR sumlev NOT IN ({levels})) FROM area").fetchone()  # type: ignore[misc]
            self._lines = {part: fewer if part in absent["parts"] else every for part in range(1, self.census.zip_per_part + 1)}
        db.execute("CREATE TABLE keep AS SELECT area_no, geoid, stusab, logrecno, pop100::DOUBLE AS pop100, hu100::DOUBLE AS hu100, twin, file_no > 0 AND wrong AS wrong FROM "
                   f"(SELECT a.*, coalesce(c.area_no, CASE WHEN a.file_no > 0 THEN n.area_no END) AS twin, {wrong.replace('s.', 'a.')} AS wrong FROM area a "
                   "LEFT JOIN (SELECT geoid, area_no FROM area WHERE file_no = 0) n ON n.geoid = a.geoid LEFT JOIN census c ON c.geoid = a.geoid)")  # a condition on ``a`` inside ON is quadratic
        kept, repeated, self._corrected, alone = db.execute(  # type: ignore[misc]
            "SELECT count(*) FILTER (WHERE twin IS NULL), count(twin) FILTER (WHERE NOT wrong), count(twin) FILTER (WHERE wrong), "
            "count(*) FILTER (WHERE wrong AND twin IS NULL) FROM keep").fetchone()
        if alone:
            raise DamagedFileError(f"area lists: {alone} areas that the state files get wrong are missing from the national file")
        self._store_areas(conn, db, work, columns, int(kept))
        db.execute("DROP TABLE area")
        return int(kept), int(repeated)

    def _store_areas(self, conn: Connection[Any], db: duckdb.DuckDBPyConnection, work: Path, columns: list[str], kept: int) -> None:
        """Write the areas of ``keep`` that no other file has, unless they are already held, and prove them against the file."""
        stored = conn.execute(f"SELECT count(*) AS n FROM fact.decennial_area WHERE {self._own}").fetchone()  # type: ignore[arg-type]
        if stored and stored["n"] != kept:
            self._report(f"{self.year}: storing {kept:,} areas")
            conn.execute(f"DELETE FROM fact.decennial_area WHERE {self._own}")  # type: ignore[arg-type]
            # COPY takes a backslash for a control character, and Missouri has voting districts such as "JOPLIN 1 \ JOPLIN 8". Written double, it comes back double, so the proof below holds.
            cells = ", ".join(f"a.{c}" if c in AREA_NUMBERS else f"replace(a.{c}, '\\', '\\\\')" for c in columns)
            chosen = f"SELECT a.area_no, a.artifact, {cells} FROM area a JOIN keep k USING (area_no) WHERE k.twin IS NULL ORDER BY 1"
            path = work / "areas.txt"
            db.execute(f"COPY ({chosen}) TO '{path}' (FORMAT csv, HEADER false, DELIMITER '|', QUOTE '', ESCAPE '', NULLSTR '')")
            names = ["area_no", "source_artifact_id", *columns]
            conn.execute(f"ALTER TABLE fact.decennial_area ALTER COLUMN census_year SET DEFAULT {self.year}")  # type: ignore[arg-type]
            self._copy_in(conn, f"COPY fact.decennial_area ({', '.join(names)}) FROM STDIN (DELIMITER '|', NULL '')", path)
            conn.execute("ALTER TABLE fact.decennial_area ALTER COLUMN census_year DROP DEFAULT")
            kinds = {name: "DOUBLE" if name in AREA_NUMBERS else "VARCHAR" for name in names} | {"area_no": "INTEGER"}
            before = self._sum(db, [str(path)], kinds)
            self._copy_out(conn, f"COPY (SELECT {', '.join(names)} FROM fact.decennial_area WHERE {self._own}) TO STDOUT (DELIMITER '|', NULL '')", path)
            if before != self._sum(db, [str(path)], kinds) or before[0] != kept:
                raise RuntimeError("the stored areas differ from the files; nothing was kept")
            path.unlink()
            conn.commit()
            conn.execute("ANALYZE fact.decennial_area")

    def _find_census_areas(self, conn: Connection[Any], db: duckdb.DuckDBPyConnection, described: str) -> None:
        """For the districts of a later Congress: which areas the census already holds. Every state must be one of them, and all must be described alike."""
        db.execute("CREATE TABLE census (geoid VARCHAR, area_no INTEGER)")
        if not self.census.congress:
            return
        columns = described.split(", ")
        found = {row[0]: row[1:] for row in db.execute(f"SELECT geoid, {described} FROM area").fetchall()}
        repeated = conn.execute(f"SELECT area_no, {described} FROM fact.decennial_area WHERE census_year = {self.year} AND mod(area_no, 10000000) < 5000000 "  # type: ignore[arg-type]
                                "AND geoid = ANY(%s)", (list(found),)).fetchall()
        def alike(name: str, held: Any, printed: str | None) -> bool:
            return float(held) == float(printed) if name in AREA_NUMBERS and held is not None and printed else held == printed

        different = [row["geoid"] for row in repeated if not all(alike(name, row[name], text) for name, text in zip(columns, found[row["geoid"]], strict=True))]
        states = {f"0400000US{number:02d}" for number in self.places.values()}
        if different or states - {row["geoid"] for row in repeated}:
            raise DamagedFileError(f"area lists: {len(different)} areas described differently than in the census ({', '.join(different[:5])}), "
                                   f"{len(states - {row['geoid'] for row in repeated})} states not found in it")
        db.executemany("INSERT INTO census VALUES (?, ?)", [(row["geoid"], row["area_no"]) for row in repeated])

    def _match_census_areas(self, conn: Connection[Any], db: duckdb.DuckDBPyConnection, work: Path) -> None:
        """For the redistricting file: the same areas of the census. Its blocks have a level of their own (750), and every block and every area of the nation must be found."""
        path, columns = work / "census.txt", ["geoid", "area_no", *_LASTING]
        self._report(f"{self.year}: comparing the areas with the census")
        self._copy_out(conn, f"COPY (SELECT {', '.join(columns)} FROM fact.decennial_area WHERE census_year = {self.year} AND mod(area_no, 10000000) < 5000000) "
                             "TO STDOUT (DELIMITER '|', NULL '')", path)
        kinds = {name: "BIGINT" if name in AREA_NUMBERS or name == "area_no" else "VARCHAR" for name in columns}
        same = " AND ".join(f"a.{name}{'::BIGINT' if name in AREA_NUMBERS else ''} IS NOT DISTINCT FROM h.{name}" for name in _LASTING)
        db.execute(f"CREATE TABLE census AS SELECT a.geoid, h.area_no, bool_and({same}) AS alike FROM (SELECT *, CASE sumlev WHEN '750' THEN '100' || substr(geoid, 4) ELSE geoid END AS known "
                   f"FROM area) a JOIN {self._reader([str(path)], kinds)} h ON h.geoid = a.known GROUP BY ALL")  # one line for a state, which the nation and its own file both list
        path.unlink()
        different, absent = db.execute(  # type: ignore[misc]
            "SELECT (SELECT count(*) FROM census WHERE NOT alike), (SELECT count(*) FROM area a LEFT JOIN census c USING (geoid) "
            "WHERE c.geoid IS NULL AND (a.file_no = 0 OR a.sumlev IN ('750', '040', '050', '140', '150')))").fetchone()
        if different or absent:
            raise DamagedFileError(f"area lists: {different} areas described differently than in the census, {absent} blocks or other areas not found in it")

    def _compare_areas(self, conn: Connection[Any], db: duckdb.DuckDBPyConnection, table: CensusTable, work: Path) -> None:
        """For the redistricting file: every figure of every area that the census holds too must be the same there."""
        name = SAME_IN_CENSUS[table.table_id]
        held = conn.execute("SELECT table_key, field_count FROM fact.decennial_table WHERE census_year = %s AND product = %s AND table_id = %s",
                            (self.year, CENSUSES[self.year].product, name)).fetchone()
        assert held is not None
        path = work / "census.txt"
        self._copy_out(conn, f"COPY (SELECT concat_ws('|', area_no, array_to_string(figures, '|', '.')) FROM fact.decennial_value WHERE table_key = {held['table_key']}) TO STDOUT", path)
        cells = [f"h{n}" for n in range(1, held["field_count"] + 1)]
        # P18 has the total, then for each sex a total and three ages of ten lines: a total and the nine lines that P5 has below its own total.
        known = cells if name != "P18" else ["h1", *("+".join(f"h{first + n}" for first in (3, 13, 23, 34, 44, 54)) for n in range(1, 10))]
        if len(known) != len(table.columns):
            raise DamagedFileError(f"{table.table_id}: {len(table.columns)} figures, but table {name} of the census gives {len(known)}")
        source = self._reader([str(path)], {"area_no": "INTEGER"} | dict.fromkeys(cells, "DOUBLE"), ", nullstr = '.'")
        same = " AND ".join(f"nullif(p.{mine}, '.')::DOUBLE IS NOT DISTINCT FROM {theirs}" for mine, theirs in zip(table.columns, known, strict=True))
        shared, equal = db.execute(f"SELECT count(p.twin), count(*) FILTER (WHERE h.area_no IS NOT NULL AND {same}) FROM part p LEFT JOIN {source} h ON h.area_no = p.twin "  # type: ignore[misc]
                                   "WHERE p.twin IS NOT NULL").fetchone()
        path.unlink()
        if shared != equal:
            raise DamagedFileError(f"{table.table_id}: {shared - equal} of {shared} areas whose figures differ from table {name} of the census")

    def _compare_with_census(self, conn: Connection[Any], db: duckdb.DuckDBPyConnection, table: CensusTable) -> None:
        """Every figure of an area that the census holds too must be the same there."""
        cells = ", ".join(f"nullif({column}, '.')::DOUBLE" for column in table.columns)
        printed = {row[0]: list(row[1:]) for row in db.execute(f"SELECT twin, {cells} FROM part WHERE twin IS NOT NULL").fetchall()}
        held = {row["area_no"]: row["figures"] for row in conn.execute(
            "SELECT area_no, figures FROM fact.decennial_value WHERE table_key = %s AND area_no = ANY(%s)", (table.key - self.census.shift * 100_000, list(printed)))}
        if printed != held:
            raise DamagedFileError(f"{table.table_id}: {sum(held.get(area) != figures for area, figures in printed.items())} areas whose figures differ from the census")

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

    def _printed_part(self, part: int) -> int:
        """The number that a file part states of itself."""
        return part

    @traced()
    def _read_part(self, db: duckdb.DuckDBPyConnection, part: int, group: list[CensusTable], work: Path, title: str) -> dict[int, tuple[int, int]]:
        """Read one part of every file, test it, and checksum each of its tables for the later proof."""
        self._report(f"{title}, reading {len(self.places)} files")
        paths = self._extract(f"{part:05d}", work)
        cells = [column for table in group for column in table.columns]
        source = self._reader(paths, dict.fromkeys(_IDENTITY, "VARCHAR") | dict.fromkeys(cells, "VARCHAR"), separator=self.census.separator)
        db.execute(f"CREATE TABLE part AS SELECT k.area_no, k.twin, k.wrong, k.geoid, s.cifsn, {', '.join('s.' + c for c in cells)} "
                   f"FROM {source} s JOIN keep k USING (stusab, logrecno)")
        known = self._facts.get("median_pairs") or {"tables": (), "pairs": ()}
        shared = [column for table in group if table.table_id not in (*self._facts.get("national_only", ()), *known["tables"]) for column in table.columns]
        tests = [f"hash({', '.join('s.' + c for c in shared)}) = hash({', '.join('n.' + c for c in shared)})"] if shared else []
        pairs = ", ".join(f"('{state}', '{nation}')" for state, nation in known["pairs"])
        tests += [f"(s.{c} IS NOT DISTINCT FROM n.{c} OR coalesce((s.{c}, n.{c}) IN ({pairs}), false))" for table in group if table.table_id in known["tables"] for c in table.columns]
        same = " AND ".join(tests) or "true"
        totals = [f"count(*) FILTER (WHERE p.{t.columns[0]}::DOUBLE IS DISTINCT FROM k.{t.total})" for t in group if t.total]
        found = db.execute(
            f"""SELECT (SELECT count(*) FROM {source}), (SELECT count(*) FROM part), (SELECT count(DISTINCT area_no) FROM part),
                       (SELECT count(*) FROM part WHERE cifsn::INTEGER <> {self._printed_part(part)}),
                       (SELECT count(*) FROM part s LEFT JOIN part n ON n.area_no = s.twin WHERE s.twin IS NOT NULL AND NOT s.wrong AND {not self.census.repeats} AND ({same}) IS NOT TRUE)""").fetchone()
        assert found is not None
        if found[0] != found[1] or found[1] != found[2] or not found[0] or found[3] or found[4]:
            raise DamagedFileError(f"part {part}: {found[0]} lines, {found[1]} of listed areas, {found[2]} different, {found[3]} from another part, "
                                   f"{found[4]} areas whose figures differ between the nation and a state")
        if found[0] != self._lines.get(part, found[0]):
            raise DamagedFileError(f"part {part}: {found[0]} lines, but the lists of areas and parts promise {self._lines[part]}")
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
        if self.census.redistricting:
            self._compare_areas(conn, db, table, work)
        elif self.census.congress:
            self._compare_with_census(conn, db, table)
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
