"""Read-only audit of indexes, keys and column types from the Postgres catalog.

Everything here reads ``pg_catalog`` statistics only; no user table is scanned
and nothing is changed. Findings are advice for a human, never an automatic fix.
"""

from __future__ import annotations

from typing import Any

from psycopg import Connection

from .repositories import schema_audit as sql

MIN_INDEX_BYTES = 8 * 1024 * 1024
MIN_SEQ_ROWS = 100_000


def _human(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def build_report(conn: Connection, *, limit: int = 25) -> dict[str, Any]:
    """Collect every finding group and the stats-reset caveat."""

    def run(query: str, **params: Any) -> list[dict[str, Any]]:
        return conn.execute(query, params).fetchall()

    stats_reset = conn.execute(
        "SELECT stats_reset FROM pg_stat_database WHERE datname = current_database()"
    ).fetchone()
    return {
        "stats_reset": stats_reset["stats_reset"] if stats_reset else None,
        "largest_tables": run(sql.LARGEST_TABLES, limit=limit),
        "unused_indexes": run(sql.UNUSED_INDEXES, limit=limit, min_bytes=MIN_INDEX_BYTES),
        "duplicate_indexes": run(sql.DUPLICATE_INDEXES, limit=limit),
        "foreign_keys_without_index": run(sql.FOREIGN_KEYS_WITHOUT_INDEX, limit=limit),
        "tables_without_primary_key": run(sql.TABLES_WITHOUT_PRIMARY_KEY, limit=limit),
        "seq_scan_heavy": run(sql.SEQ_SCAN_HEAVY, limit=limit, min_rows=MIN_SEQ_ROWS),
        "dead_tuples": run(sql.DEAD_TUPLES, limit=limit),
        "never_analyzed": run(sql.NEVER_ANALYZED, limit=limit),
        "type_smells": run(sql.TYPE_SMELLS, limit=limit),
        "search_indexes": run(sql.SEARCH_INDEXES, limit=limit),
    }


def render_text(report: dict[str, Any]) -> str:
    """Render the report for a terminal, with the caveat that scan counts are since a reset."""
    out = [f"Index and schema audit (statistics since {report['stats_reset']})"]
    out.append(
        "Caution: 'unused' means no scans since that date; a rarely used index "
        "(yearly report, constraint check) may still matter. Review before dropping."
    )

    def section(title: str, rows: list[dict[str, Any]], line) -> None:
        out.append(f"\n{title} ({len(rows)})")
        out.extend(f"  {line(r)}" for r in rows) if rows else out.append("  none")

    section("Largest tables", report["largest_tables"],
            lambda r: f"{r['schema']}.{r['table']}  ~{r['approx_rows']:,} rows  "
                      f"{_human(r['total_bytes'])} (indexes {_human(r['index_bytes'])})")
    section("Unused indexes (>= 8 MB)", report["unused_indexes"],
            lambda r: f"{r['schema']}.{r['index']} on {r['table']}  {_human(r['bytes'])}")
    section("Duplicate indexes", report["duplicate_indexes"],
            lambda r: f"{r['schema']}.{r['table']}: {', '.join(r['indexes'])}  {_human(r['bytes'])}")
    section("Foreign keys with no covering index", report["foreign_keys_without_index"],
            lambda r: f"{r['schema']}.{r['table']} ({', '.join(r['columns'])}) "
                      f"~{r['approx_rows']:,} rows")
    section("Tables without a primary key", report["tables_without_primary_key"],
            lambda r: f"{r['schema']}.{r['table']} ~{r['approx_rows']:,} rows")
    section("Mostly sequential scans on big tables", report["seq_scan_heavy"],
            lambda r: f"{r['schema']}.{r['table']}  seq={r['seq_scan']:,} idx={r['idx_scan'] or 0:,}")
    section("Dead rows over 20%", report["dead_tuples"],
            lambda r: f"{r['schema']}.{r['table']}  dead={r['dead_rows']:,} live={r['live_rows']:,}")
    section("Never analyzed", report["never_analyzed"],
            lambda r: f"{r['schema']}.{r['table']}  ~{r['live_rows']:,} rows")
    section("Column type smells (heuristic)", report["type_smells"],
            lambda r: f"{r['schema']}.{r['table']}.{r['column']} {r['type']}: {r['smell']}")
    section("Search indexes (GIN/GiST/BRIN/vector)", report["search_indexes"],
            lambda r: f"{r['schema']}.{r['index']} [{r['method']}] on {r['table']}  {_human(r['bytes'])}")
    return "\n".join(out)
