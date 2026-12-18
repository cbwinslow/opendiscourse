"""Unit and DB tests for the CourtListener opinion Connector (Phase 8C-3)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.courtlistener import (
    DOCUMENT_TYPE,
    CourtListenerConnector,
    canonical_bytes,
    cluster_metadata,
)
from opendiscourse_research.providers.courtlistener import (
    CourtListenerAuthError,
    CourtListenerClient,
)

KEY = "cl-test-SECRETTOKEN123456"


def _result(cluster_id: int, court: str = "scotus") -> dict[str, Any]:
    return {
        "cluster_id": cluster_id,
        "docket_id": cluster_id + 1000,
        "court_id": court,
        "court": "Supreme Court of the United States",
        "caseName": f"Alpha v. Beta {cluster_id}",
        "docketNumber": f"23-{cluster_id}",
        "dateFiled": "2024-03-04",
        "status": "Published",
        "citation": ["144 S. Ct. 1"],
        "judge": "Roberts",
        "panel_names": [],
        "absolute_url": f"/opinion/{cluster_id}/alpha-v-beta/",
        "opinions": [{"id": cluster_id + 5, "type": "lead-opinion", "snippet": "Held: ..."}],
    }


class _FakeClient:
    """Stands in for CourtListenerClient: no network, no key."""

    def __init__(self, results: list[dict[str, Any]]) -> None:
        self._results = results

    def search_clusters(self, **kwargs: Any) -> Iterator[dict[str, Any]]:
        yield from self._results[: kwargs["limit"]]

    def close(self) -> None:  # pragma: no cover - mirrors the real client
        pass


def _client(handler) -> CourtListenerClient:
    return CourtListenerClient(KEY, client=httpx.Client(transport=httpx.MockTransport(handler)), pace_seconds=0)


def test_missing_key_gives_actionable_error() -> None:
    with pytest.raises(CourtListenerAuthError, match="COURTLISTENER_API_KEY"):
        CourtListenerClient(None)


def test_rejected_token_raises_without_leaking_it() -> None:
    client = _client(lambda request: httpx.Response(401, json={"detail": "bad"}))
    with pytest.raises(CourtListenerAuthError) as err:
        list(client.search_clusters(court="scotus", filed_after="2024-01-01", filed_before="2024-12-31", limit=5))
    assert KEY not in str(err.value)


def test_token_sent_in_header_not_url_and_pages_followed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "cursor" not in str(request.url):
            return httpx.Response(
                200,
                json={"results": [_result(1), _result(2)], "next": "https://www.courtlistener.com/api/rest/v4/search/?cursor=abc"},
            )
        return httpx.Response(200, json={"results": [_result(3)], "next": None})

    got = list(_client(handler).search_clusters(court="scotus", filed_after="2024-01-01", filed_before="2024-12-31", limit=10))
    assert [r["cluster_id"] for r in got] == [1, 2, 3]
    assert all(request.headers["authorization"] == f"Token {KEY}" for request in seen)
    assert all(KEY not in str(request.url) for request in seen)


def test_limit_stops_early_and_retries_on_429() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "0"})
        return httpx.Response(200, json={"results": [_result(i) for i in range(1, 6)], "next": "x"})

    got = list(_client(handler).search_clusters(court="scotus", filed_after="a", filed_before="b", limit=3))
    assert len(got) == 3 and calls["n"] == 2


def test_metadata_keeps_judge_as_raw_string_and_canonical_bytes_are_order_stable() -> None:
    meta = cluster_metadata(_result(7))
    assert meta["judge_raw"] == "Roberts" and meta["citations"] == ["144 S. Ct. 1"]
    assert "person_id" not in meta
    assert canonical_bytes([_result(2), _result(1)]) == canonical_bytes([_result(1), _result(2)])


def test_bounds_are_enforced() -> None:
    with pytest.raises(ValueError):
        CourtListenerConnector(limit=0)
    with pytest.raises(ValueError):
        CourtListenerConnector(limit=501)
    with pytest.raises(ValueError):
        CourtListenerConnector(court="SCOTUS; drop")


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


def _clean() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM core.document WHERE document_type = %s", (DOCUMENT_TYPE,))
        conn.execute(
            "DELETE FROM ingest.run_target WHERE run_id IN (SELECT run_id FROM ingest.run "
            "WHERE dataset_id = 'courtlistener.cases')"
        )
        conn.execute("DELETE FROM ingest.run WHERE dataset_id = 'courtlistener.cases'")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'courtlistener.cases'")
        conn.commit()


@pytest.fixture
def _fresh(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "lake" / "raw"))
    _clean()
    yield
    _clean()


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_connector_loads_idempotently_with_provenance(tmp_path: Path) -> None:
    results = [_result(11), _result(12)]
    first = CourtListenerConnector(limit=5, client=_FakeClient(results))  # type: ignore[arg-type]
    run_connector(first)
    second = CourtListenerConnector(limit=5, client=_FakeClient(results))  # type: ignore[arg-type]
    run_connector(second)
    assert first.result["documents_inserted"] == 2
    assert second.result["documents_inserted"] == 0 and second.result["documents_updated"] == 2
    with connect() as conn:
        doc = conn.execute(
            "SELECT metadata, artifact_id, canonical_url FROM core.document "
            "WHERE document_type = %s AND source_key = 'cluster:11'",
            (DOCUMENT_TYPE,),
        ).fetchone()
        runs = conn.execute(
            "SELECT status FROM ingest.run WHERE dataset_id = 'courtlistener.cases'"
        ).fetchall()
    assert doc["artifact_id"] is not None
    assert doc["canonical_url"] == "https://www.courtlistener.com/opinion/11/alpha-v-beta/"
    assert doc["metadata"]["judge_raw"] == "Roberts"
    assert {r["status"] for r in runs} == {"succeeded"}


@pytest.mark.db
@pytest.mark.usefixtures("_fresh")
def test_wrong_court_in_results_is_refused() -> None:
    connector = CourtListenerConnector(limit=5, client=_FakeClient([_result(21, court="ca9")]))  # type: ignore[arg-type]
    with pytest.raises((ValueError, RuntimeError)):
        run_connector(connector)
    with connect() as conn:
        n = conn.execute(
            "SELECT count(*) AS n FROM core.document WHERE document_type = %s", (DOCUMENT_TYPE,)
        ).fetchone()["n"]
    assert n == 0
