"""Compressed tables where TimescaleDB is installed, ordinary ones where it is not.

A loader fills a large table in consecutive key ranges. Each range is one chunk (a hidden table of its own), compressed
as soon as it is complete, so the uncompressed copy never holds more than one range. Every query works the same either way.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from psycopg import Connection, sql

from ..config import settings


@dataclass(frozen=True)
class Layout:
    """How one table is cut into ranges and packed: ``interval`` keys per range, ordered inside it and, unless
    ``segment_by`` is empty, kept apart by that column.

    ``direct`` lets sorted rows be written in compressed form at once: about a third faster and a fifteenth of the disk
    log. TimescaleDB does so only for a table without a unique key, so ``prepare`` drops the primary key there, and the
    loader has to prove that no row is repeated. An ordinary table keeps its key.
    """

    schema: str
    table: str
    key: str
    interval: int
    segment_by: str
    order_by: str
    direct: bool = False
    key_type: str = "integer"  # or bigint, as the key column is

    @property
    def name(self) -> str:
        return f"{self.schema}.{self.table}"

    def span(self, value: int) -> tuple[int, int]:
        """First key of the range holding ``value`` and first key after it."""
        low = value - value % self.interval
        return low, low + self.interval


def available(conn: Connection[Any]) -> bool:
    """True when the setting allows compression and this server has TimescaleDB loaded."""
    if settings.table_compression == "off":
        return False
    row = conn.execute(
        "SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'timescaledb') "
        "AND 'timescaledb' = ANY (string_to_array(replace(current_setting('shared_preload_libraries'), ' ', ''), ',')) AS yes"
    ).fetchone()
    return bool(row and row["yes"])


def is_compressed(conn: Connection[Any], layout: Layout) -> bool:
    """True when the table has already been set up for compression."""
    if not conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'").fetchone():
        return False
    return conn.execute(
        "SELECT 1 FROM timescaledb_information.hypertables WHERE hypertable_schema = %s AND hypertable_name = %s", (layout.schema, layout.table)
    ).fetchone() is not None


def prepare(conn: Connection[Any], layout: Layout) -> bool:
    """Set an empty table up for compression if the server can; returns whether it is compressed."""
    if is_compressed(conn, layout):
        return True
    table = sql.Identifier(layout.schema, layout.table)
    if not available(conn) or conn.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(table)).fetchone():
        return False  # a table that already has rows keeps the form it was loaded in
    conn.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
    if layout.direct:
        conn.execute(sql.SQL("ALTER TABLE {} DROP CONSTRAINT IF EXISTS {}").format(table, sql.Identifier(f"{layout.table}_pkey")))
    conn.execute(
        "SELECT create_hypertable(%s::regclass, by_range(%s, %s::bigint), create_default_indexes => false)", (layout.name, layout.key, layout.interval)
    )
    conn.execute(
        sql.SQL("ALTER TABLE {} SET (timescaledb.compress, timescaledb.compress_segmentby = {}, timescaledb.compress_orderby = {})").format(
            table, sql.Literal(layout.segment_by), sql.Literal(layout.order_by))
    )
    return True


def write_direct(conn: Connection[Any], layout: Layout) -> None:
    """For the rest of this transaction, let COPY write rows that arrive in ``order_by`` order compressed at once.

    A server without the setting (TimescaleDB before 2.21) stores them plainly and ``compress_range`` packs them.
    """
    if layout.direct and is_compressed(conn, layout):
        conn.execute(
            "SELECT set_config(name, 'on', true) FROM pg_settings "
            "WHERE name IN ('timescaledb.enable_direct_compress_copy', 'timescaledb.enable_direct_compress_copy_client_sorted')"
        )


def compress_range(conn: Connection[Any], layout: Layout, value: int) -> None:
    """Compress the range holding ``value``; does nothing for an ordinary table."""
    if is_compressed(conn, layout):
        low, high = layout.span(value)
        # The key's index already has the order wanted, so no sort of the wide rows and no temporary files for one.
        conn.execute("SET LOCAL timescaledb.enable_compression_indexscan = on")
        conn.execute(
            f"SELECT compress_chunk(c) FROM show_chunks(%s::regclass, newer_than => %s::{layout.key_type}, older_than => %s::{layout.key_type}) c", (layout.name, low, high)
        )


def clear_range(conn: Connection[Any], layout: Layout, value: int) -> None:
    """Remove every row of the range holding ``value``."""
    clear_keys(conn, layout, *layout.span(value))


def clear_keys(conn: Connection[Any], layout: Layout, low: int, high: int) -> None:
    """Remove every row from ``low`` up to, not including, ``high``; both must be edges of ranges."""
    if low % layout.interval or high % layout.interval:
        raise ValueError(f"{low}-{high} cuts through a range of {layout.name}")
    if is_compressed(conn, layout):
        conn.execute(f"SELECT drop_chunks(%s::regclass, newer_than => %s::{layout.key_type}, older_than => %s::{layout.key_type})", (layout.name, low, high))
        return
    table, key = sql.Identifier(layout.schema, layout.table), sql.Identifier(layout.key)
    conn.execute(sql.SQL("DELETE FROM {} WHERE {} >= %s AND {} < %s").format(table, key, key), (low, high))
