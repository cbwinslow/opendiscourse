"""The schema audit reads the catalog only and returns every finding group."""

import json
from collections.abc import Iterator

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect
from opendiscourse_research.schema_audit import build_report, render_text

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        yield

GROUPS = {
    "largest_tables", "unused_indexes", "duplicate_indexes", "foreign_keys_without_index",
    "tables_without_primary_key", "seq_scan_heavy", "dead_tuples", "never_analyzed",
    "type_smells", "search_indexes",
}


def test_report_has_every_group_and_is_json_safe(database: None) -> None:
    with connect() as conn:
        report = build_report(conn, limit=5)
    assert GROUPS <= set(report)
    json.dumps(report, default=str)
    assert "Index and schema audit" in render_text(report)


def test_audit_changes_nothing(database: None) -> None:
    with connect() as conn:
        before = conn.execute("SELECT count(*) AS n FROM pg_class").fetchone()["n"]
        build_report(conn, limit=5)
        after = conn.execute("SELECT count(*) AS n FROM pg_class").fetchone()["n"]
    assert before == after
