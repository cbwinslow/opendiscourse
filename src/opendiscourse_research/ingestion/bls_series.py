"""Load whole BLS surveys from their bulk files: every series, code and value (ADR 0016).

Each folder of ``download.bls.gov/pub/time.series`` is one survey: ``xx.series`` describes the series, ``xx.data.*`` and ``xx.aspect``
hold values, and the short files explain the codes. The files are plain text and up to 4.5 GB each; they are kept packed. DuckDB reads
them, so a survey of 50 million series needs little memory. A survey is replaced as a whole in one transaction, which ends only when
the stored rows equal the files.
"""

from __future__ import annotations

import gzip
import re
import shutil
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Any

import duckdb
import httpx
import yaml
from psycopg import Connection
from psycopg.types.json import Jsonb

from ..artifact_storage import file_checksum, retain_artifact_bytes, retained_path
from ..capacity import free_space_floor
from ..config import PROJECT_ROOT, settings
from ..db import connect
from ..files import DamagedFileError
from ..providers import bls_files
from ..repositories.artifacts import current_artifacts
from ..repositories.compression import (
    Layout,
    clear_keys,
    compress_range,
    prepare,
    write_direct,
)
from ..repositories.legislation import register_artifact
from ..spans import traced
from .bulk import data_root
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "bls.time_series"
#: Numbers set apart for each survey, and series in one compressed range.
SPAN = 1_000_000_000
RANGE = 1_000_000
SERIES = Layout("fact", "bls_series", "series_no", RANGE, "", "series_no", direct=True, key_type="bigint")
VALUES = Layout("fact", "bls_value", "series_no", RANGE, "", "series_no, year, period", direct=True, key_type="bigint")
ASPECTS = Layout("fact", "bls_aspect", "series_no", RANGE, "", "series_no, year, period, aspect_type", direct=True, key_type="bigint")
_COLUMNS = {
    "bls_series": ("series_no", "series_id", "title", "codes", "notes", "begin_year", "begin_period", "end_year", "end_period"),
    "bls_value": ("series_no", "year", "period", "value", "notes"),
    "bls_aspect": ("series_no", "year", "period", "aspect_type", "value", "value_text", "notes"),
}
_DESCRIBED = ("footnote_codes", "begin_year", "begin_period", "end_year", "end_period")
#: Two old bargaining surveys print three marks instead of footnote codes; they are kept in the notes under their own names.
_MARKS = ("cont_break", "status", "footnote_exists")
_LISTING = re.compile(r'(\d+/\d+/\d{4})\s+(\d+:\d+ [AP]M)\s+(<dir>|&lt;dir&gt;|\d+)\s+<A HREF="[^"]*">([^<]+)<', re.IGNORECASE)
_NOT_CODES = {"contacts", "txt", "message", "maperrors", "readme", "map_info", "areamaps"}


@lru_cache(maxsize=1)
def surveys() -> dict[str, dict[str, Any]]:
    """The saved list of surveys: letters, number and title."""
    return yaml.safe_load((PROJECT_ROOT / "inventory" / "bls_surveys.yaml").read_text(encoding="utf-8"))["surveys"]


@dataclass(frozen=True)
class Published:
    """A file as the folder page lists it."""

    name: str
    size: int
    changed: str


def listed(page: str) -> list[Published]:
    """The files on a folder page; folders inside it are left out."""
    return [Published(name, int(size), f"{day} {clock}") for day, clock, size, name in _LISTING.findall(page) if size.isdigit()]


def use_of(survey: str, name: str) -> str:
    """What a file is for: series, value, aspect, code, or kept."""
    rest = name[len(survey) + 1:].lower() if name.lower().startswith(f"{survey}.") else ""
    if rest in ("series", "aspect"):
        return rest
    if re.match(r"data(\.|$)", rest) and rest != "data.type":  # hs.data.type and sh.data.type list the kinds of data
        return "value"
    return "kept" if not rest or rest in _NOT_CODES or rest.startswith("old.") or rest.endswith((".tar", ".txt")) else "code"


def _open(path: Path) -> Iterator[str]:
    """Lines of a kept text file, as UTF-8 or, where it is not that, as Latin-1."""
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    return iter(text.splitlines())


def read_codes(survey: str, name: str, path: Path) -> list[tuple[Any, ...]] | None:
    """Rows of ``fact.bls_code`` for one short file, or None when it is not a list of codes."""
    lines = [line.split("\t") for line in _open(path) if line.strip()]
    if not lines or len(lines[0]) < 2 or not all(re.fullmatch(r"[A-Za-z][\w. ]*", cell.strip()) for cell in lines[0] if cell.strip()):
        return None
    header = [cell.strip().lower() for cell in lines[0]]
    kind = name[len(survey) + 1:].lower().replace(".", "_")
    code = next((n for n, c in enumerate(header) if c in (f"{kind}_code", kind)), 0)
    title = next((n for n, c in enumerate(header) if n != code and c.endswith(("_name", "_text", "_title", "month"))), 1 if code == 0 else 0)
    rows = []
    for number, cells in enumerate(lines[1:], start=1):
        cells = [cell.strip() for cell in cells]
        cells += [""] * (len(header) - len(cells))
        more = {(header[n] if n < len(header) else "") or f"column_{n + 1}": cells[n] for n in range(len(cells)) if n not in (code, title) and cells[n]}
        rows.append((survey, kind, number, cells[code] or None, cells[title] or None, Jsonb(more) if more else None))
    return rows


def _header(survey: str, path: Path, work: Path) -> tuple[list[str], Path]:
    """Column names of a table file, and the file to read. In ``cc.series`` alone the header runs into the first line; a mended copy is read from ``work``."""
    with (gzip.open(path, "rb") if path.suffix == ".gz" else path.open("rb")) as raw:
        first = raw.readline().decode("latin-1").rstrip("\r\n")
        names = [cell.strip().lower() for cell in first.split("\t")]
        joined = re.fullmatch(r"(.*\tend_period)(CCU\w.*)", first, re.IGNORECASE) if survey == "cc" else None
        if joined is None:
            return names, path
        mended = work / "mended.series"
        with mended.open("wb") as out:
            out.write(f"{joined[1]}\r\n{joined[2]}\r\n".encode("latin-1"))
            shutil.copyfileobj(raw, out, 1 << 20)
    return [cell.strip().lower() for cell in joined[1].split("\t")], mended


def _number(printed: str) -> str:
    """SQL that turns a printed number into PostgreSQL's own spelling of it and refuses anything else; a dash or nothing is NULL.

    ``nc`` prints a dollar sign before every wage; it is the unit, not part of the number.
    """
    text = f"regexp_replace({printed}, '^[$]', '')"
    clean = f"regexp_replace(regexp_replace({text}, '^(-?)\\.', '\\10.'), '^(-?)0+([0-9])', '\\1\\2')"
    return (f"CASE WHEN {text} IN ('', '-') THEN NULL WHEN regexp_full_match({text}, '-?([0-9]+([.][0-9]+)?|[.][0-9]+)') "
            f"THEN CASE WHEN regexp_full_match({text}, '-[0.]+') THEN substr({clean}, 2) ELSE {clean} END ELSE error('not a number: ' || {text}) END")


class SurveyFiles:
    """The table files of one survey, read into a DuckDB file inside ``work`` as the rows to store."""

    def __init__(self, survey: str, work: Path) -> None:
        self.survey, self.work = survey, work
        self.first = surveys()[survey]["number"] * SPAN
        self.codes: list[str] = []
        self.lines: dict[str, int] = {}
        self.db = duckdb.connect(str(work / "survey.duckdb"))
        self.db.execute("SET threads = 4")
        self.db.execute("SET memory_limit = '6GB'")
        self.db.execute("SET preserve_insertion_order = false")
        self.db.execute(f"SET temp_directory = '{work / 'spill'}'")

    def close(self) -> None:
        self.db.close()

    def _read(self, name: str, path: Path, wanted: str, select: Callable[[list[str]], str]) -> None:
        """Append the lines of one file to ``wanted``; a line with more or fewer entries than the header stops the load."""
        names, path = _header(self.survey, path, self.work)
        if name == f"{self.survey}.series":
            names = surveys()[self.survey].get("series_columns") or names
        if len(set(names)) != len(names):
            raise DamagedFileError(f"{name}: a column name occurs twice")
        columns = "{" + ", ".join(f"'{n}': 'VARCHAR'" for n in names) + "}"
        chosen = select(names)
        exists = self.db.execute("SELECT 1 FROM duckdb_tables() WHERE table_name = ?", [wanted]).fetchone()
        for encoding in ("utf-8", "latin-1"):
            source = (f"read_csv('{str(path).replace(chr(39), chr(39) * 2)}', auto_detect = false, header = false, skip = 1, delim = '\t', quote = '', escape = '', "
                      f"nullstr = '\x01', encoding = '{encoding}', columns = {columns})")
            query = f"SELECT {chosen} FROM {source} WHERE trim(series_id) <> ''"
            try:
                found = self.db.execute(f"INSERT INTO {wanted} {query}" if exists else f"CREATE TABLE {wanted} AS {query}").fetchone()
            except duckdb.Error as exc:
                if encoding == "utf-8" and "utf-8" in str(exc).lower():
                    continue
                raise DamagedFileError(f"{name}: {str(exc).splitlines()[0][:300]}") from exc
            assert found is not None
            self.lines[name] = int(found[0])
            return

    def _series(self, names: list[str]) -> str:
        if missing := {"series_id", *_DESCRIBED[1:]} - set(names):
            raise DamagedFileError(f"{self.survey}.series: no column {', '.join(sorted(missing))}")
        title = next((n for n in ("series_title", "series_name") if n in names), None)
        codes = [n for n in names if n not in ("series_id", title, "empty", *_DESCRIBED)]
        self.codes = [n.removesuffix("_code") for n in codes]
        if any("\x1f" in c for c in self.codes):
            raise DamagedFileError(f"{self.survey}.series: unreadable column names")
        text = {n: f"nullif(trim({n}), '')" for n in names}
        first = "CASE WHEN trim(empty) <> '' THEN error('an entry in the empty column') ELSE trim(series_id) END" if "empty" in names else "trim(series_id)"
        return (f"{first} AS series_id, {text[title] if title else 'NULL::VARCHAR'} AS title, "
                f"[{', '.join(f'trim({n})' for n in codes)}]::VARCHAR[] AS codes, {text.get('footnote_codes', 'NULL::VARCHAR')} AS notes, "
                f"{text['begin_year']}::SMALLINT AS begin_year, {text['begin_period']} AS begin_period, {text['end_year']}::SMALLINT AS end_year, {text['end_period']} AS end_period")

    def _values(self, names: list[str]) -> str:
        known = {"series_id", "year", "period", "value"}
        if set(names) == known | {"footnote_codes"}:
            notes = "nullif(trim(footnote_codes), '')"
        elif set(names) == known | set(_MARKS):
            notes = " || ' ' || ".join(f"'{n}=' || trim({n})" for n in _MARKS)
        else:
            raise DamagedFileError(f"{self.survey}: a value file has unexpected columns {names}")
        return f"trim(series_id) AS series_id, trim(year)::SMALLINT AS year, trim(period) AS period, {_number('trim(value)')} AS value, {notes} AS notes"

    def _aspects(self, names: list[str]) -> str:
        if set(names) != {"series_id", "year", "period", "aspect_type", "value", "footnote_codes"}:
            raise DamagedFileError(f"{self.survey}.aspect has unexpected columns {names}")
        number = "regexp_full_match(trim(value), '-?([0-9]+([.][0-9]+)?|[.][0-9]+)|-|')"
        return (f"trim(series_id) AS series_id, trim(year)::SMALLINT AS year, trim(period) AS period, trim(aspect_type) AS aspect_type, "
                f"CASE WHEN {number} THEN {_number('trim(value)')} END AS value, CASE WHEN NOT {number} THEN trim(value) END AS value_text, nullif(trim(footnote_codes), '') AS notes")

    @traced()
    def read(self, files: dict[str, Path]) -> dict[str, int]:
        """Read, number and compare everything. Returns the counts of what will be stored."""
        self._read(f"{self.survey}.series", files[f"{self.survey}.series"], "raw_series", self._series)
        for name, path in sorted(files.items()):
            if use_of(self.survey, name) == "value":
                self._read(name, path, "raw_value", self._values)
            elif use_of(self.survey, name) == "aspect":
                self._read(name, path, "raw_aspect", self._aspects)
        if "raw_value" not in {row[0] for row in self.db.execute("SELECT table_name FROM duckdb_tables()").fetchall()}:
            raise DamagedFileError(f"{self.survey}: the folder has no value file")
        extra = {"raw_value": (), "raw_aspect": ("aspect_type",)}
        if f"{self.survey}.aspect" not in files:
            self.db.execute("CREATE TABLE raw_aspect AS SELECT ''::VARCHAR AS series_id, 0::SMALLINT AS year, ''::VARCHAR AS period, ''::VARCHAR AS aspect_type, NULL::VARCHAR AS value, "
                            "NULL::VARCHAR AS value_text, NULL::VARCHAR AS notes WHERE false")
        db = self.db
        db.execute("CREATE TABLE described AS SELECT DISTINCT * FROM raw_series")
        db.execute("DROP TABLE raw_series")
        self._once("described", ("series_id",))
        db.execute("CREATE TABLE number AS SELECT series_id, "
                   f"{self.first} + row_number() OVER (ORDER BY series_id) - 1 AS series_no FROM (SELECT series_id FROM described UNION SELECT series_id FROM raw_value UNION SELECT series_id FROM raw_aspect)")
        db.execute("CREATE TABLE bls_series AS SELECT n.series_no, n.series_id, d.title, d.codes, d.notes, d.begin_year, d.begin_period, d.end_year, d.end_period "
                   "FROM number n LEFT JOIN described d USING (series_id)")
        for raw, more in extra.items():
            table = raw.replace("raw", "bls")
            db.execute(f"CREATE TABLE {table} AS SELECT DISTINCT n.series_no, r.* EXCLUDE (series_id) FROM {raw} r JOIN number n USING (series_id)")
            db.execute(f"DROP TABLE {raw}")
            self._once(table, ("series_no", "year", "period", *more))
        found = db.execute("SELECT (SELECT count(*) FROM bls_series), (SELECT count(*) FROM bls_value), (SELECT count(*) FROM bls_aspect), "
                           "(SELECT count(*) FROM bls_series WHERE codes IS NULL), (SELECT min(year) FROM bls_value), (SELECT max(year) FROM bls_value)").fetchone()
        assert found is not None
        if found[0] > SPAN:
            raise RuntimeError(f"{self.survey} has more series than the numbers set apart for it")
        return dict(zip(("series", "values", "aspects", "undescribed", "first_year", "last_year"), found, strict=True))

    def _once(self, table: str, key: tuple[str, ...]) -> None:
        """A line printed in several files is one row; two lines that disagree stop the load."""
        if twice := self.db.execute(f"SELECT {', '.join(key)}, count(*) FROM {table} GROUP BY ALL HAVING count(*) > 1 LIMIT 1").fetchone():
            many = self.db.execute(f"SELECT count(*) FROM (SELECT 1 FROM {table} GROUP BY {', '.join(key)} HAVING count(*) > 1)").fetchone()
            if table == "bls_value" and many and many[0] == surveys()[self.survey].get("printed_twice"):
                self._keep_both(key)
                return
            raise DamagedFileError(f"{self.survey}: the files disagree about {many[0] if many else '?'} entries of {table}, first {twice[:-1]}")

    def _keep_both(self, key: tuple[str, ...]) -> None:
        """BLS itself printed two figures and nothing tells which is right: no value, and both in the notes."""
        by = ", ".join(key)
        self.db.execute(f"CREATE TABLE single AS SELECT {by}, CASE WHEN count(*) = 1 THEN min(value) END AS value, "
                        "CASE WHEN count(*) = 1 THEN min(notes) ELSE 'BLS prints ' || string_agg(concat_ws(' ', coalesce(value, '-'), notes), ' and ' ORDER BY value, notes) END AS notes "
                        f"FROM bls_value GROUP BY {by}")
        self.db.execute("DROP TABLE bls_value")
        self.db.execute("ALTER TABLE single RENAME TO bls_value")

    def ranges(self) -> Iterator[int]:
        """The first number of each range of series."""
        last = self.db.execute("SELECT max(series_no) FROM bls_series").fetchone()
        assert last is not None
        yield from range(self.first, int(last[0]) + 1, RANGE)

    def write(self, layout: Layout, low: int, target: Path) -> tuple[int, int]:
        """Write one range for COPY, in stored order; returns its count and checksum."""
        shown = {name: name for name in _COLUMNS[layout.table]}
        if layout is SERIES:
            quoted = "list_transform(codes, lambda c: CASE WHEN c = '' THEN 'NULL' ELSE '\"' || replace(replace(c, '\\', '\\\\'), '\"', '\\\"') || '\"' END)"
            shown["codes"] = f"CASE WHEN codes IS NOT NULL THEN '{{' || array_to_string({quoted}, ',') || '}}' END"
        where = f"FROM {layout.table} WHERE series_no >= {low} AND series_no < {low + RANGE}"
        self.db.execute(f"COPY (SELECT {', '.join(shown.values())} {where} ORDER BY {layout.order_by}) TO '{target}' (FORMAT csv, HEADER false, NULLSTR '')")
        plain = [("array_to_string(codes, chr(31))" if name == "codes" else name) for name in _COLUMNS[layout.table]]
        return _proof(self.db, plain, where)


def _proof(db: duckdb.DuckDBPyConnection, columns: list[str], where: str) -> tuple[int, int]:
    """Count and order-free checksum of rows, each entry compared as text."""
    row = db.execute(f"SELECT count(*), coalesce(sum(hash({', '.join(f'coalesce(({c})::VARCHAR, {chr(39) * 2})' for c in columns)})), 0) {where}").fetchone()
    assert row is not None
    return int(row[0]), int(row[1])


def _stored_proof(conn: Connection[Any], db: duckdb.DuckDBPyConnection, layout: Layout, low: int, work: Path) -> tuple[int, int]:
    """The same count and checksum of what the database holds in one range."""
    names = _COLUMNS[layout.table]
    shown = [("array_to_string(codes, chr(31), '')" if name == "codes" else name) for name in names]
    exported = work / "stored.csv"
    with conn.cursor() as cur, exported.open("wb") as out, cur.copy(
            f"COPY (SELECT {', '.join(shown)} FROM {layout.name} WHERE series_no >= {low} AND series_no < {low + RANGE}) TO STDOUT (FORMAT csv)") as copy:  # type: ignore[arg-type]
        for part in copy:
            out.write(part)
    columns = "{" + ", ".join(f"'{name}': 'VARCHAR'" for name in names) + "}"
    try:
        return _proof(db, list(names), f"FROM read_csv('{exported}', auto_detect = false, header = false, delim = ',', quote = '\"', escape = '\"', nullstr = '', columns = {columns})")
    finally:
        exported.unlink()


@traced()
def store(conn: Connection[Any], survey: str, artifacts: dict[str, dict[str, Any]], work: Path, report: Callable[[str], None]) -> dict[str, int]:
    """Replace one survey in the caller's transaction and prove every stored row."""
    paths = {name: Path(row["local_path"]) for name, row in artifacts.items()}
    uses = {name: use_of(survey, name) for name in artifacts}
    report(f"{survey}: reading {len(paths)} files")
    source = SurveyFiles(survey, work)
    try:
        counts = source.read(paths)
        conn.execute("DELETE FROM fact.bls_survey WHERE survey = %s", (survey,))
        conn.execute("INSERT INTO fact.bls_survey (survey, survey_no, title, series_count, value_count, aspect_count, undescribed_count, first_year, last_year) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                     (survey, surveys()[survey]["number"], surveys()[survey]["title"], *counts.values()))
        with conn.cursor() as cur:
            for name, use in uses.items():
                if use == "code":
                    rows = read_codes(survey, name, paths[name])
                    if rows is None:
                        uses[name] = "kept"
                        continue
                    source.lines[name] = len(rows)
                    cur.executemany("INSERT INTO fact.bls_code (survey, name, line_no, code, title, details) VALUES (%s, %s, %s, %s, %s, %s)", rows)
            cur.executemany("INSERT INTO fact.bls_code_column (survey, position, name) VALUES (%s, %s, %s)", [(survey, n, name) for n, name in enumerate(source.codes, 1)])
            cur.executemany("INSERT INTO fact.bls_file (survey, file_name, use, line_count, source_artifact_id) VALUES (%s, %s, %s, %s, %s)",
                            [(survey, name, use, source.lines.get(name), artifacts[name]["artifact_id"]) for name, use in uses.items()])
        ready = work / "rows.csv"
        for layout in (SERIES, VALUES, ASPECTS):
            prepare(conn, layout)
            clear_keys(conn, layout, source.first, source.first + SPAN)
            write_direct(conn, layout)
            for low in source.ranges():
                published = source.write(layout, low, ready)
                if not published[0]:
                    continue
                report(f"{survey}: {layout.table} {low - source.first:,} and on, {published[0]:,} rows")
                with conn.cursor() as cur, ready.open("rb") as rows_in, cur.copy(
                        f"COPY {layout.name} ({', '.join(_COLUMNS[layout.table])}) FROM STDIN (FORMAT csv)") as copy:  # type: ignore[arg-type]
                    while part := rows_in.read(1 << 20):
                        copy.write(part)
                compress_range(conn, layout, low)
                if (stored := _stored_proof(conn, source.db, layout, low, work)) != published:
                    raise RuntimeError(f"{survey}: {layout.table} from {low} holds {stored}, the files have {published}; nothing was changed")
            ready.unlink(missing_ok=True)
    finally:
        source.close()
    return counts


class BlsSeriesConnector(BaseConnector):
    """Fetch each survey whose folder has changed and load it. A survey that fails is named in the result, and the others go on."""

    source_id = SOURCE_ID

    def __init__(self, *, only: Iterable[str] = (), again: bool = False, report: Callable[[str], None] | None = None,
                 transport: httpx.BaseTransport | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        super().__init__()
        chosen = [name.lower() for name in only]
        if unknown := set(chosen) - surveys().keys():
            raise ValueError(f"unknown BLS survey: {', '.join(sorted(unknown))}; the names are in inventory/bls_surveys.yaml")
        self.chosen = chosen or list(surveys())
        self.again = again
        self._report = report or (lambda text: None)
        self._transport, self._sleep = transport, sleep
        self.problems: dict[str, str] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"surveys": self.chosen if len(self.chosen) < len(surveys()) else "all", "again": self.again}

    def _fetch(self, survey: str, held: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """The kept file of every file in the folder, fetching those that are new or have changed."""
        for _ in range(3):  # BLS can publish while we fetch; then the folder is read again
            files = listed(bls_files.read_folder(f"{bls_files.ROOT}{survey}/", transport=self._transport, sleep=self._sleep))
            if not any(use_of(survey, f.name) == "series" for f in files):
                raise DamagedFileError(f"the folder {survey} lists no {survey}.series")
            wanted = [f for f in files if (old := held.get(f"{survey}/{f.name}")) is None or (old["metadata"].get("published"), old["metadata"].get("size")) != (f.changed, f.size)
                      or not Path(old["local_path"]).is_file()]
            if not wanted:
                return {f.name: held[f"{survey}/{f.name}"] for f in files}
            need = 2 * max(f.size for f in wanted) + sum(f.size for f in wanted) // 5
            if shutil.disk_usage(data_root()).free - need < free_space_floor():
                raise OSError(f"{survey} needs about {need / 1e9:.0f} GB while it is fetched, and that would leave less than {free_space_floor() / 1e9:.0f} GB free")
            for file in wanted:
                self._report(f"{survey}: fetching {file.name}, {file.size / 1e6:,.0f} MB")
                held[f"{survey}/{file.name}"] = self._keep(survey, file)
        raise RuntimeError(f"BLS kept changing the folder {survey} while it was fetched; try again later")

    def _keep(self, survey: str, file: Published) -> dict[str, Any]:
        folder = data_root() / "bls" / "time_series" / survey
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".fetch-", dir=folder) as name:
            plain, packed = Path(name) / "plain", Path(name) / "packed.gz"
            url = bls_files.file_url(survey, file.name)
            size = bls_files.download(url, plain, transport=self._transport, sleep=self._sleep)
            if size != file.size:
                raise bls_files.BlsAccessError(f"{file.name} is listed with {file.size:,} bytes and arrived with {size:,}; it may just have been replaced. Start again.")
            whole = sha256()
            with plain.open("rb") as source, packed.open("wb") as out, gzip.GzipFile(filename="", fileobj=out, mode="wb", compresslevel=6, mtime=0) as zipped:
                while part := source.read(1 << 20):
                    whole.update(part)
                    zipped.write(part)
            checksum = file_checksum(packed)
            kept = retain_artifact_bytes(packed, checksum, destination=retained_path(folder / f"{file.name}.gz", checksum), move=True)
            kept.chmod(0o644)
        return register_artifact(SOURCE_ID, url, str(kept), f"{survey}/{file.name}", checksum_sha256=checksum, bytes_downloaded=size, content_type="application/gzip",
                                 metadata={"published": file.changed, "size": file.size, "published_sha256": whole.hexdigest()})

    def _load(self, survey: str, held: dict[str, dict[str, Any]]) -> dict[str, int]:
        artifacts = self._fetch(survey, held)
        with connect() as conn:
            loaded = {row["source_artifact_id"] for row in conn.execute("SELECT source_artifact_id FROM fact.bls_file WHERE survey = %s", (survey,))}
        if not self.again and loaded == {row["artifact_id"] for row in artifacts.values()}:
            return {}
        runtime = Path(settings.data_root) / "runtime"  # not part of the kept files, and not backed up
        runtime.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=f"bls-{survey}-", dir=runtime))
        try:
            with connect() as conn, conn.transaction():
                return store(conn, survey, artifacts, work, self._report)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        held = current_artifacts(SOURCE_ID)
        done: dict[str, dict[str, int]] = {}
        same = []
        for survey in self.chosen:
            started = time.monotonic()
            try:
                counts = self._load(survey, held)
            except (OSError, RuntimeError, ValueError, duckdb.Error, httpx.HTTPError) as error:
                self.problems[survey] = str(error).splitlines()[0][:400]
                if isinstance(error, bls_files.BlsAccessError) and "HTTP 4" in str(error):
                    self.problems[survey] += " The other surveys were not asked for."
                    break
                continue
            if counts:
                done[survey] = {**counts, "seconds": round(time.monotonic() - started)}
            else:
                same.append(survey)
        written = sum(c["series"] + c["values"] + c["aspects"] for c in done.values())
        run.record_count = written
        if self.problems:
            run.mark_partial()
        run.record_target("fact.bls_*", inserted=written, status="partial" if self.problems else "succeeded")
        self.result = {"finished": not self.problems, "loaded": done, "unchanged": same, "problems": self.problems}
        return ctx
