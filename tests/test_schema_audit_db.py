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


def test_fk_and_duplicate_detection_semantics(database: None) -> None:
    """Reordered keys cover an FK; partial or INCLUDE-only indexes do not; DESC is not a duplicate."""
    with connect() as conn:
        conn.execute("CREATE SCHEMA audit_probe")
        conn.execute("CREATE TABLE audit_probe.parent (a int, b int, PRIMARY KEY (a, b))")
        for name, cols in (("ok", "(b, a)"), ("incl", "(a) INCLUDE (b)"), ("part", "(a, b) WHERE a > 0")):
            conn.execute(
                f"CREATE TABLE audit_probe.{name} (a int, b int, "
                f"FOREIGN KEY (a, b) REFERENCES audit_probe.parent (a, b))"
            )
            conn.execute(f"CREATE INDEX {name}_idx ON audit_probe.{name} {cols}")
        conn.execute("CREATE TABLE audit_probe.dup (x int, y int)")
        conn.execute("CREATE INDEX dup_asc ON audit_probe.dup (x, y)")
        conn.execute("CREATE INDEX dup_desc ON audit_probe.dup (x, y DESC)")
        report = build_report(conn, limit=500)
        uncovered = {r["table"] for r in report["foreign_keys_without_index"] if r["schema"] == "audit_probe"}
        dups = [r for r in report["duplicate_indexes"] if r["schema"] == "audit_probe"]
        conn.rollback()
    assert uncovered == {"incl", "part"}
    assert dups == []
