"""Restoring a monthly OpenStates copy and switching to it, against a stand-in server: no database is created, renamed or dropped here."""

from __future__ import annotations

import json
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Self

import psycopg
import pytest

from opendiscourse_research.config import settings
from opendiscourse_research.ingestion import openstates_restore as osr

FIELDS = {"opencivicdata_bill": {"id", "title"}}


class Server:
    """Remembers its databases and their notes, and every statement that would change them."""

    def __init__(self) -> None:
        self.notes: dict[str, str | None] = {osr.ACTIVE: None}
        self.done: list[str] = []
        self.fail_on = "nothing"
        self.folder = "/"

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *error: object) -> None:
        return None

    def execute(self, statement: object, values: tuple[object, ...] = ()) -> SimpleNamespace:
        text = statement if isinstance(statement, str) else statement.as_string(None)  # type: ignore[attr-defined]
        rows: list[dict[str, object]] = []
        if "shobj_description" in text:
            rows = [{"note": self.notes[str(values[0])]}] if values[0] in self.notes else []
        elif "pg_tablespace_location" in text:
            rows = [{"name": "bigdisk", "folder": self.folder}]
        elif text.startswith("SELECT 1 FROM pg_database"):
            rows = [{"?column?": 1}] if values[0] in self.notes else []
        elif text.startswith("SELECT datname"):
            rows = [{"datname": name} for name in sorted(self.notes, reverse="DESC" in text) if name.startswith("openstates_")]
        elif not text.startswith("SELECT"):
            if self.fail_on in text:
                raise psycopg.OperationalError("the server refused")
            self.done.append(text)
            names = text.replace('"', "").split()
            if text.startswith("CREATE DATABASE"):
                self.notes[names[2]] = None
            elif text.startswith("DROP DATABASE"):
                self.notes.pop(names[4], None)
            elif "RENAME TO" in text:
                self.notes[names[-1]] = self.notes.pop(names[2])
            elif text.startswith("COMMENT"):
                self.notes[names[3]] = text.split(" IS ", 1)[1].strip("'")
        return _Rows(rows)


class _Rows(list):  # type: ignore[type-arg]
    def fetchone(self) -> object:
        return self[0] if self else None

    def fetchall(self) -> object:
        return list(self)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Server:
    made = Server()
    kept = {}
    for kind in ("data", "schema"):
        path = tmp_path / f"{kind}.pgdump"
        path.write_text(kind)
        kept[f"{kind}-2026-12"] = {"local_path": str(path), "checksum_sha256": sha256(path.read_bytes()).hexdigest()}
    monkeypatch.setattr(osr, "current_artifacts", lambda dataset: kept)
    monkeypatch.setattr(osr, "load_openstates_field_inventory", lambda: FIELDS)
    monkeypatch.setattr(osr, "_maintenance", lambda: made)
    monkeypatch.setattr(osr, "_connect", lambda database, autocommit=False: nullcontext(SimpleNamespace(execute=lambda *a: None)))
    monkeypatch.setattr(osr, "_let_reader_in", lambda conn: None)
    monkeypatch.setattr(osr, "IngestionRun", lambda *a, **k: nullcontext(SimpleNamespace(record_count=0)))
    monkeypatch.setattr(settings, "free_space_floor_gb", 0)
    monkeypatch.setattr(osr, "compare", lambda name: {"rows": {"opencivicdata_bill": {"new": 11, "old": 10}}, "problems": []})
    return made


def _restore(**options: object) -> dict[str, object]:
    return osr.restore_snapshot(**{"restore": lambda name, schema, data: None, "tables": lambda path: {"public.opencivicdata_bill"}, **options})  # type: ignore[arg-type]


def test_a_new_month_replaces_the_active_copy_and_the_old_one_stays(server: Server) -> None:
    with pytest.raises(ValueError, match="does not say which file"):
        osr.active_snapshot_key(server)
    report = _restore()
    candidate = str(report["candidate"])
    assert candidate.startswith("openstates_202612_") and server.notes[osr.ACTIVE] is None, "restoring leaves the active copy alone"
    assert _restore()["already_restored"]
    done = osr.activate_snapshot()
    assert (done["activated"], done["previous"]) == (candidate, "openstates_previous_unattested")
    assert set(server.notes) == {osr.ACTIVE, "openstates_previous_unattested"}, "the previous copy is renamed, not removed"
    assert osr.active_snapshot_key(server) == "data-2026-12"
    assert server.done[-1].endswith("ALLOW_CONNECTIONS true") and _restore()["already_active"]
    assert osr.activate_snapshot()["activated"] is None


def test_the_copy_goes_to_the_disk_of_the_active_one(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    """The server's default area was on a disk with 54 GB free; filling it would have stopped every database."""
    asked: list[Path] = []
    server.folder = "/var"
    monkeypatch.setattr(osr.shutil, "disk_usage", lambda folder: asked.append(folder) or SimpleNamespace(free=1 << 60))
    _restore()
    assert asked == [Path("/var")]
    assert any(text.startswith("CREATE DATABASE") and text.endswith('TABLESPACE "bigdisk"') for text in server.done)


def test_a_failed_switch_is_undone(server: Server) -> None:
    candidate = str(_restore()["candidate"])
    server.fail_on = f'"{candidate}" RENAME'
    with pytest.raises(psycopg.Error, match="refused"):
        osr.activate_snapshot()
    assert set(server.notes) == {osr.ACTIVE, candidate} and server.notes[osr.ACTIVE] is None
    assert server.done[-1] == f'ALTER DATABASE "{osr.ACTIVE}" WITH ALLOW_CONNECTIONS true'


def test_a_copy_with_problems_or_of_unknown_origin_is_refused(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(osr, "compare", lambda name: {"rows": {}, "problems": ["md has 1 bills, the active copy 100"]})
    candidate = str(_restore()["candidate"])
    with pytest.raises(osr.SnapshotRejected, match="md has 1 bills"):
        osr.activate_snapshot(candidate)
    server.notes[candidate] = None  # cut off before it was finished
    for name in (candidate, "opendiscourse", "openstates"):
        with pytest.raises(osr.SnapshotRejected, match="not a finished copy"):
            osr.activate_snapshot(name)


def test_damaged_files_and_a_full_disk_stop_before_anything_is_created(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(osr.SnapshotRejected, match="no rows for public.opencivicdata_bill"):
        _restore(tables=lambda path: set())
    monkeypatch.setattr(settings, "free_space_floor_gb", 10**9)
    with pytest.raises(osr.SnapshotRejected, match="GB free"):
        _restore()
    server.folder = "/no/such/folder"
    with pytest.raises(osr.SnapshotRejected, match="cannot see how much space"):
        _restore()
    monkeypatch.setattr(osr, "checksum", lambda path: "other")
    with pytest.raises(osr.SnapshotRejected, match="not the file that was downloaded"):
        _restore()
    monkeypatch.setattr(osr, "current_artifacts", lambda dataset: {"data-2026-12": {"local_path": "/x"}})
    with pytest.raises(FileNotFoundError, match="data-2026-12 are not kept"):
        _restore()
    assert server.done == []


@pytest.mark.parametrize(("shape", "rows", "bills", "problem"), [
    ({"id": "integer"}, 100, {"md": 100}, "opencivicdata_bill no longer has title"),
    ({"id": "bigint", "title": "text"}, 100, {"md": 100}, "opencivicdata_bill has another type for id"),
    ({"id": "integer", "title": "text", "mood": "text"}, 100, {"md": 100}, "opencivicdata_bill has new columns that the field list does not describe: mood"),
    ({"id": "integer", "title": "text"}, 97, {"md": 100}, "opencivicdata_bill has 97 rows, the active copy 100"),
    ({"id": "integer", "title": "text"}, 100, {"md": 90}, "md has 90 bills, the active copy 100"),
    ({"id": "integer", "title": "text"}, 99, {"md": 99, "de": 1}, None),
])
def test_what_keeps_a_copy_from_being_used(monkeypatch: pytest.MonkeyPatch, shape: dict[str, str], rows: int, bills: dict[str, int], problem: str | None) -> None:
    monkeypatch.setattr(osr, "load_openstates_field_inventory", lambda: FIELDS)
    monkeypatch.setattr(osr, "load_unlinked_tables", lambda: ({}, set()))
    monkeypatch.setattr(osr, "_connect", lambda name: nullcontext(SimpleNamespace(name=name, execute=lambda q: _Rows([{"n": rows if name == "new" else 100}]))))
    monkeypatch.setattr(osr, "_shape", lambda conn: {"opencivicdata_bill": shape if conn.name == "new" else {"id": "integer", "title": "text"}})
    monkeypatch.setattr(osr, "_bills", lambda conn: bills if conn.name == "new" else {"md": 100})
    assert osr.compare("new")["problems"] == ([problem] if problem else [])


def test_a_table_nobody_described_keeps_a_copy_from_being_used(monkeypatch: pytest.MonkeyPatch) -> None:
    """25 tables with rows were never loaded, because only the linked tables were compared."""
    held = {"new": {"event": 5, "added": 7, "site": 1, "late": 2, "news": 3}, "old": {"event": 50, "site": 0}}
    monkeypatch.setattr(osr, "load_openstates_field_inventory", dict)
    monkeypatch.setattr(osr, "load_unlinked_tables", lambda: ({"event": {"id"}, "added": {"id"}}, {"site", "late"}))
    monkeypatch.setattr(osr, "_connect", lambda name: nullcontext(SimpleNamespace(name=name, execute=lambda q: _Rows([{"n": held[name][q.as_string(None).split('"')[1]]}]))))
    monkeypatch.setattr(osr, "_shape", lambda conn: {table: {"id": "integer"} for table in held[conn.name]})
    monkeypatch.setattr(osr, "_bills", lambda conn: {})
    report = osr.compare("new", "old")
    assert report["problems"] == ["new tables that the field list does not describe: news", "late is listed as empty and now has rows", "site is listed as empty and now has rows"]
    assert report["rows"] == {"added": {"new": 7, "old": 0}, "event": {"new": 5, "old": 50}}, "a table that nothing reads yet is counted, not judged"


def test_the_note_survives_as_json(server: Server) -> None:
    candidate = str(_restore()["candidate"])
    assert json.loads(str(server.notes[candidate]))["rows"] == {"opencivicdata_bill": {"new": 11, "old": 10}}
