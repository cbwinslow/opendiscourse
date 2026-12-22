"""The lobbying bill-link mart links only citations whose Congress is clear."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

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
