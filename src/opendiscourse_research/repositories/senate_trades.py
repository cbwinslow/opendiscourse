"""SQL for Senate periodic transaction reports and trades (``disclosures.senate_trades``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

_REPORT_COLS = (
    "report_id",
    "report_kind",
    "filing_year",
    "filed_on",
    "filed_on_text",
    "report_title",
    "report_url",
    "is_amendment",
    "first_name",
    "last_name",
    "office",
    "heading_name",
    "read_status",
    "trades_expected",
    "source_artifact_id",
    "source_run_id",
    "person_id",
    "link_status",
    "raw_record",
)

_TRADE_COLS = (
    "report_id",
    "line_number",
    "published_row_number",
    "traded_on",
    "traded_on_text",
    "owner",
    "ticker",
    "ticker_text",
    "asset_name",
    "asset_type",
    "transaction_type",
    "transaction_type_text",
    "is_partial_sale",
    "amount_text",
    "amount_low",
    "amount_high",
    "comment",
    "raw_record",
)


def completed_report_ids(conn: psycopg.Connection, year: int | None = None) -> set[str]:
    """Report IDs already finished (``read``, ``empty``, or ``paper``), for safe resume."""
    if year is None:
        rows = conn.execute(
            "SELECT report_id FROM fact.senate_trade_report "
            "WHERE read_status IN ('read', 'empty', 'paper')"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT report_id FROM fact.senate_trade_report "
            "WHERE filing_year = %s AND read_status IN ('read', 'empty', 'paper')",
            (year,),
        ).fetchall()
    return {row["report_id"] for row in rows}


def save_reports(
    conn: psycopg.Connection,
    reports: Iterable[dict[str, Any]],
    *,
    run_id: Any,
) -> dict[str, int]:
    """Replace each fetched report and its trades atomically."""
    counts = {"reports": 0, "trades": 0}
    with conn.cursor() as cur:
        for item in reports:
            cur.execute("DELETE FROM fact.senate_trade_report WHERE report_id = %s", (item["report_id"],))
            cur.execute(
                f"INSERT INTO fact.senate_trade_report ({', '.join(_REPORT_COLS)}) "
                f"VALUES ({', '.join(['%s'] * len(_REPORT_COLS))})",
                [
                    run_id if col == "source_run_id"
                    else Jsonb(item[col]) if col == "raw_record"
                    else item[col]
                    for col in _REPORT_COLS
                ],
            )
            trades = item.get("trades") or []
            if trades:
                cur.executemany(
                    f"INSERT INTO fact.senate_trade ({', '.join(_TRADE_COLS)}) "
                    f"VALUES ({', '.join(['%s'] * len(_TRADE_COLS))})",
                    [
                        [
                            item["report_id"] if col == "report_id"
                            else idx if col == "line_number"
                            else Jsonb(trade[col]) if col == "raw_record"
                            else trade[col]
                            for col in _TRADE_COLS
                        ]
                        for idx, trade in enumerate(trades, start=1)
                    ],
                )
            counts["reports"] += 1
            counts["trades"] += len(trades)
    return counts
