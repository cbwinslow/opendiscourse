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
    conn = FakeConn([("FROM catalog.published_dataset", published_rows)])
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
    assert preview["rows"] == [[str(uid), "2026-01-15", 125.5]]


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
