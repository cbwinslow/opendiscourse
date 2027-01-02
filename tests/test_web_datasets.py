"""Unit tests for the polymorphic dataset browser backend and API routes."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from opendiscourse_research.web import api, datasets


class FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[dict[str, Any]]:
        return self._rows

    def fetchone(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


class FakeConn:
    """Minimal read-only connection stub for testing dataset adapters and previews."""

    def __init__(self, handlers: list[tuple[str, Any]] | None = None) -> None:
        self.handlers = handlers or []
        self.queries: list[tuple[str, Any]] = []

    def execute(self, query: Any, params: Any = None) -> FakeCursor:
        text = str(query)
        self.queries.append((text, params))
        for needle, result in self.handlers:
            if needle in text:
                if isinstance(result, Exception):
                    raise result
                return FakeCursor(result)
        return FakeCursor([])


def _fake_open_conn(conn: FakeConn):
    @contextmanager
    def open_conn():
        yield conn

    return open_conn


def test_browse_datasets_returns_internal_and_published_with_facets() -> None:
    published_rows = [
        {
            "catalog": "census",
            "record_key": "acs5-2024",
            "title": "ACS 5-Year Estimates",
            "publisher": "U.S. Census Bureau",
            "description": "American Community Survey county and tract estimates.",
            "modified": "2026-12-01",
            "years": "2020/2024",
            "page_url": "https://data.census.gov",
            "file_urls": ["https://api.census.gov/data.json"],
            "formats": ["json", "csv"],
            "join_keys": ["fips", "county"],
        }
    ]
    conn = FakeConn(
        [
            ("GROUP BY catalog", [{"name": "census", "found": 1}]),
            ("GROUP BY k.name", [{"name": "fips", "found": 1}, {"name": "county", "found": 1}]),
            ("ORDER BY modified", published_rows),
        ]
    )
    result = datasets.browse_datasets(conn, limit=1000)

    assert result["total"] > 1
    assert result["facets"]["kinds"]["internal"] >= 1
    assert result["facets"]["kinds"]["provider_catalog"] >= 250
    assert result["facets"]["kinds"]["published"] == 1
    assert result["facets"]["catalogs"]["census"] == 1
    assert result["facets"]["join_keys"]["fips"] >= 1
    assert result["warnings"] == []
    assert any(item["kind"] == "published" and item["id"] == "census/acs5-2024" for item in result["items"])


def test_browse_datasets_warns_when_published_table_missing() -> None:
    conn = FakeConn([("FROM catalog.published_dataset", psycopg.errors.UndefinedTable("missing"))])
    result = datasets.browse_datasets(conn, kind="published")

    assert result["total"] == 0
    assert result["items"] == []
    assert result["warnings"]
    assert "load-dataset-lists" in result["warnings"][0]


def test_get_dataset_detail_published() -> None:
    row = {
        "catalog": "cdc",
        "record_key": "places-2025",
        "title": "CDC PLACES Local Data",
        "publisher": "CDC",
        "description": "Tract-level health estimates.",
        "keywords": "health,tract",
        "modified": "2026-11-10",
        "years": "2023/2025",
        "licence": "Public domain",
        "access": "public",
        "page_url": "https://data.cdc.gov/places",
        "file_urls": ["https://data.cdc.gov/places.csv", "javascript:alert(1)"],
        "formats": ["csv"],
        "join_keys": ["census_tract"],
        "record": {"identifier": "places-2025"},
    }
    conn = FakeConn([("FROM catalog.published_dataset", [row])])
    detail = datasets.get_dataset_detail(conn, "published", "cdc/places-2025")

    assert detail is not None
    assert detail["title"] == "CDC PLACES Local Data"
    assert detail["file_urls"] == ["https://data.cdc.gov/places.csv"]
    assert detail["raw_metadata"] == {"identifier": "places-2025"}


def test_get_dataset_detail_rejects_unknown_kind() -> None:
    with pytest.raises(ValueError, match="Unknown dataset kind"):
        datasets.get_dataset_detail(FakeConn(), "bogus", "foo")


def test_preview_table_rejects_disallowed_schema_and_bad_identifier() -> None:
    conn = FakeConn()
    with pytest.raises(ValueError, match="not allowlisted"):
        datasets.preview_table(conn, "ingest", "artifact")
    with pytest.raises(ValueError, match="Invalid table identifier"):
        datasets.preview_table(conn, "core", "bill; DROP TABLE x")


def test_preview_table_returns_typed_columns_and_json_safe_rows() -> None:
    uid = uuid4()
    conn = FakeConn(
        [
            ("FROM pg_catalog.pg_class", [{"oid": 42, "relkind": "r", "row_estimate": 1234}]),
            (
                "FROM pg_catalog.pg_attribute",
                [
                    {"name": "id", "type": "uuid"},
                    {"name": "filed_on", "type": "date"},
                    {"name": "amount", "type": "numeric(12,2)"},
                ],
            ),
            (
                "SELECT",
                [{"id": uid, "filed_on": date(2026, 1, 15), "amount": Decimal("125.50")}],
            ),
        ]
    )
    preview = datasets.preview_table(conn, "fact", "sample_table", limit=10)

    assert preview["schema"] == "fact"
    assert preview["table"] == "sample_table"
    assert preview["row_estimate"] == 1234
    assert [c["name"] for c in preview["columns"]] == ["id", "filed_on", "amount"]
    assert preview["rows"] == [[str(uid), "2026-01-15", "125.50"]]


def test_web_api_dataset_routes() -> None:
    conn = FakeConn(
        [
            ("FROM catalog.published_dataset", []),
            ("FROM pg_catalog.pg_class", []),
        ]
    )
    app = api.create_app(conn_factory=_fake_open_conn(conn))
    client = TestClient(app)

    browse = client.get("/api/datasets/browse?kind=internal&limit=5")
    assert browse.status_code == 200
    body = browse.json()
    assert "items" in body and "facets" in body and "warnings" in body

    bad_kind = client.get("/api/datasets/detail/unknown/abc")
    assert bad_kind.status_code == 400

    bad_schema = client.get("/api/datasets/preview/pg_catalog/pg_tables")
    assert bad_schema.status_code == 400

    missing_table = client.get("/api/datasets/preview/core/does_not_exist")
    assert missing_table.status_code == 404


def test_mcp_dataset_tools_reuse_web_datasets() -> None:
    from opendiscourse_research.web import mcp_server

    names = {t["name"] for t in mcp_server.TOOLS}
    assert {"browse_datasets", "get_dataset_detail", "preview_table"}.issubset(names)

    conn = FakeConn(
        [
            ("FROM catalog.published_dataset", []),
            ("FROM pg_catalog.pg_class", [{"oid": 7, "relkind": "r", "row_estimate": 3}]),
            ("FROM pg_catalog.pg_attribute", [{"name": "bill_id", "type": "text"}]),
            ("SELECT", [{"bill_id": "119-hr-1"}]),
        ]
    )
    browsed = mcp_server.call_tool("browse_datasets", {"kind": "internal", "limit": 5}, conn_factory=_fake_open_conn(conn))
    assert "items" in browsed and "facets" in browsed

    preview = mcp_server.call_tool("preview_table", {"schema": "core", "table": "bill", "limit": 5}, conn_factory=_fake_open_conn(conn))
    assert preview["rows"] == [["119-hr-1"]]


def _card(uid: str, status: str) -> datasets.DatasetCard:
    return datasets.DatasetCard(uid=uid, kind="internal", id=uid, title=uid, summary="", status=status, status_label=status, source_group="internal")


class _Small:
    kind = "internal"

    def list_cards(self, conn: Any, **_: Any) -> tuple[list[datasets.DatasetCard], list[str]]:
        return [_card("a1", "stored"), _card("a2", "ready"), _card("z1", "candidate"), _card("z2", "excluded")], []


class _Large:
    """Seven entries that the source counts and pages itself."""

    kind = "published"

    def summarize(self, conn: Any, **_: Any) -> datasets.CardSummary:
        from collections import Counter

        return datasets.CardSummary(total=7, statuses=Counter(published=7), catalogs=Counter(census=7))

    def page(self, conn: Any, *, limit: int, offset: int, **_: Any) -> list[datasets.DatasetCard]:
        return [_card(f"p{n}", "published") for n in range(7)][offset : offset + limit]

    def get_detail(self, conn: Any, dataset_id: str, **_: Any) -> None:
        return None


@pytest.mark.parametrize("size", [1, 2, 3, 4, 5, 11, 50])
def test_pages_join_up_across_sources_without_gaps_or_repeats(size: int) -> None:
    seen: list[str] = []
    for offset in range(0, 11, size):
        result = datasets.browse_datasets(None, limit=size, offset=offset, adapters=(_Small(), _Large()))
        assert result["total"] == 11
        assert result["facets"]["kinds"] == {"internal": 4, "published": 7}
        seen += [item["uid"] for item in result["items"]]
    assert seen == ["a1", "a2", *(f"p{n}" for n in range(7)), "z1", "z2"]
    assert datasets.browse_datasets(None, limit=5, offset=11, adapters=(_Small(), _Large()))["items"] == []


def test_json_safe_keeps_long_amounts_exact_and_has_no_nan() -> None:
    assert datasets._json_safe(Decimal("12345678901234567.89")) == "12345678901234567.89"
    assert datasets._json_safe([float("nan"), 1.5]) == ["nan", 1.5]


def test_preview_over_the_time_limit_says_so_in_page_and_tool() -> None:
    from opendiscourse_research.web import mcp_server

    conn = FakeConn(
        [
            ("FROM pg_catalog.pg_class", [{"oid": 7, "relkind": "v", "row_estimate": -1}]),
            ("FROM pg_catalog.pg_attribute", [{"name": "bill_id", "type": "text"}]),
            ("SELECT", psycopg.errors.QueryCanceled("canceling statement due to statement timeout")),
        ]
    )
    res = TestClient(api.create_app(conn_factory=_fake_open_conn(conn))).get("/api/datasets/preview/mart/slow_view")
    assert res.status_code == 504
    assert "timeout" in res.json()["detail"]

    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "preview_table", "arguments": {"schema": "mart", "table": "slow_view"}}}
    reply = mcp_server.handle_jsonrpc_message(call, conn_factory=_fake_open_conn(conn))
    assert reply["result"]["isError"] is True
    assert "timeout" in reply["result"]["content"][0]["text"]


@pytest.mark.db
def test_db_counts_and_pages_every_published_entry() -> None:
    """More entries than any page or old cap: totals, facets, both seams, search syntax and odd keys."""
    from urllib.parse import quote

    from db_cluster import cloned_database

    from opendiscourse_research.db import connect

    odd = "a/b?c#100% real"  # not "%20": the test client decodes an address twice
    with cloned_database(), connect() as conn:
        dataset_id = "p.lists"
        conn.execute("INSERT INTO catalog.provider (provider_id, name) VALUES ('p', 'P') ON CONFLICT DO NOTHING")
        conn.execute("INSERT INTO catalog.dataset (dataset_id, provider_id, title) VALUES (%s, 'p', 'Lists')", (dataset_id,))
        artifact = conn.execute(
            "INSERT INTO ingest.artifact (dataset_id, remote_url, local_path, artifact_key, status) "
            "VALUES (%s, 'https://example.gov/data.json', '/tmp/none', 'browser-test', 'downloaded') RETURNING artifact_id",
            (dataset_id,),
        ).fetchone()["artifact_id"]
        insert = (
            "INSERT INTO catalog.published_dataset (catalog, record_key, title, description, modified, join_keys, file_urls, formats, record, listed, source_artifact_id, removed_at) "
            "SELECT %s, %s || n, %s, 'x', '2026-01-01', %s::text[], '{}', '{}', '{}'::jsonb, 1, %s, CASE WHEN n > 650 THEN now() END FROM generate_series(1, %s) n"
        )
        conn.execute(insert, ("epa", "k", "Water quality", ["county"], artifact, 660))
        conn.execute(insert, ("cdc", odd, "Health", [], artifact, 1))
        browse = lambda **kw: datasets.browse_datasets(conn, **kw)
        everything = browse(limit=1)
        assert everything["facets"]["kinds"]["published"] == 651
        assert everything["facets"]["catalogs"]["epa"] == 650
        small = everything["total"] - 651
        assert browse(kind="published", q="water")["total"] == 650
        assert browse(kind="published", join_key="county")["facets"]["join_keys"] == {"county": 650}
        assert browse(kind="published", status="candidate")["total"] == 0
        for text in ("water's & | ! :*", "foo:", "'", "(", "\\"):
            browse(kind="published", q=text)
        seen = [i["uid"] for offset in range(0, everything["total"], 200) for i in browse(limit=200, offset=offset)["items"]]
        assert len(seen) == len(set(seen)) == small + 651
        client = TestClient(api.create_app(conn_factory=_fake_open_conn(conn)))
        res = client.get(f"/api/datasets/detail/published/{quote(f'cdc/{odd}1', safe='')}")
        assert res.status_code == 200, res.text
        assert res.json()["title"] == "Health"
        conn.rollback()


@pytest.mark.db
def test_live_db_browse_and_preview_smoke() -> None:
    """Smoke-test real PostgreSQL read-only browsing and allowlisted table preview."""
    from db_cluster import cloned_database

    from opendiscourse_research.db import connect

    with cloned_database(), connect() as conn:
        conn.read_only = True
        browsed = datasets.browse_datasets(conn, limit=10)
        assert browsed["total"] >= 1
        assert "facets" in browsed
        preview = datasets.preview_table(conn, "catalog", "dataset", limit=3)
        assert preview["columns"]
        assert len(preview["rows"]) <= 3
        conn.rollback()
