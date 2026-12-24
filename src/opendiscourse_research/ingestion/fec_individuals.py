"""Itemized contributions by individuals to federal committees, one two-year cycle at a time (1980 onward).

The FEC publishes one archive per cycle and rewrites recent ones weekly. The published file is fetched when it is newer
than the kept one, then loaded beside the rows in use, a million lines at a time. Every block is read back from the
database and compared with the file before it is committed, so an interrupted load continues with the next block. When the
whole file is in, the new rows replace the cycle's old ones in one transaction; readers never see half a cycle.

Values stay as printed; a blank becomes NULL. A date that cannot be read keeps its printed text beside an empty date. An
archive may also hold ``by_date/`` files: the same lines cut up by date, which are not loaded.
Contributors have no official identifier, so nothing here links them to a person.
"""

from __future__ import annotations

import datetime as dt
import shutil
import tempfile
from collections.abc import Callable, Iterator
from decimal import Decimal
from email.utils import parsedate_to_datetime
from itertools import islice
from pathlib import Path
from typing import Any

import duckdb
from psycopg import Connection

from ..artifact_storage import validate_retained
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..files import DamagedFileError, Member, members
from ..models.fec_individual import TEXT_COLUMNS
from ..providers.fec import FecBulkClient
from ..repositories.artifacts import current_artifacts
from ..repositories.compression import (
    Layout,
    available,
    clear_keys,
    compress_range,
    is_compressed,
    prepare,
)
from ..spans import traced
from .bulk import ArtifactSpec, download_retrying
from .connector import BaseConnector, ConnectorContext
from .fec_bulk import FIELDS

SOURCE_ID = "fec.campaign_finance"
FIRST_CYCLE = 1980
FREE_SPACE_FLOOR = 300 * GiB
ITEMS = Layout("fact", "fec_individual_item", "load_key", 1, "", "cmte_id, transaction_date, sub_id")
#: Lines in one block. A file has at most 999 blocks, because ``load_key`` is the file number times 1,000 plus the block.
BLOCK_LINES = 1_000_000
_BLOCKS = 1_000
_COLUMNS = FIELDS["indiv"]
_STORED = ("load_key", "sub_id", "source_line", "cycle", "cmte_id", "transaction_date", "transaction_date_text", "transaction_amt", *TEXT_COLUMNS)
#: Both sides are reduced to this list before they are compared: the line number, then every published value.
_COMPARED = "line, cmte_id, transaction_dt, transaction_amt, sub_id, " + ", ".join(TEXT_COLUMNS)


def _text_columns(names: tuple[str, ...]) -> str:
    return "{" + ", ".join(f"'{name}': 'VARCHAR'" for name in names) + "}"


def _database(work: Path) -> duckdb.DuckDBPyConnection:
    db = duckdb.connect()
    db.execute("SET threads = 4")
    db.execute("SET memory_limit = '6GB'")
    db.execute(f"SET temp_directory = '{work / 'spill'}'")
    return db


@traced()
def read_block(path: Path, first_line: int, key: int, cycle: int, work: Path) -> tuple[Path, tuple[int, int, Decimal]]:
    """Turn one block of file lines into rows for COPY, in the order they compress best, with (rows, checksum, amount).

    A line without exactly 21 values, or an amount or record number that is not one, stops the load.
    """
    ready = work / "block.csv"
    with _database(work) as db:
        try:
            db.execute(
                f"CREATE TABLE raw AS SELECT row_number() OVER () + {first_line - 1} AS line, * FROM read_csv(?, auto_detect = false, "
                f"header = false, delim = '|', quote = '', escape = '', comment = '', parallel = false, columns = {_text_columns(_COLUMNS)})",
                [str(path)],
            )
            db.execute(
                "CREATE TABLE typed AS SELECT * REPLACE (CAST(sub_id AS BIGINT) AS sub_id, CAST(transaction_amt AS DECIMAL(14, 2)) AS "
                "transaction_amt), CASE WHEN regexp_full_match(transaction_dt, '[0-9]{8}') AND transaction_dt NOT LIKE '%0000' THEN CAST(try_strptime(transaction_dt, '%m%d%Y') "
                "AS DATE) END AS transaction_date FROM raw"
            )
        except (duckdb.InvalidInputException, duckdb.ConversionException) as exc:
            raise DamagedFileError(f"cycle {cycle}, lines from {first_line}: {str(exc).splitlines()[0][:300]}") from exc
        proof = db.execute(f"SELECT count(*), sum(hash({_COMPARED})), coalesce(sum(transaction_amt), 0) FROM typed").fetchone()
        assert proof is not None
        db.execute(
            f"COPY (SELECT {key}, sub_id, line, {cycle}, cmte_id, transaction_date, CASE WHEN transaction_date IS NULL THEN transaction_dt END, "
            f"transaction_amt, {', '.join(TEXT_COLUMNS)} FROM typed ORDER BY cmte_id, transaction_date NULLS LAST, sub_id) "
            f"TO '{ready}' (FORMAT csv, HEADER false, DELIMITER '|', QUOTE '\"', ESCAPE '\"', NULLSTR '')"
        )
    return ready, (int(proof[0]), int(proof[1] or 0), Decimal(proof[2]))


@traced()
def stored_proof(conn: Connection[Any], key: int, work: Path) -> tuple[int, int, Decimal]:
    """The same three numbers for what the database holds, with every value turned back into what the file printed."""
    exported = work / "stored.csv"
    with conn.cursor() as cur, cur.copy(
        "COPY (SELECT source_line, cmte_id, coalesce(transaction_date_text, to_char(transaction_date, 'MMDDYYYY')), transaction_amt, sub_id, "
        + ", ".join(TEXT_COLUMNS) + " FROM fact.fec_individual_item WHERE load_key = %s) TO STDOUT (FORMAT csv, DELIMITER '|')", (key,),
    ) as copy, exported.open("wb") as out:
        for part in copy:
            out.write(part)
    types = {"line": "BIGINT", "transaction_amt": "DECIMAL(14, 2)", "sub_id": "BIGINT"}
    columns = "{" + ", ".join(f"'{name}': '{types.get(name, 'VARCHAR')}'" for name in _COMPARED.split(", ")) + "}"
    try:
        with _database(work) as db:
            proof = db.execute(
                f"SELECT count(*), sum(hash({_COMPARED})), coalesce(sum(transaction_amt), 0) FROM read_csv(?, auto_detect = false, header = false, "
                f"delim = '|', quote = '\"', escape = '\"', nullstr = '', columns = {columns})", [str(exported)],
            ).fetchone()
    finally:
        exported.unlink()
    assert proof is not None
    return int(proof[0]), int(proof[1] or 0), Decimal(proof[2])


def main_member(archive: Path) -> Member:
    """The complete list of contributions; the ``by_date`` files must add up to it, or they hold something it does not."""
    found = members(archive)
    main = [item for item in found if item.name == "itcont.txt"]
    parts = [item for item in found if item.name.startswith("by_date/itcont_") and item.name.endswith(".txt")]
    if len(main) != 1 or len(main) + len(parts) != len(found):
        raise DamagedFileError(f"{archive.name}: unexpected files {[item.name for item in found if item not in main + parts][:5]}")
    if parts and sum(item.size or 0 for item in parts) != main[0].size:
        raise DamagedFileError(f"{archive.name}: the files cut up by date do not add up to itcont.txt")
    return main[0]


class IndividualContributionsConnector(BaseConnector):
    """Bring one cycle up to the FEC's current file; does nothing when that file is already loaded."""

    source_id = SOURCE_ID

    def __init__(
        self, cycle: int, *, reload: bool = False, blocks: int | None = None, client: FecBulkClient | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        if cycle < FIRST_CYCLE or cycle % 2:
            raise ValueError(f"a cycle is an even year from {FIRST_CYCLE}, not {cycle}")
        self.cycle, self.reload, self.blocks = cycle, reload, blocks
        self._client = client or FecBulkClient()
        self._report = report or (lambda text: None)
        self._url, self._size, self._published = "", 0, dt.datetime.min.replace(tzinfo=dt.UTC)
        self._kept: dict[str, Any] = {}

    @property
    def key(self) -> str:
        return f"fec-indiv-{self.cycle}"

    def run_parameters(self) -> dict[str, Any]:
        return {"cycle": self.cycle, "product": "indiv"}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        """Ask the FEC which file it publishes now."""
        self._url = self._client.archive_url(self.cycle, "indiv")
        self._size, modified = self._client.published(self.cycle, "indiv")
        self._published = parsedate_to_datetime(modified).astimezone(dt.UTC)
        ctx.artifact_urls = (self._url,)
        return ctx

    def _current(self) -> bool:
        """True when the kept file is the published one, inside the data folder and unharmed."""
        row = current_artifacts(SOURCE_ID).get(self.key)
        if not row or not Path(row["local_path"]).resolve().is_relative_to(Path(settings.data_root).resolve()):
            return False
        if (row["metadata"] or {}).get("published_at") != self._published.isoformat():
            return False
        try:
            validate_retained(row["local_path"], row["checksum_sha256"])
        except (OSError, ValueError):
            return False
        self._kept = row
        return True

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        """Refuse to start without room for the file, its rows beside the old ones and the free-space floor."""
        with connect() as conn:
            packed = is_compressed(conn, ITEMS) or available(conn)
        # Measured: rows take 0.35 of the text compressed and up to 1.7 as an ordinary table; the text is up to 5 times the archive.
        preview = storage_preview(
            [RemoteObject(self._url, self._size)], stage_multiplier=1.0, database_multiplier=2.0 if packed else 9.0, reserve_bytes=FREE_SPACE_FLOOR)
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        """Fetch the published file unless it is the kept one; older kept files stay."""
        if not self._current():
            self._report(f"{self.cycle}: downloading {self._size / 1e6:,.0f} MB")
            # The date in the name keeps a half-finished download of one publication from being continued with the next.
            name = f"{self.cycle}/indiv{self.cycle % 100:02d}-{self._published:%Y%m%dT%H%M%S}.zip"
            download_retrying(
                ArtifactSpec(SOURCE_ID, self.key, self._url, name, metadata={
                    "family": "indiv", "cycle": self.cycle, "admission": "network", "published_at": self._published.isoformat()},
                    expected_bytes=self._size),
                backoff_seconds=5, overwrite=True)
            if not self._current():
                raise RuntimeError(f"{self.key}: the downloaded file is not registered as the current one")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        runtime = Path(settings.data_root) / "runtime"  # not part of the kept files, and not backed up
        runtime.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=f"donations-{self.cycle}-", dir=runtime))
        rows = 0
        try:
            with connect() as conn:
                if not conn.execute("SELECT pg_try_advisory_lock(hashtext('fact.fec_individual_item')) AS got").fetchone()["got"]:  # type: ignore[index]
                    raise RuntimeError("another load of individual contributions is running")
                compressed = prepare(conn, ITEMS)
                conn.commit()
                file_no, complete = self._file(conn)
                if not complete:
                    rows, whole = self._load(conn, file_no, work)
                    if whole:
                        self._complete(conn, file_no, work)
                        complete = True
                held = conn.execute(
                    "SELECT coalesce(sum(row_count), 0) AS rows, coalesce(sum(amount_total), 0) AS amount FROM fact.fec_individual_block WHERE file_no = %s",
                    (file_no,)).fetchone()
        finally:
            shutil.rmtree(work, ignore_errors=True)
        assert held is not None
        run.record_count = rows
        run.record_target("fact.fec_individual_item", f"cycle={self.cycle}", parsed=rows, inserted=rows)
        self.result = {
            "cycle": self.cycle, "published_at": self._published.isoformat(), "rows_loaded": rows, "rows_held": held["rows"],
            "amount_total": str(held["amount"]), "complete": complete, "compressed": compressed, "every_value_matches_source": True,
        }
        return ctx

    def _file(self, conn: Connection[Any]) -> tuple[int, bool]:
        """The number of this file and whether it is completely loaded; drops an unfinished load of any other file."""
        found = None
        for row in conn.execute(
            "SELECT file_no, source_artifact_id, completed_at FROM fact.fec_individual_file WHERE cycle = %s ORDER BY file_no", (self.cycle,)
        ).fetchall():
            same = str(row["source_artifact_id"]) == str(self._kept["artifact_id"])
            if same and not (self.reload and row["completed_at"]):
                found = row
            elif not row["completed_at"]:
                self._remove(conn, row["file_no"])
        if found is None:
            found = conn.execute(
                "INSERT INTO fact.fec_individual_file (file_no, cycle, source_artifact_id) "
                "SELECT coalesce(max(file_no), 0) + 1, %s, %s FROM fact.fec_individual_file RETURNING file_no, completed_at",
                (self.cycle, self._kept["artifact_id"])).fetchone()
        conn.commit()
        assert found is not None
        return found["file_no"], found["completed_at"] is not None

    @staticmethod
    def _remove(conn: Connection[Any], file_no: int) -> None:
        clear_keys(conn, ITEMS, file_no * _BLOCKS, (file_no + 1) * _BLOCKS)
        conn.execute("DELETE FROM fact.fec_individual_file WHERE file_no = %s", (file_no,))

    def _load(self, conn: Connection[Any], file_no: int, work: Path) -> tuple[int, bool]:
        """Load the blocks not held yet, each in its own transaction; returns rows loaded and whether the file ended."""
        member = main_member(Path(self._kept["local_path"]))
        held = {row["load_key"] for row in conn.execute("SELECT load_key FROM fact.fec_individual_block WHERE file_no = %s", (file_no,))}
        conn.commit()
        rows = done = line = 0
        read = 0
        for number, (path, lines, size) in enumerate(_blocks(member, work, lambda n: file_no * _BLOCKS + n in held), 1):
            if number >= _BLOCKS:
                raise RuntimeError(f"cycle {self.cycle} has more than {_BLOCKS - 1} blocks")
            key, first, line = file_no * _BLOCKS + number, line + 1, line + lines
            read += size
            if key in held:
                continue
            if self.blocks is not None and done == self.blocks:
                return rows, False
            self._report(f"{self.cycle}: rows from {first:,}, {read / (member.size or read):.0%} of the file")
            self._load_block(conn, file_no, key, path, first, lines, work)
            conn.commit()
            rows += lines
            done += 1
        if not line:
            raise DamagedFileError(f"the {self.cycle} file is empty")
        return rows, True

    def _load_block(self, conn: Connection[Any], file_no: int, key: int, path: Path, first: int, lines: int, work: Path) -> None:
        """Copy, compress and prove one block inside the caller's transaction; any difference raises and undoes it."""
        ready, published = read_block(path, first, key, self.cycle, work)
        if published[0] != lines:
            raise DamagedFileError(f"cycle {self.cycle}, lines from {first}: {published[0]} rows read from {lines} lines")
        clear_keys(conn, ITEMS, key, key + 1)
        with conn.cursor() as cur, cur.copy(
            f"COPY fact.fec_individual_item ({', '.join(_STORED)}) FROM STDIN (FORMAT csv, DELIMITER '|')") as copy, ready.open("rb") as source:
            while part := source.read(1 << 20):
                copy.write(part)
        ready.unlink()
        compress_range(conn, ITEMS, key)
        if (stored := stored_proof(conn, key, work)) != published:
            raise RuntimeError(f"cycle {self.cycle}, lines from {first}: stored {stored}, the file has {published}; this block was undone")
        conn.execute(
            "INSERT INTO fact.fec_individual_block (load_key, file_no, row_count, amount_total) VALUES (%s, %s, %s, %s)",
            (key, file_no, published[0], published[2]))

    @traced()
    def _complete(self, conn: Connection[Any], file_no: int, work: Path) -> None:
        """Prove no record number repeats, then put this file in use and remove the one it replaces, all at once."""
        self._report(f"{self.cycle}: looking for repeated records")
        numbers = work / "numbers.txt"
        with conn.cursor() as cur, cur.copy(
            "COPY (SELECT sub_id FROM fact.fec_individual_item WHERE load_key >= %s AND load_key < %s) TO STDOUT",
            (file_no * _BLOCKS, (file_no + 1) * _BLOCKS),
        ) as copy, numbers.open("wb") as out:
            for part in copy:
                out.write(part)
        with _database(work) as db:
            found = db.execute(
                "SELECT count(*), count(DISTINCT n) FROM read_csv(?, auto_detect = false, header = false, columns = {'n': 'BIGINT'})", [str(numbers)]
            ).fetchone()
        numbers.unlink()
        total = conn.execute(
            "SELECT sum(row_count) AS rows, sum(amount_total) AS amount FROM fact.fec_individual_block WHERE file_no = %s", (file_no,)).fetchone()
        assert found is not None and total is not None
        if not found[0] == found[1] == total["rows"]:
            raise RuntimeError(f"cycle {self.cycle}: {total['rows']} rows loaded, {found[0]} held, {found[1]} different record numbers")
        for row in conn.execute(
            "SELECT file_no FROM fact.fec_individual_file WHERE cycle = %s AND file_no <> %s", (self.cycle, file_no)).fetchall():
            self._remove(conn, row["file_no"])
        conn.execute(
            "UPDATE fact.fec_individual_file SET row_count = %s, amount_total = %s, completed_at = now() WHERE file_no = %s",
            (total["rows"], total["amount"], file_no))
        conn.commit()


def _utf8(line: bytes) -> bytes:
    """A line that is not UTF-8 is Latin-1: the 2010 file has six, with the sign that later files print as UTF-8."""
    try:
        line.decode("utf-8")
    except UnicodeDecodeError:
        return line.decode("latin-1").encode("utf-8")
    return line


def _blocks(member: Member, work: Path, held: Callable[[int], bool]) -> Iterator[tuple[Path, int, int]]:
    """Cut the file into blocks of lines: (a temporary copy, lines, bytes). A block already held is read past, not copied."""
    path = work / "lines.txt"
    with member.open() as raw:
        number = 0
        while True:
            number += 1
            lines = size = 0
            skip = held(number)
            with path.open("wb") as out:
                for text in islice(raw, BLOCK_LINES):
                    lines += 1
                    size += len(text)
                    if not skip:
                        out.write(text if text.isascii() else _utf8(text))
            if not lines:
                return
            yield path, lines, size
