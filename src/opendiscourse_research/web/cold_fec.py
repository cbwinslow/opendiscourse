"""Read-only DuckDB query helper for cold-tier FEC individual contributions Parquet partitions.

Queries Zstd Parquet files under ``DATA_ROOT/cold/fec_indiv/cycle=*/part-*.parquet``
strictly by official FEC committee IDs (``cmte_id``) — never name-matching
contributors to ``core.person``. Excludes ``memo_cd = 'X'`` rows from aggregate
dollar totals and always attaches the mandatory ``52 U.S.C. 30111(a)(4)`` notice.

Degrades gracefully with ``{"available": False, ...}`` when ``duckdb`` is not
installed or no cold-tier Parquet partitions exist locally.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import settings
from ..ingestion.fec_indiv import FEC_INDIV_STATUTORY_NOTICE


def default_cold_root() -> Path:
    """Return the default cold-tier FEC indiv Parquet root inside ``DATA_ROOT``."""
    return Path(settings.data_root) / "cold" / "fec_indiv"


def get_committee_individual_donors(
    committee_ids: list[str],
    *,
    cold_root: Path | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Summarize itemized individual contributions for a list of official FEC committee IDs."""
    clean_ids = sorted({c.strip().upper() for c in committee_ids if c and c.strip()})
    root = cold_root or default_cold_root()
    clamped = max(1, min(int(limit), 100))

    if not clean_ids:
        return {
            "available": False,
            "reason": "No linked official FEC committee IDs found for this person.",
            "committee_ids": [],
            "notice": FEC_INDIV_STATUTORY_NOTICE,
            "summary": None,
            "by_cycle": [],
            "top_states": [],
            "top_employers": [],
            "top_occupations": [],
        }

    try:
        import duckdb
    except ImportError:
        return {
            "available": False,
            "reason": "DuckDB analytics extra is not installed (run: uv sync --extra analytics).",
            "committee_ids": clean_ids,
            "notice": FEC_INDIV_STATUTORY_NOTICE,
            "summary": None,
            "by_cycle": [],
            "top_states": [],
            "top_employers": [],
            "top_occupations": [],
        }

    parquet_files = sorted(root.glob("cycle=*/part-*.parquet"))
    if not parquet_files:
        return {
            "available": False,
            "reason": (
                f"No cold-tier FEC indiv Parquet partitions found under {root}. "
                "Load a cycle with: uv run research-db load-fec-indiv --cycle 2026"
            ),
            "committee_ids": clean_ids,
            "notice": FEC_INDIV_STATUTORY_NOTICE,
            "summary": None,
            "by_cycle": [],
            "top_states": [],
            "top_employers": [],
            "top_occupations": [],
        }

    glob_pattern = str(root / "cycle=*" / "part-*.parquet")
    placeholders = ", ".join(["?"] * len(clean_ids))

    conn = duckdb.connect(":memory:")
    try:
        base_sql = f"""
            FROM read_parquet(?, hive_partitioning=true)
            WHERE cmte_id IN ({placeholders})
        """
        base_params: list[Any] = [glob_pattern, *clean_ids]

        summary_row = conn.execute(
            f"""
            SELECT
                COALESCE(SUM(CASE WHEN COALESCE(memo_cd, '') <> 'X' THEN transaction_amt ELSE 0 END), 0.0) AS total_amount,
                COUNT(*) FILTER (WHERE COALESCE(memo_cd, '') <> 'X') AS contribution_count,
                COUNT(*) FILTER (WHERE memo_cd = 'X') AS memo_excluded_count,
                MIN(cycle) AS earliest_cycle,
                MAX(cycle) AS latest_cycle,
                COUNT(DISTINCT cycle) AS cycles_loaded
            {base_sql}
            """,
            base_params,
        ).fetchone()

        by_cycle_rows = conn.execute(
            f"""
            SELECT
                cycle,
                COALESCE(SUM(transaction_amt), 0.0) AS total_amount,
                COUNT(*) AS contribution_count
            {base_sql}
              AND COALESCE(memo_cd, '') <> 'X'
            GROUP BY cycle
            ORDER BY cycle DESC
            """,
            base_params,
        ).fetchall()

        top_states_rows = conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(TRIM(state), ''), 'UNKNOWN') AS state,
                COALESCE(SUM(transaction_amt), 0.0) AS total_amount,
                COUNT(*) AS contribution_count
            {base_sql}
              AND COALESCE(memo_cd, '') <> 'X'
            GROUP BY 1
            ORDER BY total_amount DESC
            LIMIT ?
            """,
            [*base_params, clamped],
        ).fetchall()

        top_employers_rows = conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(TRIM(employer), ''), 'NOT REPORTED') AS employer,
                COALESCE(SUM(transaction_amt), 0.0) AS total_amount,
                COUNT(*) AS contribution_count
            {base_sql}
              AND COALESCE(memo_cd, '') <> 'X'
            GROUP BY 1
            ORDER BY total_amount DESC
            LIMIT ?
            """,
            [*base_params, clamped],
        ).fetchall()

        top_occupations_rows = conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(TRIM(occupation), ''), 'NOT REPORTED') AS occupation,
                COALESCE(SUM(transaction_amt), 0.0) AS total_amount,
                COUNT(*) AS contribution_count
            {base_sql}
              AND COALESCE(memo_cd, '') <> 'X'
            GROUP BY 1
            ORDER BY total_amount DESC
            LIMIT ?
            """,
            [*base_params, clamped],
        ).fetchall()
    finally:
        conn.close()

    return {
        "available": True,
        "committee_ids": clean_ids,
        "notice": FEC_INDIV_STATUTORY_NOTICE,
        "summary": {
            "total_amount": round(float(summary_row[0]), 2) if summary_row else 0.0,
            "contribution_count": int(summary_row[1]) if summary_row else 0,
            "memo_excluded_count": int(summary_row[2]) if summary_row else 0,
            "earliest_cycle": int(summary_row[3]) if summary_row and summary_row[3] is not None else None,
            "latest_cycle": int(summary_row[4]) if summary_row and summary_row[4] is not None else None,
            "cycles_loaded": int(summary_row[5]) if summary_row else 0,
            "reliability_tier": "established",
        },
        "by_cycle": [
            {"cycle": int(r[0]), "total_amount": round(float(r[1]), 2), "contribution_count": int(r[2])}
            for r in by_cycle_rows
        ],
        "top_states": [
            {"state": str(r[0]), "total_amount": round(float(r[1]), 2), "contribution_count": int(r[2])}
            for r in top_states_rows
        ],
        "top_employers": [
            {"employer": str(r[0]), "total_amount": round(float(r[1]), 2), "contribution_count": int(r[2])}
            for r in top_employers_rows
        ],
        "top_occupations": [
            {"occupation": str(r[0]), "total_amount": round(float(r[1]), 2), "contribution_count": int(r[2])}
            for r in top_occupations_rows
        ],
    }
