"""The lobbying bill-link mart links only citations whose Congress is clear."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from db_cluster import cloned_database
from psycopg.types.json import Jsonb

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.repositories.legislation import register_artifact

MART_SQL = Path(__file__).parents[1] / "dbt/models/marts/mart_lobbying_bill_links.sql"

Link = tuple[str, int, int | None, str, str]


def _mart_query() -> str:
    """Render the mart's SELECT without dbt: only config() and source() are used."""
    sql = re.sub(r"\{\{\s*config\(.*?\)\s*\}\}", "", MART_SQL.read_text())
    sql = re.sub(r"\{\{\s*source\('(\w+)',\s*'(\w+)'\)\s*\}\}", r"\1.\2", sql)
    assert "{{" not in sql
    return sql


@pytest.fixture(scope="module")
def links_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


_DB_CASES: list[tuple[str, list[Link]]] = [
    ("Tariffs under U.S. 232 and U. S. 301 investigations", []),
    ("S. 1234, a bill; H.J.Res. 7", [
        ("hjres", 7, 119, "filing_year", "bill_not_in_warehouse"),
        ("s", 1234, 119, "filing_year", "bill_not_in_warehouse"),
    ]),
    ("Work on the Farm Act. S. 55 in the 119th Congress", [
        ("s", 55, 119, "filing_year", "bill_not_in_warehouse"),
    ]),
    ("H.R. 5376 (117th Congress) implementation; H.R. 1, 119th Congress", [
        ("hr", 1, 119, "stated_with_citation", "bill_not_in_warehouse"),
        ("hr", 5376, 117, "stated_with_citation", "bill_not_in_warehouse"),
    ]),
    ("H.R. 5376, Inflation Reduction Act, 117th Congress", [
        ("hr", 5376, None, "ambiguous", "ambiguous_congress"),
    ]),
]


@pytest.mark.db
@pytest.mark.parametrize(("description", "expected"), _DB_CASES)
def test_citations_resolve_to_the_right_congress(
    links_db: None, description: str, expected: list[Link]
) -> None:
    with connect() as conn:
        artifact = register_artifact(
            "senate.lda_lobbying", "https://example.invalid/f1", "/nonexistent/f1.json", "f1", conn=conn
        )
        conn.execute(
            "INSERT INTO core.document (document_type, source_key, artifact_id, metadata) "
            "VALUES ('senate_lda_filing', 'f1', %s, %s)",
            (artifact["artifact_id"], Jsonb({"filing_year": 2025, "raw": {"lobbying_activities": [{"description": description}]}}),),
        )
        rows = conn.execute(_mart_query()).fetchall()
        conn.rollback()
    found = sorted(
        (r["bill_type"], r["bill_number"], r["inferred_congress"], r["congress_basis"], r["bill_link_status"])
        for r in rows
    )
    assert found == expected


def _report(conn: Any, artifact: Any, key: str, year: int, posted: str, description: str) -> None:
    conn.execute(
        "INSERT INTO core.document (document_type, source_key, artifact_id, published_at, metadata) VALUES ('senate_lda_filing', %s, %s, %s, %s)",
        (key, artifact, posted, Jsonb({"filing_year": year, "raw": {"lobbying_activities": [{"description": description}]}})),
    )


@pytest.mark.db
def test_reports_that_still_name_the_bills_of_the_last_congress(links_db: None) -> None:
    with connect() as conn:
        artifact = register_artifact("senate.lda_lobbying", "https://example.invalid/b", "/nonexistent/b.xml", "b", conn=conn)["artifact_id"]
        bills = {}
        for congress, number, introduced in ((117, "5376", "2021-09-27"), (118, "5376", "2023-09-08"), (118, "7", "2023-01-09"), (117, "3076", "2021-05-11"), (118, "3076", "2023-05-05"), (118, "8", None)):
            bills[congress, number] = conn.execute(
                "INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, introduced_date) VALUES ('us', %s, 'hr', %s, %s) RETURNING bill_id",
                (str(congress), number, introduced),
            ).fetchone()["bill_id"]
        for n, law in enumerate(((117, "5376"), (117, "3076"), (118, "3076"))):
            conn.execute(
                "INSERT INTO core.bill_law (bill_id, source_artifact_id, source_member, source_ordinal, law_type, law_number) VALUES (%s, %s, 'm', %s, 'Public Law', %s)",
                (bills[law], artifact, n, f"{law[0]}-{n + 1}"),
            )
        # posted_at is UTC: 02:00 on the 8th is still the 7th in Washington
        _report(conn, artifact, "early", 2023, "2023-09-08T02:00:00+00:00", "H.R. 5376, Inflation Reduction Act; H.R. 7; H.R. 8")
        _report(conn, artifact, "same day", 2023, "2023-09-08T15:00:00+00:00", "H.R. 5376; H.R. 3076")
        _report(conn, artifact, "stated", 2023, "2023-10-20T15:00:00+00:00", "H.R. 5376 (118th Congress)")
        _report(conn, artifact, "in time", 2022, "2022-10-20T15:00:00+00:00", "H.R. 5376")
        rows = conn.execute(_mart_query()).fetchall()
        conn.rollback()
    found = {(r["filing_uuid"], r["bill_number"]): (r["bill_id"], r["bill_link_status"], r["earlier_law_congress"]) for r in rows}
    linked = "matched_by_identifier"
    assert found == {
        ("early", 5376): (None, "introduced_after_report", 117),
        ("early", 7): (bills[118, "7"], linked, None),
        ("early", 8): (bills[118, "8"], linked, None),
        ("same day", 5376): (bills[118, "5376"], linked, 117),
        ("same day", 3076): (bills[118, "3076"], linked, None),
        ("stated", 5376): (bills[118, "5376"], linked, None),
        ("in time", 5376): (bills[117, "5376"], linked, None),
    }
