"""Data checks: a clean database passes, a broken one is reported, stored and raised as an anomaly."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database
from typer.testing import CliRunner

from opendiscourse_research import data_checks as dc
from opendiscourse_research.catalog import load_inventory, sync_inventory
from opendiscourse_research.cli import app
from opendiscourse_research.db import connect
from opendiscourse_research.monitor import failed_checks


def test_the_shipped_checks_are_read_only_and_name_real_datasets() -> None:
    datasets = {d["id"] for p in load_inventory()["providers"] for d in p["datasets"]} | {"all"}
    for check in dc.load_checks():
        assert check.dataset in datasets, check.id
        assert check.sql in dc.BUILT_IN or check.sql.lstrip().upper().startswith(("SELECT", "WITH")), check.id


def test_a_repeated_id_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "checks.yaml"
    path.write_text("checks:\n" + "  - {id: a, dataset: all, title: t, sql: SELECT 1}\n" * 2)
    with pytest.raises(ValueError, match="repeated"):
        dc.load_checks(path)
    with pytest.raises(ValueError, match="unknown check"):
        dc.run_checks([], only={"nope"})


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_every_shipped_check_runs_on_an_empty_database_and_claims_nothing(database: None) -> None:
    """On an empty test database 36 of 36 checks once said "passed" (2026-12-25)."""
    results = dc.run_checks(dc.load_checks(), slow=True)
    assert {r["check_id"]: r["problems"] for r in results if r["status"] not in ("pass", "not_loaded")} == {}
    assert {r["check_id"] for r in results if r["status"] == "pass"} == {"kept-files", "report-views-built"}
    assert "2 of" in (last := dc.render_text(results).splitlines()[-1]) and "their data is not loaded" in last
    with connect() as conn:
        assert failed_checks(conn) == [], "data nobody loaded is no alarm"


@pytest.mark.db
def test_a_check_asked_for_by_name_needs_its_data(database: None) -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["check-data"]).exit_code == 0
    assert runner.invoke(app, ["check-data", "--only", "area-tables-complete"]).exit_code == 2


def test_a_check_must_say_what_it_needs(tmp_path: Path) -> None:
    path = tmp_path / "checks.yaml"
    path.write_text("checks:\n  - {id: a, dataset: all, title: t, sql: SELECT 1}\n")
    with pytest.raises(ValueError, match="which data they need: a"):
        dc.load_checks(path)


@pytest.mark.db
def test_a_failure_is_stored_and_raised_until_it_passes_and_a_check_cannot_write(database: None) -> None:
    def run(sql: str) -> str:
        return dc.run_checks([dc.Check("demo", "all", "Demo", sql)])[0]["status"]

    assert run("SELECT 'vote ' || n AS item, 'missing' AS detail FROM generate_series(1, 30) n") == "fail"
    with connect() as conn:
        found = failed_checks(conn)
        stored = conn.execute("SELECT problem_count, jsonb_array_length(problems) AS kept FROM ingest.data_check WHERE check_id = 'demo'").fetchone()
    assert "30 problems, for example vote 1: missing" in found[0]["detail"]
    assert (stored["problem_count"], stored["kept"]) == (30, dc.KEEP)
    assert run("DELETE FROM ingest.data_check RETURNING 'x' AS item, 'y' AS detail") == "could_not_run"
    assert run("SELECT 'x' AS item, 'y' AS detail WHERE false") == "pass"
    with connect() as conn:
        assert failed_checks(conn) == []


@pytest.mark.db
def test_a_confirmed_publisher_error_is_counted_but_only_a_new_problem_fails(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "known_errors.yaml"
    path.write_text('errors:\n  - {id: a, record: check demo, problems: ["row 1: odd"]}\n  - {id: b, record: check demo, problems: ["row 2: odd"]}\n  - {id: c, record: check other}\n')
    known = dc.load_known(path)
    assert known == {"demo": {"row 1: odd", "row 2: odd"}}
    monkeypatch.setattr(dc, "load_known", lambda: known)

    def run(last: int, detail: str = "odd", check_id: str = "demo") -> dict:
        return dc.run_checks([dc.Check(check_id, "all", "Demo", f"SELECT 'row ' || n AS item, '{detail}' AS detail FROM generate_series(1, {last}) n")])[0]

    passed, new = run(2), run(3)
    assert (passed["status"], passed["problem_count"], passed["known"]) == ("pass", 0, 2)
    assert "2 known errors of the publisher" in dc.render_text([passed])
    assert (new["status"], new["problems"], new["known"]) == ("fail", ["row 3: odd"], 2)
    assert run(1, detail="odder")["status"] == "fail", "a changed value is a new problem"
    assert run(1, check_id="other")["status"] == "fail", "an entry without listed problems excuses nothing"


@pytest.mark.db
def test_a_check_can_run_once_per_listed_value(database: None) -> None:
    check = dc.Check("parts", "all", "Parts", "SELECT %(each)s::text AS item, 'odd' AS detail WHERE %(each)s % 2 = 1".replace("% 2", "%% 2"),
                     each="SELECT generate_series(1, 4)")
    result = dc.run_checks([check])[0]
    assert (result["status"], result["problems"]) == ("fail", ["1: odd", "3: odd"])


@pytest.mark.db
def test_a_check_that_a_busy_server_slows_down_gets_a_second_longer_try(database: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dc, "FAST_LIMIT", "100ms")
    monkeypatch.setattr(dc, "SECOND_LIMIT", "20s")
    sleepy = dc.Check("sleepy", "all", "Sleepy", "SELECT 'x' AS item, 'y' AS detail FROM pg_sleep(0.5)")
    said: list[str] = []
    result = dc.run_checks([sleepy], report=said.append)[0]
    assert (result["status"], result["problems"], said[1:]) == ("fail", ["x: y"], ["sleepy: no answer within 100ms"])
    monkeypatch.setattr(dc, "SECOND_LIMIT", "100ms")
    result = dc.run_checks([sleepy])[0]
    assert result["status"] == "could_not_run"
    assert "stopped after 100ms" in result["problems"][0]


def test_a_changed_or_missing_file_is_found(tmp_path: Path) -> None:
    good, changed = tmp_path / "good", tmp_path / "changed"
    good.write_bytes(b"same")
    changed.write_bytes(b"different")
    checksum = hashlib.sha256(b"same").hexdigest()

    class Conn:
        def execute(self, *args: object) -> Conn:
            return self

        def fetchall(self) -> list[dict[str, str]]:
            return [{"artifact_key": p.name, "local_path": str(p), "checksum_sha256": checksum} for p in (good, changed, tmp_path / "gone")]

    assert dc._sampled_files(Conn()) == ["changed: file changed since it was downloaded", "gone: file is missing"]


def test_sampled_files_verifies_deduplicated_archive_members(tmp_path: Path) -> None:
    import zipfile

    archive = tmp_path / "5YRData.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("good.dat", b"archived-same")
        zf.writestr("bad.dat", b"archived-changed")
    checksum = hashlib.sha256(b"archived-same").hexdigest()

    class Conn:
        def execute(self, *args: object) -> Conn:
            return self

        def fetchall(self) -> list[dict[str, object]]:
            return [
                {
                    "artifact_key": "ok-member",
                    "local_path": str(tmp_path / "removed-ok.dat"),
                    "checksum_sha256": checksum,
                    "metadata": {"copy_removed": {"same_bytes_in": str(archive), "member": "good.dat"}},
                },
                {
                    "artifact_key": "bad-member",
                    "local_path": str(tmp_path / "removed-bad.dat"),
                    "checksum_sha256": checksum,
                    "metadata": {"copy_removed": {"same_bytes_in": str(archive), "member": "bad.dat"}},
                },
                {
                    "artifact_key": "missing-member",
                    "local_path": str(tmp_path / "removed-missing.dat"),
                    "checksum_sha256": checksum,
                    "metadata": {"copy_removed": {"same_bytes_in": str(archive), "member": "nope.dat"}},
                },
            ]

    problems = dc._sampled_files(Conn())
    assert problems == [
        "bad-member: file changed since it was downloaded",
        "missing-member: file is missing (and member nope.dat unreadable in 5YRData.zip)",
    ]


@pytest.mark.db
def test_a_report_view_nobody_built_is_named(database: None) -> None:
    """Four views were described in the guides for days before anyone saw that the database lacked them."""
    with connect() as conn:
        assert dc._unbuilt_views(conn) == [], "nothing is expected before the first build"
        conn.execute("CREATE SCHEMA IF NOT EXISTS mart")
        conn.execute("CREATE VIEW mart.mart_county_year AS SELECT 1 AS x")
        missing = dc._unbuilt_views(conn)
        conn.rollback()
    assert any(text.startswith("mart_amendment_votes: not built") for text in missing)
    assert not any(text.startswith("mart_county_year:") for text in missing)


def test_the_file_comparison_counts_every_statistics_table() -> None:
    """The Federal Reserve tables were left out (2026-12-25), so the check would have failed after a good load."""
    pytest.importorskip("duckdb", reason="needs the ingest extra")
    from opendiscourse_research.ingestion.national_statistics import STATISTICS

    [check] = [c for c in dc.load_checks() if c.id == "statistics-match-files"]
    assert {table for product in STATISTICS.values() for table in product.tables} - set(re.findall(r"FROM fact\.(\w+)", check.sql)) == set()
