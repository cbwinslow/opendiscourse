"""County jobs and wages (BLS Quarterly Census of Employment and Wages): yearly averages by area, industry and ownership.

One published file per year holds every county, state, metro area and the nation, up to 3.7 million rows of 38 columns, so
DuckDB turns it into rows for one COPY instead of Python. Values are stored as printed, also the zeros that BLS prints where it
withholds a figure (``disclosure_code`` = N); the view ``fact.jobs_and_wages`` shows those as NULL.
"""

from __future__ import annotations

import csv
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import duckdb
from psycopg import Connection

from ..config import settings
from ..files import DamagedFileError, Member, csv_rows
from ..models.national_statistics import (
    JOBS_CHANGE,
    JOBS_CODES,
    JOBS_LEVEL,
    JOBS_QUOTIENT,
)
from ..repositories.compression import Layout, clear_range, compress_range, prepare
from ..spans import traced
from .census_files import STATE_FIPS, IncompleteCoverageError

TABLE = "jobs_and_wages_year"
LAYOUT = Layout("fact", TABLE, "year", 1, "", "area_fips, industry_code, own_code, size_code")
#: DuckDB type of every published column, in file order.
_TYPES: dict[str, str] = {
    **dict.fromkeys(JOBS_CODES, "VARCHAR"), "year": "INTEGER", "qtr": "VARCHAR", "disclosure_code": "VARCHAR",
    **dict.fromkeys(JOBS_LEVEL, "BIGINT"),
    "lq_disclosure_code": "VARCHAR", **dict.fromkeys(JOBS_QUOTIENT, "DECIMAL(14, 2)"),
    "oty_disclosure_code": "VARCHAR", **{name: "DECIMAL(14, 1)" if name.endswith("pct_chg") else "BIGINT" for name in JOBS_CHANGE},
}
_DIGITS = {"BIGINT": 0, "INTEGER": 0, "DECIMAL(14, 2)": 2, "DECIMAL(14, 1)": 1}
#: Stored columns after ``file_no``; ``qtr`` is always A (annual) and is checked instead of stored.
STORED = ("source_line", *(name for name in _TYPES if name != "qtr"))
_KINDS = {"area_titles.csv": "area", "industry_titles.csv": "industry", "agglevel_titles.csv": "agglvl", "ownership_titles.csv": "own", "size_titles.csv": "size"}


def jobs_file(name: str) -> bool:
    return name.lower().endswith(".annual.singlefile.csv")


def code_file(name: str) -> bool:
    return name.rsplit("/", 1)[-1] in _KINDS


def read_codes(member: Member, year: int) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    """What each area, industry, ownership, level and size code means."""
    kind = _KINDS[member.name.rsplit("/", 1)[-1]]
    for line, row in enumerate(csv_rows(member), start=2):
        code, title = (value.strip() for value in row.values())
        if not code or not title:
            raise DamagedFileError(f"{member.name} line {line}: a code or its title is empty")
        yield line, ("jobs_and_wages_code", (kind, code, title))


def _database(work: Path) -> duckdb.DuckDBPyConnection:
    db = duckdb.connect()
    db.execute("SET threads = 4")
    db.execute("SET memory_limit = '6GB'")
    db.execute(f"SET temp_directory = '{work / 'spill'}'")
    return db


def _proof(db: duckdb.DuckDBPyConnection, relation: str, parameters: list[str]) -> tuple[int, int]:
    found = db.execute(f"SELECT count(*), coalesce(sum(hash({', '.join(STORED)})), 0) FROM {relation}", parameters).fetchone()
    assert found is not None
    return int(found[0]), int(found[1])


@traced()
def prepare_rows(path: Path, year: int, file_no: int, work: Path) -> tuple[Path, tuple[int, int]]:
    """Turn the published file into rows for COPY, with their count and checksum; anything that is not as described stops the load."""
    with path.open(encoding="latin-1", newline="") as raw:
        header = next(csv.reader(raw), [])
    if header != list(_TYPES):
        raise DamagedFileError(f"jobs and wages {year}: unexpected columns {[a for a in header if a not in _TYPES][:5]}, {len(header)} in all")
    ready = work / "rows.csv"
    text = "{" + ", ".join(f"'{name}': 'VARCHAR'" for name in _TYPES) + "}"
    # A cast would round digits away without a word, so a number with more than the described decimals is refused first.
    inexact = " OR ".join(
        f"NOT regexp_full_match({name}, '-?[0-9]+{'' if not _DIGITS[kind] else f'([.][0-9]{{1,{_DIGITS[kind]}}})?'}')" for name, kind in _TYPES.items() if kind in _DIGITS)
    with _database(work) as db:
        try:
            db.execute(
                "CREATE TABLE raw AS SELECT row_number() OVER () + 1 AS source_line, * FROM read_csv(?, auto_detect = false, header = true, delim = ',', "
                f"quote = '\"', escape = '\"', parallel = false, columns = {text})", [str(path)])
            if wrong := db.execute(
                f"SELECT source_line FROM raw WHERE {inexact} OR qtr IS DISTINCT FROM 'A' OR year IS DISTINCT FROM '{year}' ORDER BY 1 LIMIT 1").fetchone():
                raise DamagedFileError(f"jobs and wages {year} line {wrong[0]}: a value is not a number as described, or the line is not a {year} average")
            db.execute("CREATE TABLE typed AS SELECT source_line, " + ", ".join(
                f"nullif({name}, '') AS {name}" if kind == "VARCHAR" else f"CAST({name} AS {kind}) AS {name}" for name, kind in _TYPES.items()) + " FROM raw")
        except (duckdb.InvalidInputException, duckdb.ConversionException) as exc:
            raise DamagedFileError(f"jobs and wages {year}: {str(exc).splitlines()[0][:300]}") from exc
        proof = _proof(db, "typed", [])
        db.execute(
            f"COPY (SELECT {file_no}, {', '.join(STORED)} FROM typed ORDER BY area_fips, industry_code, own_code, size_code) TO '{ready}' (FORMAT csv, HEADER false, NULLSTR '')")
    return ready, proof


@traced()
def stored_proof(conn: Connection[Any], year: int, work: Path) -> tuple[int, int]:
    """The same count and checksum for what the database holds."""
    exported = work / "stored.csv"
    with conn.cursor() as cur, cur.copy(f"COPY (SELECT {', '.join(STORED)} FROM fact.{TABLE} WHERE year = %s) TO STDOUT (FORMAT csv)", (year,)) as copy, exported.open("wb") as out:
        for part in copy:
            out.write(part)
    columns = "{" + ", ".join(f"'{name}': '{'BIGINT' if name == 'source_line' else _TYPES[name]}'" for name in STORED) + "}"
    try:
        with _database(work) as db:
            return _proof(db, f"read_csv(?, auto_detect = false, header = false, delim = ',', quote = '\"', escape = '\"', nullstr = '', columns = {columns})", [str(exported)])
    finally:
        exported.unlink()


def load_jobs(conn: Connection[Any], member: Member, year: int, file_no: int) -> dict[str, int]:
    """Replace one year in the caller's transaction, compress it, and prove that every value equals the file."""
    runtime = Path(settings.data_root) / "runtime"  # not part of the kept files, and not backed up
    runtime.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"jobs-{year}-", dir=runtime))
    try:
        path = work / "published.csv"
        with member.open() as raw, path.open("wb") as out:
            shutil.copyfileobj(raw, out, 1 << 20)
        ready, published = prepare_rows(path, year, file_no, work)
        path.unlink()
        prepare(conn, LAYOUT)
        clear_range(conn, LAYOUT, year)
        with conn.cursor() as cur, cur.copy(f"COPY fact.{TABLE} (file_no, {', '.join(STORED)}) FROM STDIN (FORMAT csv)") as copy, ready.open("rb") as source:
            while part := source.read(1 << 20):
                copy.write(part)
        ready.unlink()
        compress_range(conn, LAYOUT, year)
        if (stored := stored_proof(conn, year, work)) != published:
            raise RuntimeError(f"jobs and wages {year}: stored {stored}, the file has {published}; nothing was changed")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {TABLE: published[0]}


def check_jobs(conn: Connection[Any], year: int) -> None:
    """Every state must have its total and at least one county."""
    for level in ("50", "70"):
        found = {row["state"] for row in conn.execute(
            f"SELECT DISTINCT left(area_fips, 2) AS state FROM fact.{TABLE} WHERE year = %s AND agglvl_code = %s", (year, level)).fetchall()}
        if missing := sorted(STATE_FIPS - found):
            raise IncompleteCoverageError(f"jobs and wages {year}, level {level}: {len(missing)} states missing: {', '.join(missing)}")
