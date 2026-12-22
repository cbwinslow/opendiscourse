"""SQL for House stock trade reports, their trades and the reviewed member link."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg

LINK_WINDOW_DAYS = 45  # a trade must be reported within 45 days, so a report can cover an earlier seat holder

_TRADE = (
    "document_id", "line_number", "transaction_id", "owner_code", "asset", "ticker", "asset_type_code", "transaction_type", "is_partial_sale",
    "traded_on", "notified_on", "amount_text", "amount_low", "amount_high", "gain_over_200", "filing_status", "held_in", "description", "location", "comments",
)
_REPORT = (
    "document_id", "doc_id", "filing_year", "filed_on", "source_artifact_id", "read_status", "filer_status", "seat", "signed_on", "trades_expected", "report_text",
)


def listed_reports(conn: psycopg.Connection, year: int) -> list[dict[str, Any]]:
    """Every trade report the House index lists for a year (``load-house-fd`` loads the index)."""
    return conn.execute(
        "SELECT document_id, metadata->>'doc_id' AS doc_id, (metadata->>'year')::int AS filing_year, "
        "(published_at AT TIME ZONE 'UTC')::date AS filed_on, canonical_url AS url FROM core.document "
        "WHERE document_type = 'house_financial_disclosure' AND metadata->>'filing_type' = 'P' AND metadata->>'year' = %s ORDER BY 2",
        (str(year),),
    ).fetchall()


def save_reports(conn: psycopg.Connection, reports: Iterable[dict[str, Any]]) -> dict[str, int]:
    """Replace each report and its trades, so a better reader can be rerun over the kept files."""
    counts = {"reports": 0, "trades": 0}
    with conn.cursor() as cur:
        for item in reports:
            cur.execute("DELETE FROM fact.house_trade_report WHERE document_id = %s", (item["document_id"],))
            cur.execute(
                f"INSERT INTO fact.house_trade_report ({', '.join(_REPORT)}) VALUES ({', '.join(['%s'] * len(_REPORT))})",
                [item[name] for name in _REPORT],
            )
            rows = [{**trade, "document_id": item["document_id"], "line_number": n} for n, trade in enumerate(item["trades"], start=1)]
            cur.executemany(
                f"INSERT INTO fact.house_trade ({', '.join(_TRADE)}) VALUES ({', '.join(['%s'] * len(_TRADE))})",
                [[row[name] for name in _TRADE] for row in rows],
            )
            counts["reports"] += 1
            counts["trades"] += len(rows)
    return counts


def link_candidates(conn: psycopg.Connection, year: int | None = None) -> list[dict[str, Any]]:
    """Reports with everyone who held the listed seat at any time in the reporting window before filing."""
    return conn.execute(
        """
        SELECT r.document_id, r.filer_status, r.seat, d.metadata->>'state_dst' AS listed_seat, d.metadata->>'last' AS filed_last,
               coalesce(jsonb_agg(DISTINCT jsonb_build_object('person_id', m.person_id, 'family_name', p.family_name, 'full_name', p.full_name))
                        FILTER (WHERE m.person_id IS NOT NULL), '[]') AS holders
        FROM fact.house_trade_report r
        JOIN core.document d USING (document_id)
        LEFT JOIN core.membership m ON m.role = 'representative' AND m.metadata->>'state' = left(d.metadata->>'state_dst', 2)
             AND lpad(coalesce(m.metadata->>'district', '0'), 2, '0') = right(d.metadata->>'state_dst', 2)
             AND m.start_date <= r.filed_on AND coalesce(m.end_date, 'infinity') >= r.filed_on - %(window)s
             AND EXISTS (SELECT 1 FROM core.person_identifier i WHERE i.person_id = m.person_id AND i.namespace = 'bioguide')
        LEFT JOIN core.person p ON p.person_id = m.person_id
        WHERE (%(year)s::int IS NULL OR r.filing_year = %(year)s)
        GROUP BY 1, 2, 3, 4, 5
        """,
        {"window": LINK_WINDOW_DAYS, "year": year},
    ).fetchall()


def save_links(conn: psycopg.Connection, links: Iterable[tuple[Any, str, Any]]) -> None:
    """Store ``(person_id or None, link_status, document_id)`` for each report."""
    with conn.cursor() as cur:
        cur.executemany("UPDATE fact.house_trade_report SET person_id = %s, link_status = %s WHERE document_id = %s", list(links))
