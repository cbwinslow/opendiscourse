"""Restore a monthly OpenStates copy beside the active one, compare the two, and switch.

``openstates`` is a replaceable, read-only copy of the publisher's database. A new month is restored into a database of its own, named after the
month and the checksum of the file. Only when that copy is complete and holds what the reader needs is it renamed to ``openstates``. The previous
copy is renamed too and kept, so going back is the same two renames. Design: ``docs/openstates-snapshot-refresh.md``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row

from ..capacity import GiB, free_space_floor
from ..config import settings
from ..openstatessnapshot import archive_tables, checksum, pg_restore_executable
from ..repositories.artifacts import current_artifacts
from ..spans import traced
from .base import IngestionRun
from .openstates_audit import load_openstates_field_inventory, load_unlinked_tables

SOURCE_ID = "openstates.dump"
ACTIVE = "openstates"
READER = "openstates_fdw"
#: The October 2026 file of 10 GB became a database of 38 GB.
RESTORED_SIZE = 4
#: A new month may drop a few rows; losing more than this share of a table means that the copy or the publisher's file is not whole.
MOST_LOST = 0.02
_CANDIDATE = re.compile(r"openstates_\d{6}_[0-9a-f]{12}")

Restore = Callable[[str, Path, Path], None]


class SnapshotRejected(RuntimeError):
    """The restored copy may not replace the active one."""


def _connect(database: str, *, autocommit: bool = False) -> psycopg.Connection[dict[str, Any]]:
    return psycopg.connect(settings.database_url, dbname=database, row_factory=dict_row, autocommit=autocommit)


def _maintenance() -> psycopg.Connection[dict[str, Any]]:
    """The warehouse's own connection, outside a transaction: databases cannot be created or renamed inside one."""
    return psycopg.connect(settings.database_url, row_factory=dict_row, autocommit=True)


def _storage(conn: Any) -> tuple[str, Path]:
    """The storage area of the active copy and its folder. A new copy goes there too: the server's default area may be on a small disk."""
    row = conn.execute(
        "SELECT t.spcname AS name, coalesce(nullif(pg_tablespace_location(t.oid), ''), current_setting('data_directory')) AS folder "
        "FROM pg_database d JOIN pg_tablespace t ON t.oid = d.dattablespace WHERE d.datname = %s", (ACTIVE,)).fetchone()
    if row is None:
        raise SnapshotRejected(f"there is no active database {ACTIVE!r} to compare with")
    return str(row["name"]), Path(row["folder"])


def described(conn: Any, database: str) -> dict[str, Any] | None:
    """What was recorded about a restored copy when it was finished; nothing when it is unfinished or unknown."""
    row = conn.execute("SELECT shobj_description(oid, 'pg_database') AS note FROM pg_database WHERE datname = %s", (database,)).fetchone()
    try:
        note = json.loads(row["note"]) if row and row["note"] else None
    except json.JSONDecodeError:
        return None
    return note if isinstance(note, dict) and "snapshot_key" in note else None


def active_snapshot_key(conn: Any) -> str:
    """The file the active copy was restored from, so that promoted rows name their real source."""
    note = described(conn, ACTIVE)
    if note is None:
        raise ValueError(f"the database {ACTIVE!r} does not say which file it was restored from; name it with --snapshot-key")
    return str(note["snapshot_key"])


def pg_restore(database: str, schema: Path, data: Path) -> None:
    """Tables from the schema file, rows from the data file, then indexes and constraints. Any error stops."""
    parts = conninfo_to_dict(settings.database_url)
    environment = os.environ | ({"PGPASSWORD": str(parts.pop("password"))} if "password" in parts else {})
    target = make_conninfo(**{**parts, "dbname": database})
    for path, choice in ((schema, ["--section=pre-data"]), (data, ["--data-only", "--jobs=4"]), (schema, ["--section=post-data", "--jobs=4"])):
        done = subprocess.run(
            [pg_restore_executable(), "--no-owner", "--no-acl", "--exit-on-error", *choice, "--dbname", target, str(path)],
            env=environment, capture_output=True, text=True, check=False,
        )
        if done.returncode:
            raise SnapshotRejected(f"pg_restore of {path.name} failed: {done.stderr.strip()[-400:]}")


def _shape(conn: Any) -> dict[str, dict[str, str]]:
    shape: dict[str, dict[str, str]] = {}
    for row in conn.execute(
        "SELECT c.relname AS t, a.attname AS c, format_type(a.atttypid, a.atttypmod) AS k FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
        "WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p') AND a.attnum > 0 AND NOT a.attisdropped"):
        shape.setdefault(row["t"], {})[row["c"]] = row["k"]
    return shape


def _bills(conn: Any) -> dict[str, int]:
    return {row["j"]: row["n"] for row in conn.execute(
        "SELECT s.jurisdiction_id AS j, count(*) AS n FROM opencivicdata_bill b JOIN opencivicdata_legislativesession s ON s.id = b.legislative_session_id GROUP BY 1")}


@traced()
def compare(candidate: str, active: str = ACTIVE) -> dict[str, Any]:
    """Rows of every table with data in both copies, and the reasons not to switch.

    A table or column that the field list does not name is such a reason, whether or not the reader uses it: otherwise nobody learns of it.
    """
    waiting, empty = load_unlinked_tables()
    needed = load_openstates_field_inventory() | waiting
    problems: list[str] = []
    counts: dict[str, dict[str, int]] = {}
    with _connect(candidate) as new, _connect(active) as old:
        shapes = {"new": _shape(new), "old": _shape(old)}
        if unknown := sorted(shapes["new"].keys() - needed.keys() - empty):
            problems.append(f"new tables that the field list does not describe: {', '.join(unknown)}")
        for table in sorted(empty & shapes["new"].keys()):
            query = sql.SQL("SELECT EXISTS (SELECT 1 FROM {}) AS n").format(sql.Identifier(table))
            if new.execute(query).fetchone()["n"] and not (table in shapes["old"] and old.execute(query).fetchone()["n"]):  # type: ignore[index]
                problems.append(f"{table} is listed as empty and now has rows")
        for table, columns in sorted(needed.items()):
            there = shapes["new"].get(table, {})
            if gone := sorted(columns - there.keys()):
                problems.append(f"{table} no longer has {', '.join(gone)}")
                continue
            before = shapes["old"].get(table, {})
            if changed := sorted(c for c in columns & before.keys() if before[c] != there[c]):
                problems.append(f"{table} has another type for {', '.join(changed)}")
            if added := sorted(there.keys() - columns):
                problems.append(f"{table} has new columns that the field list does not describe: {', '.join(added)}")
            query = sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(table))
            # The active copy can be older than a table that the publisher added.
            counts[table] = {side: conn.execute(query).fetchone()["n"] if table in shapes[side] else 0 for side, conn in (("new", new), ("old", old))}  # type: ignore[index]
            # A table that nothing reads yet is only counted: the publisher itself removed a tenth of the links of people in 2026-12.
            if table not in waiting and counts[table]["new"] < counts[table]["old"] * (1 - MOST_LOST):
                problems.append(f"{table} has {counts[table]['new']:,} rows, the active copy {counts[table]['old']:,}")
        if not problems:
            bills, held = _bills(new), _bills(old)
            problems += [f"{place} has {bills.get(place, 0):,} bills, the active copy {n:,}" for place, n in sorted(held.items()) if bills.get(place, 0) < n * (1 - MOST_LOST)]
    return {"candidate": candidate, "rows": counts, "problems": problems}


def _files(key: str | None) -> tuple[str, dict[str, Any], dict[str, Any]]:
    kept = {name: row for name, row in current_artifacts(SOURCE_ID).items() if row["local_path"]}
    months = sorted(name for name in kept if name.startswith("data-"))
    key = key or (months[-1] if months else None)
    if key is None or key not in kept or key.replace("data-", "schema-") not in kept:
        raise FileNotFoundError(f"the files of {key or 'any month'} are not kept: run `research-db bootstrap openstates-dump --data` first")
    return key, kept[key], kept[key.replace("data-", "schema-")]


@traced()
def restore_snapshot(key: str | None = None, *, restore: Restore = pg_restore, tables: Callable[[Path], set[str]] = archive_tables) -> dict[str, Any]:
    """Restore the newest kept month into a database of its own and compare it. The active copy is only read."""
    key, data, schema = _files(key)
    candidate = f"openstates_{key[5:].replace('-', '')}_{data['checksum_sha256'][:12]}"
    with _maintenance() as conn:
        if (note := described(conn, ACTIVE)) and note["checksum"] == data["checksum_sha256"]:
            return {"candidate": None, "active": ACTIVE, "snapshot_key": key, "already_active": True}
        if note := described(conn, candidate):
            return note | {"candidate": candidate, "already_restored": True}
        path = Path(data["local_path"])
        if checksum(path) != data["checksum_sha256"]:
            raise SnapshotRejected(f"{path.name} is not the file that was downloaded")
        needed = {f"public.{table}" for table in load_openstates_field_inventory()}
        if missing := needed - tables(path):
            raise SnapshotRejected(f"{path.name} has no rows for {', '.join(sorted(missing))}")
        area, folder = _storage(conn)
        try:
            free = shutil.disk_usage(folder).free
        except OSError as exc:
            raise SnapshotRejected(f"cannot see how much space is free in {folder}, where the database keeps the active copy: {exc}") from None
        if free - path.stat().st_size * RESTORED_SIZE < (floor := free_space_floor()):
            raise SnapshotRejected(f"restoring needs about {path.stat().st_size * RESTORED_SIZE // GiB} GB and would leave less than {floor // GiB} GB free")
        with IngestionRun(SOURCE_ID, {"step": "restore", "snapshot_key": key, "candidate": candidate}, mode="backfill") as run:
            # Only an unfinished copy of this same file can be here: a finished one was returned above.
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(candidate)))
            conn.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0 TABLESPACE {}").format(sql.Identifier(candidate), sql.Identifier(area)))
            restore(candidate, Path(schema["local_path"]), path)
            with _connect(candidate, autocommit=True) as new:
                new.execute("ANALYZE")
            report = compare(candidate)
            run.record_count = sum(side["new"] for side in report["rows"].values())
            note = {"snapshot_key": key, "checksum": data["checksum_sha256"], "restored_at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "rows": report["rows"], "problems": report["problems"]}
            conn.execute(sql.SQL("COMMENT ON DATABASE {} IS {}").format(sql.Identifier(candidate), sql.Literal(json.dumps(note))))
    return note | {"candidate": candidate}


@traced()
def activate_snapshot(candidate: str | None = None) -> dict[str, Any]:
    """Give the restored copy the name the reader uses. The previous copy keeps its rows under another name."""
    with _maintenance() as conn:
        if candidate is None:
            names = [row["datname"] for row in conn.execute("SELECT datname FROM pg_database WHERE datname LIKE 'openstates\\_%' ORDER BY datname DESC")]
            finished = [name for name in names if _CANDIDATE.fullmatch(name) and described(conn, name)]
            if not finished:
                active_snapshot_key(conn)  # raises when the active copy is of unknown origin: then a restore is missing
                return {"activated": None, "reason": "no restored copy is waiting"}
            candidate = finished[0]
        note = described(conn, candidate) if _CANDIDATE.fullmatch(candidate) else None
        if note is None:
            raise SnapshotRejected(f"{candidate} is not a finished copy")
        if note["problems"]:
            raise SnapshotRejected(f"{candidate} may not replace the active copy: {'; '.join(note['problems'][:5])}")
        before = described(conn, ACTIVE)
        previous = f"openstates_previous_{before['checksum'][:12]}" if before else "openstates_previous_unattested"
        with _connect(candidate, autocommit=True) as new:
            _let_reader_in(new)
        active, waiting, older = (sql.Identifier(name) for name in (ACTIVE, candidate, previous))
        conn.execute(sql.SQL("ALTER DATABASE {} WITH ALLOW_CONNECTIONS false").format(active))
        try:
            conn.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = ANY(%s) AND pid <> pg_backend_pid()", ([ACTIVE, candidate],))
            conn.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(active, older))
            try:
                conn.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(waiting, active))
            except psycopg.Error:
                conn.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(older, active))
                raise
        finally:
            for name in (ACTIVE, previous):
                if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
                    conn.execute(sql.SQL("ALTER DATABASE {} WITH ALLOW_CONNECTIONS true").format(sql.Identifier(name)))
        kept = [row["datname"] for row in conn.execute("SELECT datname FROM pg_database WHERE datname LIKE 'openstates\\_%' ORDER BY 1")]
    return {"activated": candidate, "snapshot_key": note["snapshot_key"], "previous": previous, "older_copies_kept": kept}


def _let_reader_in(conn: Any) -> None:
    """The reader may look at the tables it uses, and at nothing else."""
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (READER,)).fetchone():
        return  # a checkout that reads the copy with its own login
    reader = sql.Identifier(READER)
    conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(conn.info.dbname), reader))
    conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(reader))
    for table in load_openstates_field_inventory():
        conn.execute(sql.SQL("GRANT SELECT ON public.{} TO {}").format(sql.Identifier(table), reader))
