"""The agencies' dataset lists: no record is lost, a cut-off or refused list removes nothing, and news is what the agency changed."""

from __future__ import annotations

import gzip
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
from db_cluster import cloned_database
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.cli import app
from opendiscourse_research.config import settings
from opendiscourse_research.data_checks import load_checks, run_checks
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.published_datasets import (
    PublishedDatasetsConnector,
    read_list,
    rules,
)
from opendiscourse_research.repositories.published_datasets import (
    lock_list,
    search_published,
)
from opendiscourse_research.web.api import create_app


def _record(number: int, **fields: Any) -> dict[str, Any]:
    return {"identifier": f"id-{number}", "title": f"Dataset {number}", "description": "Counts by county", "modified": "2026-01-01", **fields}


def _list(*records: dict[str, Any]) -> bytes:
    return json.dumps({"dataset": records}).encode()


def test_entries_under_one_identifier_share_a_row_and_none_is_lost() -> None:
    old, new = _record(1, title="Old name"), _record(1, title="New name", modified="2026-05-01")
    rows, records = read_list(_list(old, new, new, {"id": "fema-1", "name": "Floods"}, {"title": "No number"}), "cms")
    assert records == 5 == sum(row["listed"] for row in rows)
    first, fema, unnamed = rows
    assert (first["title"], first["record"], first["other_records"], first["listed"]) == ("New name", new, [old], 3)
    assert (fema["record_key"], fema["title"]) == ("fema-1", "Floods") and unnamed["record_key"].startswith("sha256:")
    with pytest.raises(ValueError):
        read_list(b"<html>Request Rejected</html>", "cms", allow_empty=True)
    for empty in (b"[]", b'{"dataset": []}'):
        assert read_list(empty, "cms", allow_empty=True) == ([], 0)
        with pytest.raises(ValueError):
            read_list(empty, "cms")
    with pytest.raises(ValueError):
        read_list(b'{"error": "try later"}', "cms", allow_empty=True)


def test_the_check_names_every_agency_the_loader_reads() -> None:
    [check] = [c for c in load_checks() if c.id == "published-datasets-fresh"]
    assert set(re.findall(r"\('([a-z.]+)'\)", check.sql)) == set(rules().CATALOGS)


class _Agencies:
    def __init__(self) -> None:
        self.lists: dict[str, bytes | int] = {"cms": _list(*(_record(n) for n in range(10))), "cdc": _list(_record(1, title="Medicaid enrollment", keyword=["health"]))}

    def answer(self, request: httpx.Request) -> httpx.Response:
        [name] = [n for n in self.lists if rules().CATALOGS[n] == str(request.url)]
        reply = self.lists[name]
        return httpx.Response(reply) if isinstance(reply, int) else httpx.Response(200, content=reply)

    def load(self, **options: Any) -> dict[str, Any]:
        connector = PublishedDatasetsConnector(tuple(self.lists), client=httpx.Client(transport=httpx.MockTransport(self.answer)), **options)
        run_connector(connector)
        return connector.result


@pytest.fixture
def agencies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Agencies]:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    with cloned_database():
        sync_inventory()
        yield _Agencies()


def _one(statement: str) -> Any:
    with connect() as conn:
        return next(iter(conn.execute(statement).fetchone().values()))


def _check() -> str:
    [result] = run_checks(load_checks(), only={"published-datasets-complete"})
    return str(result["status"])


def _counts(result: dict[str, Any], name: str = "cms") -> tuple[int, ...]:
    return tuple(result["lists"][name][k] for k in ("new", "changed", "unchanged", "removed"))


@pytest.mark.db
def test_new_changed_and_removed_datasets_are_told_apart(agencies: _Agencies) -> None:
    first = agencies.load()
    assert _counts(first) == (10, 0, 0, 0) and first["problems"] == {}
    assert _counts(agencies.load()) == (0, 0, 10, 0)
    assert _one("SELECT count(*) FROM ingest.artifact WHERE dataset_id = 'federal.published_datasets'") == 2, "the same content is kept once"
    kept = Path(_one("SELECT local_path FROM ingest.artifact WHERE artifact_key = 'list:cms'"))
    assert gzip.decompress(kept.read_bytes()) == agencies.lists["cms"]

    agencies.lists["cms"] = _list(_record(0, modified="2026-02-02"), *(_record(n) for n in range(1, 9)), _record(77))
    assert _counts(agencies.load()) == (1, 1, 8, 1)
    assert _one("SELECT string_agg(record_key, ',' ORDER BY record_key) FROM catalog.published_dataset WHERE changed_at > first_seen_at") == "id-0"
    assert _one("SELECT record_key FROM catalog.published_dataset WHERE removed_at IS NOT NULL") == "id-9"
    agencies.lists["cms"] = _list(*(_record(n) for n in range(10)))
    assert _counts(agencies.load()) == (0, 2, 8, 1), "a dataset that comes back is shown again"
    assert _check() == "pass"


@pytest.mark.db
def test_a_refused_or_cut_off_list_removes_nothing(agencies: _Agencies) -> None:
    agencies.load()
    agencies.lists |= {"cms": 403, "cdc": _list(_record(1, title="Medicaid enrollment"))}
    refused = agencies.load()
    assert _one("SELECT status FROM ingest.run ORDER BY started_at DESC LIMIT 1") == "partial", "a load with gaps is not a clean success"
    assert "403" in refused["problems"]["cms"] and "cdc" in refused["lists"]
    agencies.lists["cms"] = _list(_record(1), _record(2))
    cut = agencies.load()
    assert _counts(cut)[3] == 0 and "--accept-short" in cut["problems"]["cms"]
    assert _one("SELECT count(*) FROM catalog.published_dataset WHERE catalog = 'cms' AND removed_at IS NULL") == 10
    assert _check() == "fail"
    assert _counts(agencies.load(accept_short=True))[3] == 8
    agencies.lists["cms"] = _list()
    assert "cms" in agencies.load()["problems"] and _counts(agencies.load(accept_short=True))[3] == 2, "an agency may withdraw everything"
    agencies.lists = {"cms": 500}
    with pytest.raises(RuntimeError, match="no list could be read"):
        agencies.load()


@pytest.mark.db
def test_two_loads_of_one_list_wait_for_each_other(agencies: _Agencies) -> None:
    with connect() as first, connect() as second:
        lock_list(first, "federal.published_datasets", "list:cms")
        second.execute("SET lock_timeout = '200ms'")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            lock_list(second, "federal.published_datasets", "list:cms")


@pytest.mark.db
def test_the_search_finds_the_start_of_a_word_and_ranks_titles_first(agencies: _Agencies) -> None:
    agencies.lists["cms"] = _list(_record(1, description="People who enroll in Medicaid, by county"), _record(2), _record(3, description="x" * 3000 + " word" * 200_000))
    command = ["find-dataset", "--published", "medicaid", "enroll"]
    assert "load-dataset-lists" in CliRunner().invoke(app, command).output, "an empty table is not an answer"
    agencies.load()
    page = CliRunner().invoke(app, command)
    assert page.exit_code == 0 and "cdc | Medicaid enrollment" in page.output and "2 of 2 matches in 4 published datasets" in page.output
    with connect() as conn:
        found = search_published(conn, ["medicaid", "enroll"])
        assert [d["title"] for d in found["datasets"]] == ["Medicaid enrollment", "Dataset 1"] and found["found"] == 2
        assert search_published(conn, ["medicaid"], keys=["no such key"])["found"] == 0
        assert search_published(conn, ["it's & | !"])["found"] == 0
        with pytest.raises(ValueError, match="at least one word"):
            search_published(conn, ["--"])


def _no_inventory(*_: object, **__: object) -> None:
    raise FileNotFoundError("inventory/sources.yaml")


@pytest.mark.db
def test_the_website_shows_what_we_hold_beside_what_agencies_publish(agencies: _Agencies, monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(create_app())
    ask = {"q": "medicaid enroll"}
    assert client.get("/api/datasets/search", params=ask).json()["listed"] == 0
    agencies.load()
    found = client.get("/api/datasets/search", params=ask).json()
    assert [d["title"] for d in found["datasets"]] == ["Medicaid enrollment"] and found["listed"] == 11
    assert client.get("/api/datasets/search", params={"q": "uninsured"}).json()["held"], "our own data is found by its field names"
    assert client.get("/api/datasets/search", params={"q": "uninsured zebra"}).json()["held"] == [], "half a match is not shown as ours"
    assert client.get("/api/datasets/search", params={"q": "--"}).status_code == 400
    with monkeypatch.context() as patched:
        patched.setattr("opendiscourse_research.web.api.find_datasets", _no_inventory)
        installed = client.get("/api/datasets/search", params=ask).json()
    assert installed["held"] is None and [d["title"] for d in installed["datasets"]] == ["Medicaid enrollment"], "an installed package has no inventory folder"
    with connect() as conn:
        conn.execute("DROP TABLE catalog.published_dataset")
    missing = client.get("/api/datasets/search", params=ask)
    assert missing.status_code == 503 and "load-dataset-lists" in missing.json()["detail"]
