"""American Community Survey test counties, 1996-1998: every published home and person.

Census tried the survey out in seven county areas before it went national. The 16 small archives hold fixed-width lines.
Each line is split into typed columns by the database, then rebuilt from those columns and compared with the original
before anything is committed. All three years load together, because one archive carries another year's file: the 1996
New York archive also holds Nebraska's 1997 records, which are used once, as 1997.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from psycopg import Connection, sql

from ..capacity import GiB, RemoteObject, storage_preview
from ..db import connect
from ..files import DamagedFileError, Member, members
from ..models.test_counties import layout
from ..providers.census import remote_entry
from ..repositories.artifacts import current_artifacts
from ..spans import traced
from .bulk import ArtifactSpec, download_retrying
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "census.acs_housing_archive"
ROOT_URL = "https://www2.census.gov/programs-surveys/acs/"
#: The publisher's complete list of archives, read 2026-12-23. No records were published for 1999, only a note.
STATES = {1996: ("FL", "NY", "OR"), 1997: ("FL", "NE", "NY", "OH", "OR", "TX"), 1998: ("FL", "NE", "NY", "OH", "OR", "SC", "TX")}
DICTIONARY_URL = f"{ROOT_URL}tech_docs/pums/data_dict/PUMSDataDict96_98.pdf"
#: Each year's dollar adjustment factor, printed on every home: it tells which survey year a file belongs to.
YEAR_OF_FACTOR = {"1016363": 1996, "1011500": 1997, "1008466": 1998}
FREE_SPACE_FLOOR = 300 * GiB
_LETTER = {"housing": "H", "person": "P"}


def archive_url(year: int, state: str) -> str:
    """Where Census keeps one state's archive of one year."""
    return f"{ROOT_URL}data/pums/{year}/Pums{year % 100}{state}.zip"


@dataclass(frozen=True)
class CountyFile:
    """The homes and people of one state's test county, as printed."""

    year: int
    state: str
    homes: tuple[str, ...]
    people: tuple[str, ...]


def _lines(member: Member, record_type: str) -> tuple[str, ...]:
    """Every line, refused unless it has the published length and record type."""
    width = sum(size for _, _, size, _ in layout(record_type)) + 1
    with member.open() as raw:
        lines = tuple(line.rstrip("\r\n") for line in raw.read().decode("latin-1").split("\n") if line.rstrip("\r\n"))
    for number, line in enumerate(lines, start=1):
        if len(line) != width or line[0] != _LETTER[record_type]:
            raise DamagedFileError(f"{member.name} line {number}: not a {record_type} record of {width} characters")
    if not lines:
        raise DamagedFileError(f"{member.name} is empty")
    return lines


def read_archive(path: Path) -> list[CountyFile]:
    """The home and person files of one archive, paired, with the year and state the records themselves state."""
    found = {member.name.rsplit("/", 1)[-1].upper(): member for member in members(path, ".dat")}
    places = sorted(name.removesuffix("HOUS.DAT") for name in found if name.endswith("HOUS.DAT"))
    if not places or set(found) != {f"{place}{kind}.DAT" for place in places for kind in ("HOUS", "POP")}:
        raise DamagedFileError(f"{path.name}: expected one home and one person file per state, found {sorted(found)}")
    where = {name: slice(start - 1, start - 1 + width) for name, start, width, _ in layout("housing")}
    files = []
    for place in places:
        homes, people = _lines(found[f"{place}HOUS.DAT"], "housing"), _lines(found[f"{place}POP.DAT"], "person")
        stated = {(line[where["adjust98"]], line[where["state"]]) for line in homes}
        if len(stated) != 1 or next(iter(stated))[0] not in YEAR_OF_FACTOR:
            raise DamagedFileError(f"{path.name} {place}: homes name no single known year and state: {sorted(stated)[:3]}")
        factor, state = stated.pop()
        files.append(CountyFile(YEAR_OF_FACTOR[factor], state, homes, people))
    return files


def choose(archives: dict[tuple[int, str], list[CountyFile]]) -> tuple[dict[tuple[int, str], CountyFile], list[str]]:
    """One file per archive, plus the repeats left out. A stray file is dropped only when its own year holds the same one."""
    chosen: dict[tuple[int, str], CountyFile] = {}
    for key, files in archives.items():
        own = [file for file in files if file.year == key[0]]
        if len(own) != 1:
            raise DamagedFileError(f"{key[0]} {key[1]}: expected one file of its own year, found {len(own)}")
        chosen[key] = own[0]
    repeats = []
    for (year, name), files in archives.items():
        for file in files:
            if file.year != year:
                if file not in chosen.values():
                    raise DamagedFileError(f"{year} {name}: holds a {file.year} file of state {file.state} that differs from that year's own")
                repeats.append(f"{year} {name} archive repeats {file.year} state {file.state}")
    return chosen, repeats


def _rebuilt(record_type: str) -> sql.Composed:
    """SQL that prints a stored record exactly as the publisher did."""
    parts: list[sql.Composable] = [sql.Literal(_LETTER[record_type])]
    for name, _, width, number in layout(record_type):
        blank, column = sql.Literal(" " * width), sql.SQL("t.{}").format(sql.Identifier(name))
        if name == "filler":
            parts.append(blank)
        elif number:
            parts.append(sql.SQL("coalesce(CASE WHEN {c} < 0 THEN '-' || lpad((-{c})::text, {less}, '0') ELSE lpad({c}::text, {w}, '0') END, {b})").format(
                c=column, less=sql.Literal(width - 1), w=sql.Literal(width), b=blank))
        else:
            parts.append(sql.SQL("coalesce({}, {})").format(column, blank))
    return sql.SQL(" || ").join(parts)


@traced()
def load_file(conn: Connection[Any], file: CountyFile, artifact_id: str) -> dict[str, int]:
    """Store one state's homes and people; raise unless every rebuilt line equals the original."""
    counts = {}
    for record_type, lines in (("housing", file.homes), ("person", file.people)):
        conn.execute("CREATE TEMP TABLE IF NOT EXISTS county_line (record_number integer PRIMARY KEY, line text NOT NULL)")
        conn.execute("TRUNCATE county_line")
        with conn.cursor() as cur, cur.copy("COPY county_line FROM STDIN") as copy:
            for row in enumerate(lines, start=1):
                copy.write_row(row)
        table = sql.Identifier("fact", f"acs_test_county_{record_type}")
        fields = [field for field in layout(record_type) if field[0] not in ("filler", "state")]
        values = [
            sql.SQL("nullif(btrim(substr(line, {}, {})), ''){}").format(sql.Literal(start), sql.Literal(width), sql.SQL("::integer" if number else ""))
            for _, start, width, number in fields
        ]
        conn.execute(sql.SQL("INSERT INTO {} (survey_year, state, record_number, source_artifact_id, {}) SELECT %s, %s, record_number, %s, {} FROM county_line").format(
            table, sql.SQL(", ").join(sql.Identifier(name) for name, *_ in fields), sql.SQL(", ").join(values)), (file.year, file.state, artifact_id))
        conn.execute(sql.SQL("ANALYZE county_line, {}").format(table))  # without counts the comparisons below look up rows one by one
        wrong = conn.execute(sql.SQL(
            "SELECT count(*) AS n, min(record_number) AS first FROM county_line l FULL JOIN (SELECT * FROM {} WHERE survey_year = %s AND state = %s) t "
            "USING (record_number) WHERE l.line IS DISTINCT FROM ({})").format(table, _rebuilt(record_type)), (file.year, file.state)).fetchone()
        assert wrong is not None
        if wrong["n"]:
            raise RuntimeError(f"{file.year} state {file.state}: {wrong['n']} {record_type} records differ from the file, first line {wrong['first']}; nothing was changed")
        counts[record_type] = len(lines)
    uneven = conn.execute(
        "SELECT count(*) AS n FROM fact.acs_test_county_housing h LEFT JOIN (SELECT serialno, count(*) AS people FROM fact.acs_test_county_person "
        "WHERE survey_year = %s AND state = %s GROUP BY 1) p USING (serialno) WHERE survey_year = %s AND state = %s AND coalesce(h.persons, 0) <> coalesce(p.people, 0)",
        (file.year, file.state, file.year, file.state),
    ).fetchone()
    if uneven and uneven["n"]:
        raise RuntimeError(f"{file.year} state {file.state}: {uneven['n']} homes state another number of people than the file holds; nothing was changed")
    return counts


class TestCountiesConnector(BaseConnector):
    """Load all test-county records; nothing changes when the same files are already loaded, unless ``reload``."""

    __test__ = False  # the name is not a pytest class
    source_id = SOURCE_ID

    def __init__(
        self, *, reload: bool = False, fetch: Callable[..., Path] = download_retrying,
        size: Callable[[str], int | None] = lambda url: remote_entry(url).bytes, report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.reload, self._fetch, self._size = reload, fetch, size
        self._report = report or (lambda text: None)
        self.archives = {(year, state): archive_url(year, state) for year, states in STATES.items() for state in states}
        self._kept: dict[str, dict[str, Any]] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"product": "acs_test_counties", "survey_years": list(STATES)}

    def _find(self) -> None:
        rows = current_artifacts(SOURCE_ID).values()
        self._kept = {row["remote_url"]: row for row in rows if row["local_path"] and Path(row["local_path"]).is_file()}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._find()
        ctx.artifact_urls = (*self.archives.values(), DICTIONARY_URL)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        """Refuse to start without room for the files and rows above the free-space floor."""
        sizes = [RemoteObject(url, Path(self._kept[url]["local_path"]).stat().st_size if url in self._kept else self._size(url)) for url in ctx.artifact_urls]
        preview = storage_preview(sizes, stage_multiplier=5.0, database_multiplier=30.0, reserve_bytes=FREE_SPACE_FLOOR)
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        missing = [url for url in ctx.artifact_urls if url not in self._kept]
        for url in missing:
            name = url.rsplit("/", 1)[1]
            self._report(f"downloading {name}")
            self._fetch(ArtifactSpec(SOURCE_ID, f"test_counties:{name}", url, f"test_counties/{name}", metadata={"product": "acs_test_counties"}), attempts=12, backoff_seconds=10)
        if missing:
            self._find()
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        ids = {key: str(self._kept[url]["artifact_id"]) for key, url in self.archives.items()}
        with connect() as conn:
            held = conn.execute("SELECT DISTINCT source_artifact_id::text AS id FROM fact.acs_test_county_housing").fetchall()
            if not self.reload and {row["id"] for row in held} == set(ids.values()):
                self.result = {"status": "already loaded"}
                return ctx
            chosen, repeats = choose({key: read_archive(Path(self._kept[url]["local_path"])) for key, url in self.archives.items()})
            conn.execute("DELETE FROM fact.acs_test_county_housing")  # people go with their homes
            totals = {"housing": 0, "person": 0}
            for key, file in chosen.items():
                self._report(f"{key[0]} {key[1]}: loading and checking")
                for record_type, count in load_file(conn, file, ids[key]).items():
                    totals[record_type] += count
            conn.commit()
        for record_type, count in totals.items():
            run.record_target(f"fact.acs_test_county_{record_type}", "1996-1998", parsed=count, inserted=count)
        run.record_count = sum(totals.values())
        self.result = {"status": "loaded", "files": len(chosen), **totals, "every_line_matches_source": True, "repeats_left_out": repeats}
        return ctx
