"""A backup of a compressed table: its rows are left out, it restores, and the loader fills it again.

Runs where the test server is a container with TimescaleDB, named by OPENDISCOURSE_TEST_CONTAINER, because pg_dump
must be at least as new as the server. The CI job ``compressed`` sets it.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest
from db_cluster import _release_engines, cloned_database

pytest.importorskip("duckdb", reason="needs the ingest extra")

from test_acs_areas import _load, _package, _rows

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import PROJECT_ROOT, settings
from opendiscourse_research.ingestion import acs_areas as aa

CONTAINER = os.environ.get("OPENDISCOURSE_TEST_CONTAINER", "")
pytestmark = [pytest.mark.db, pytest.mark.skipif(not CONTAINER, reason="needs a test server in a named container")]


def _run(*command: str) -> str:
    done = subprocess.run(["docker", "exec", CONTAINER, *command], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


def _left_out() -> list[str]:
    script = (PROJECT_ROOT / "scripts/ops/backup_opendiscourse.sh").read_text(encoding="utf-8")
    found = re.search(r'EXCLUDE_DATA="\$\{OPENDISCOURSE_BACKUP_EXCLUDE_DATA:-([^}]*)\}"', script)
    assert found
    return found[1].split()


def test_backup_restores_and_reloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "free_space_floor_gb", 0)
    monkeypatch.setattr(settings, "table_compression", "auto")
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    with cloned_database() as name:
        sync_inventory()
        _package(tmp_path / "in")
        assert _load()["compressed"] is True
        values = _rows("SELECT * FROM fact.acs_area_value ORDER BY 1, 2")
        dump, target = f"/tmp/{name}.dump", f"{name}_restored"
        try:
            _run("pg_dump", "-U", "postgres", "-Fc", "--no-owner", "--no-acl", f"--file={dump}", *(f"--exclude-table-data={p}" for p in _left_out()), name)
            assert " EXTENSION - timescaledb " in _run("pg_restore", "--list", dump)  # what restore_drill.sh looks for
            assert "331097593" not in _run("pg_restore", "-f", "-", dump)
            _run("createdb", "-U", "postgres", target)
            _run("psql", "-U", "postgres", "-d", target, "-c", "CREATE EXTENSION timescaledb", "-c", "SELECT timescaledb_pre_restore()")
            _run("pg_restore", "-U", "postgres", "--no-owner", "--no-acl", "--exit-on-error", "-d", target, dump)
            _run("psql", "-U", "postgres", "-d", target, "-c", "SELECT timescaledb_post_restore()")
            original = settings.database_url
            settings.database_url = original.replace(name, target)
            _release_engines()
            try:
                assert _rows("SELECT count(*) FROM fact.acs_area_value") == [(0,)] and _rows("SELECT count(*) FROM fact.acs_area_table") == [(0,)]
                result = _load()
                assert (result["compressed"], result["tables_loaded"]) == (True, 3)
                assert _rows("SELECT * FROM fact.acs_area_value ORDER BY 1, 2") == values
            finally:
                _release_engines()
                settings.database_url = original
        finally:
            _run("dropdb", "-U", "postgres", "--if-exists", "--force", target)
            _run("rm", "-f", dump)
