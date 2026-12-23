"""Census survey records (ACS public use microdata): every person and home, 2000 onward, in typed tables.

One year at a time: the national file plus Puerto Rico's, downloaded if not already kept, copied into
``fact.acs_pums_person`` and ``fact.acs_pums_housing``, then read back and compared with the source value by
value before anything is committed. The state files repeat the national file and are not read.

2020 has no standard one-year file. The publisher's one-year file with experimental weights covers the
states; Puerto Rico's 2020 records exist only in the 2016-2020 file and carry five-year weights
(``fact.acs_pums_file.weight_basis`` says which).
"""

from __future__ import annotations

import csv
import io
import re
import shutil
import tempfile
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import duckdb
from psycopg import Connection, sql

from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..files import DamagedFileError, Member, members
from ..models.survey_records import key_columns, value_columns
from ..providers.census import remote_entry
from ..repositories.artifacts import current_artifacts
from ..spans import traced
from .bulk import ArtifactSpec, download_retrying
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "census.acs_housing_archive"
ROOT_URL = "https://www2.census.gov/programs-surveys/acs/"
YEARS = tuple(range(2000, 2025))
FREE_SPACE_FLOOR = 300 * GiB
#: Files whose control totals the publisher named irregularly; 2000-2002 and 2020 have none.
CONTROL_FILES = {2006: "pums_estimates06.csv", 2007: "controlcounts.csv"}
NO_CONTROL_TOTALS = frozenset({2000, 2001, 2002, 2020})
#: The person number was called PORDER in 2000.
RENAMED = {"porder": "sporder"}
_BLANK = re.compile(rb"(?<=,) +(?=,|\r?\n|$)")
#: 2007 prints the insurance cost 10000, the highest its dictionary allows, as 01E4 for 334 homes.
_SHORTHAND = re.compile(rb',"?[0-9]+E[0-9]+"?(?=,|\r?\n|$)')
_BATCH = 4_000


@dataclass(frozen=True)
class SourceFile:
    """One published ZIP and what to take from it."""

    url: str
    record_type: str
    weight_basis: str = "one_year"
    serial_prefix: str = ""


def source_files(year: int) -> list[SourceFile]:
    """The files that together hold every record of ``year`` once."""
    if year not in YEARS:
        raise ValueError(f"survey records are published for {YEARS[0]}-{YEARS[-1]}, not {year}")
    kinds = (("h", "housing"), ("p", "person"))
    if year == 2020:
        return [
            SourceFile(f"{ROOT_URL}experimental/2020/data/pums/1-Year/csv_{k}us.zip", name, "one_year_experimental") for k, name in kinds
        ] + [SourceFile(f"{ROOT_URL}data/pums/2020/5-Year/csv_{k}pr.zip", name, "five_year", "2020") for k, name in kinds]
    folder = f"{ROOT_URL}data/pums/{year}/" + ("1-Year/" if year >= 2007 else "")
    areas = ("us", "pr") if year >= 2005 else ("us",)
    return [SourceFile(f"{folder}csv_{k}{area}.zip", name) for area in areas for k, name in kinds]


def control_url(year: int) -> str | None:
    """The publisher's list of totals these files must add up to, or None when it publishes none."""
    if year in NO_CONTROL_TOTALS:
        return None
    return f"{ROOT_URL}tech_docs/pums/estimates/" + CONTROL_FILES.get(year, f"pums_estimates_{year % 100:02d}.csv")


def table_columns(header: list[str], record_type: str) -> list[str]:
    """Database column for each published one; an unknown, repeated or missing key column stops the load."""
    names = [RENAMED.get(name.strip().lower(), name.strip().lower()) for name in header]
    known = value_columns(record_type).keys() | set(key_columns(record_type))
    if unknown := sorted(set(names) - known):
        raise ValueError(f"new {record_type} columns {unknown}: add them to models/survey_records.py and a migration, then rerun")
    if len(set(names)) != len(names) or not set(key_columns(record_type)) <= set(names):
        raise ValueError(f"{record_type} file repeats a column or lacks {key_columns(record_type)}")
    return names


def _published_header(path: Path) -> list[str]:
    with path.open(encoding="latin-1", newline="") as source:
        return next(csv.reader(source), [])


def _written_out(line: bytes, numbers: frozenset[int]) -> bytes:
    """The line with whole numbers in shorthand (01E4) written out, in number columns only; codes stay as printed."""
    cells = next(csv.reader([line.decode("latin-1").rstrip("\r\n")]))
    for at in numbers:
        if found := re.fullmatch(r"([0-9]+)E([0-9])", cells[at].strip()):
            cells[at] = str(int(found[1]) * 10 ** int(found[2]))
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerow(cells)
    return out.getvalue().encode("latin-1")


def _lines(path: Path, prefix: bytes, serial_at: int, serial_prefix: bytes, counted: list[int], numbers: frozenset[int] = frozenset()) -> Iterator[bytes]:
    """File lines ready for COPY: constants in front, space-filled blanks emptied, other years left out."""
    batch: list[bytes] = []
    with path.open("rb") as source:
        next(source)
        for line in source:
            if not line.strip():
                continue
            if serial_prefix and not line.split(b",", serial_at + 1)[serial_at].strip(b'"').startswith(serial_prefix):
                continue
            if b" " in line:
                line = _BLANK.sub(b"", line)
            if b"E" in line and _SHORTHAND.search(line):
                line = _written_out(line, numbers)
            batch.append(prefix + (line if line.endswith(b"\n") else line + b"\n"))
            if len(batch) == _BATCH:
                counted[0] += _BATCH
                yield b"".join(batch)
                batch = []
    counted[0] += len(batch)
    yield b"".join(batch)


@traced()
def copy_member(conn: Connection[Any], path: Path, source: SourceFile, year: int, artifact_id: str) -> int:
    """COPY one unpacked CSV into its year partition and return the number of records."""
    header = _published_header(path)
    names = table_columns(header, source.record_type)
    counted = [0]
    statement = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT csv, FORCE_NULL ({}))").format(
        sql.Identifier("fact", f"acs_pums_{source.record_type}_{year}"),
        sql.SQL(", ").join(map(sql.Identifier, ["source_artifact_id", "survey_year", *names])),
        sql.SQL(", ").join(map(sql.Identifier, names)),
    )
    kinds = value_columns(source.record_type)
    numbers = frozenset(n for n, name in enumerate(names) if kinds.get(name) in ("integer", "smallint"))
    with conn.cursor() as cur:
        with cur.copy(statement) as copy:
            prefix = f"{artifact_id},{year},".encode()
            for block in _lines(path, prefix, names.index("serialno"), source.serial_prefix.encode(), counted, numbers):
                copy.write(block)
        if cur.rowcount != counted[0]:
            raise DamagedFileError(f"{path.name}: {counted[0]} lines became {cur.rowcount} records")
    return counted[0]


@dataclass
class Fingerprint:
    """Order-independent checksum of every column, plus how the publisher printed it."""

    records: int
    columns: dict[str, dict[str, Any]]

    def sums(self) -> dict[str, tuple[int, int]]:
        """(filled values, checksum) of each column that holds any value."""
        return {name: (c["filled"], c["checksum"]) for name, c in self.columns.items() if c["filled"]}

    def __add__(self, other: Fingerprint) -> Fingerprint:
        merged = {
            name: {k: self.columns.get(name, {}).get(k, 0) + other.columns.get(name, {}).get(k, 0) for k in ("filled", "checksum")}
            for name in self.columns.keys() | other.columns.keys()
        }
        return Fingerprint(self.records + other.records, merged)


@traced()
def fingerprint(path: Path, names: list[str], record_type: str, *, header: bool, serial_prefix: str = "", spill: Path) -> Fingerprint:
    """Checksum each column of a CSV, tying every value to its record, with numbers compared as numbers.

    The same function reads the publisher's file and the rows exported from the database, so equal
    results mean every value arrived in the right record and column.
    """
    kinds = value_columns(record_type)
    key = "s.serialno" + ("" if record_type == "housing" else " || '/' || CAST(s.sporder AS INTEGER)")
    parts = ["count(*)"]
    for name in names:
        number = name == "sporder" or kinds.get(name) in ("integer", "smallint")
        value = f"nullif(trim(s.{name}), '')"
        stored = f"CAST(CAST({value} AS BIGINT) AS VARCHAR)" if number else f"CASE WHEN {value} IS NOT NULL THEN s.{name} END"
        parts += [
            f"count({value})", f"coalesce(sum(hash({key} || chr(31) || {stored})), 0)",
            f"count(*) FILTER (WHERE s.{name} <> '' AND trim(s.{name}) = '')",
            f"count(*) FILTER (WHERE regexp_matches({value}, '^-?0[0-9]'))" if number else "0",
            f"min(length({value}))", f"max(length({value}))",
        ]
    columns = "{" + ", ".join(f"'{name}': 'VARCHAR'" for name in names) + "}"
    kept = f"WHERE s.serialno LIKE '{serial_prefix}%'" if serial_prefix else ""
    with duckdb.connect() as db:
        db.execute("SET threads = 4")
        db.execute("SET memory_limit = '4GB'")
        db.execute(f"SET temp_directory = '{spill}'")
        row = db.execute(
            f"SELECT {', '.join(parts)} FROM read_csv(?, auto_detect = false, header = {str(header).lower()}, delim = ',', "
            f"quote = '\"', escape = '\"', columns = {columns}) s {kept}", [str(path)],
        ).fetchone()
    assert row is not None
    fields = ("filled", "checksum", "space_blank", "padded", "min_width", "max_width")
    return Fingerprint(row[0], {name: dict(zip(fields, row[1 + 6 * n : 7 + 6 * n], strict=True)) for n, name in enumerate(names)})


@traced()
def stored_fingerprint(conn: Connection[Any], source: SourceFile, year: int, artifact_id: str, names: list[str], work: Path) -> Fingerprint:
    """Export what the database now holds for one file and checksum it the same way."""
    exported = work / "stored.csv"
    statement = sql.SQL("COPY (SELECT {} FROM {} WHERE source_artifact_id = {}) TO STDOUT (FORMAT csv)").format(
        sql.SQL(", ").join(map(sql.Identifier, names)),
        sql.Identifier("fact", f"acs_pums_{source.record_type}_{year}"), sql.Literal(artifact_id),
    )
    with conn.cursor() as cur, cur.copy(statement) as copy, exported.open("wb") as out:
        for block in copy:
            out.write(block)
    try:
        return fingerprint(exported, names, source.record_type, header=False, spill=work / "spill")
    finally:
        exported.unlink()


def _whole(text: str) -> int | None:
    digits = text.replace(",", "").strip()
    return int(digits) if re.fullmatch(r"-?\d+", digits) else None


def control_totals(path: Path) -> Iterator[tuple[str, str, str, int, int | None, int | None]]:
    """(state, characteristic, state name, estimate, standard error, margin of error) from the publisher's list."""
    with path.open(encoding="latin-1", newline="") as source:
        rows = csv.reader(source)
        next(rows)
        for row in rows:
            if not any(cell.strip() for cell in row):
                continue
            estimate = _whole(row[3])
            if estimate is None:
                raise DamagedFileError(f"{path.name} line {rows.line_num}: estimate {row[3]!r} is not a number")
            errors = [_whole(cell) for cell in row[4:6]] + [None, None]
            yield row[0].strip().zfill(2), " ".join(row[2].split()), row[1].strip(), estimate, errors[0], errors[1]


class SurveyRecordsConnector(BaseConnector):
    """Load one survey year; a year already loaded from the same files is left alone unless ``reload``."""

    source_id = SOURCE_ID

    def __init__(
        self, year: int, *, reload: bool = False, fetch: Callable[..., Path] = download_retrying,
        size: Callable[[str], int | None] = lambda url: remote_entry(url).bytes, report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.year, self.reload, self._fetch, self._size = year, reload, fetch, size
        self._report = report or (lambda text: None)
        self.files = source_files(year)
        self._kept: dict[str, dict[str, Any]] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"survey_year": self.year, "product": "acs_pums"}

    def _find(self) -> None:
        by_url = {row["remote_url"]: row for row in current_artifacts(SOURCE_ID).values()}
        self._kept = {url: row for url, row in by_url.items() if row["local_path"] and Path(row["local_path"]).is_file()}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._find()
        control = control_url(self.year)
        ctx.artifact_urls = tuple(f.url for f in self.files) + ((control,) if control else ())
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        """Refuse to start without room for the files, their unpacked copy, the rows and the free-space floor."""
        sizes = [
            RemoteObject(url, Path(self._kept[url]["local_path"]).stat().st_size if url in self._kept else self._size(url))
            for url in ctx.artifact_urls
        ]
        preview = storage_preview(sizes, stage_multiplier=5.0, database_multiplier=10.0, reserve_bytes=FREE_SPACE_FLOOR)
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        missing = [url for url in ctx.artifact_urls if url not in self._kept]
        for url in missing:
            place = urlparse(url).path
            self._report(f"{self.year}: downloading {Path(place).name}")
            name = f"survey_records/{self.year}/{Path(place).name}"
            self._fetch(ArtifactSpec(SOURCE_ID, f"survey_records:{self.year}:{place}", url, name, metadata={"survey_year": self.year}), attempts=12, backoff_seconds=10)
        if missing:
            self._find()
        return ctx

    def _loaded(self, conn: Connection[Any]) -> bool:
        wanted = {str(self._kept[f.url]["artifact_id"]) for f in self.files}
        rows = conn.execute("SELECT DISTINCT source_artifact_id::text AS id FROM fact.acs_pums_file WHERE survey_year = %s", (self.year,))
        return {row["id"] for row in rows} == wanted

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        with connect() as conn:
            if not self.reload and self._loaded(conn):
                self.result = {"survey_year": self.year, "status": "already loaded"}
                return ctx
            counts = self._replace(conn)
            differences = conn.execute(
                "SELECT state_fips, characteristic, published, held FROM fact.acs_pums_control_comparison "
                "WHERE survey_year = %s AND held <> published ORDER BY 1, 2", (self.year,),
            ).fetchall()
            compared = conn.execute("SELECT count(*) AS n FROM fact.acs_pums_control_comparison WHERE survey_year = %s", (self.year,)).fetchone()
            conn.commit()
        for record_type, count in counts.items():
            run.record_target(f"fact.acs_pums_{record_type}", f"survey_year={self.year}", parsed=count, inserted=count)
        run.record_count = sum(counts.values())
        self.result = {
            "survey_year": self.year, "status": "loaded", **counts, "every_value_matches_source": True,
            "published_totals_compared": compared["n"] if compared else 0, "totals_that_differ": [dict(row) for row in differences],
        }
        return ctx

    def _replace(self, conn: Connection[Any]) -> dict[str, int]:
        """Swap in the year inside the caller's transaction; any difference from the source raises and undoes it."""
        for record_type in ("housing", "person"):
            conn.execute(sql.SQL("TRUNCATE {}").format(sql.Identifier("fact", f"acs_pums_{record_type}_{self.year}")))
        for table in ("acs_pums_file", "acs_pums_column", "acs_pums_control_total"):
            conn.execute(sql.SQL("DELETE FROM {} WHERE survey_year = %s").format(sql.Identifier("fact", table)), (self.year,))
        counts = {"housing": 0, "person": 0}
        runtime = Path(settings.data_root) / "runtime"  # not part of the kept files, and not backed up
        runtime.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=f"survey-{self.year}-", dir=runtime))
        try:
            for source in self.files:
                counts[source.record_type] += self._load_file(conn, source, work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if control := control_url(self.year):
            kept = self._kept[control]
            with conn.cursor() as cur, cur.copy(
                "COPY fact.acs_pums_control_total (survey_year, source_artifact_id, state_fips, characteristic, state_name, "
                "estimate, standard_error, margin_of_error) FROM STDIN"
            ) as copy:
                for row in control_totals(Path(kept["local_path"])):
                    copy.write_row((self.year, kept["artifact_id"], *row))
        return counts

    def _load_file(self, conn: Connection[Any], source: SourceFile, work: Path) -> int:
        kept = self._kept[source.url]
        artifact_id = str(kept["artifact_id"])
        found = members(Path(kept["local_path"]), ".csv")
        if not found:
            raise DamagedFileError(f"{source.url} holds no CSV")
        published = Fingerprint(0, {})
        names: list[str] = []
        for member in found:
            self._report(f"{self.year}: loading {member.name}")
            header, own, total = self._load_member(conn, source, member, artifact_id, work)
            published, names = published + total, names or own
            if set(own) != set(names):
                raise DamagedFileError(f"{source.url}: its parts have different columns")
            self._record(conn, source, member, header, own, total, artifact_id)
        self._report(f"{self.year}: checking every value of {Path(source.url).name}")
        stored = stored_fingerprint(conn, source, self.year, artifact_id, names, work)
        if stored.records != published.records or stored.sums() != published.sums():
            wrong = sorted(n for n in names if stored.sums().get(n) != published.sums().get(n))
            raise RuntimeError(f"{source.url}: stored values differ from the file in {wrong[:10]} ({stored.records} of {published.records} records); nothing was changed")
        return published.records

    def _load_member(self, conn: Connection[Any], source: SourceFile, member: Member, artifact_id: str, work: Path) -> tuple[list[str], list[str], Fingerprint]:
        path = member.copy_to(work / "source.csv")
        header = _published_header(path)
        names = table_columns(header, source.record_type)
        try:
            with ThreadPoolExecutor(1) as reader:  # checksum the file while the database takes it in
                pending = reader.submit(
                    fingerprint, path, names, source.record_type, header=True, serial_prefix=source.serial_prefix, spill=work / "spill"
                )
                copied = copy_member(conn, path, source, self.year, artifact_id)
                total = pending.result()
        finally:
            path.unlink()
        if copied != total.records:
            raise DamagedFileError(f"{member.name}: {copied} records copied, {total.records} in the file")
        return header, names, total

    def _record(self, conn: Connection[Any], source: SourceFile, member: Member, header: list[str], names: list[str], total: Fingerprint, artifact_id: str) -> None:
        conn.execute(
            "INSERT INTO fact.acs_pums_file (survey_year, source_member, record_type, weight_basis, record_count, source_artifact_id) VALUES (%s, %s, %s, %s, %s, %s)",
            (self.year, member.name, source.record_type, source.weight_basis, total.records, artifact_id),
        )
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO fact.acs_pums_column (survey_year, source_member, column_name, published_name, position, filled_count, "
                "space_blank_count, zero_padded, min_width, max_width) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (self.year, member.name, name, header[n].strip(), n + 1, c["filled"], c["space_blank"], c["padded"] > 0, c["min_width"], c["max_width"])
                    for n, name in enumerate(names) for c in [total.columns[name]]
                ],
            )
