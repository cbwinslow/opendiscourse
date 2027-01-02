"""USAspending district totals Connector: parsing rules and the database contract (Story 10.11)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import award_district as ad
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers import usaspending_geography as provider


def _payload(rows: list[dict[str, object]]) -> bytes:
    return json.dumps({"results": rows}, sort_keys=True, separators=(",", ":")).encode()


def _row(code: str, amount: float = 100.0, outlays: float | None = 40.0) -> dict[str, object]:
    return {"shape_code": code, "aggregated_amount": amount, "total_outlays": outlays, "display_name": code}


def test_parse_separates_the_unassigned_row() -> None:
    rows, unassigned = ad.parse_results(_payload([_row("9901"), _row("9902"), _row("", 5.0, 0.0)]))
    assert [r["shape_code"] for r in rows] == ["9901", "9902"]
    assert unassigned is not None and unassigned["aggregated_amount"] == 5.0


@pytest.mark.parametrize(
    ("rows", "match"),
    [
        ([], "no district results"),
        ([_row("99")], "bad district code"),
        ([_row("9901"), _row("9901")], "duplicate district"),
        ([_row("", 1.0), _row("", 2.0)], "more than one unassigned"),
        ([{"shape_code": "9901", "aggregated_amount": None}], "no obligated amount"),
    ],
)
def test_bad_responses_fail(rows: list[dict[str, object]], match: str) -> None:
    with pytest.raises(ad.AwardDistrictError, match=match):
        ad.parse_results(_payload(rows))


def test_request_body_uses_award_level_and_one_group() -> None:
    body = provider.request_body(2025, "grants", "place_of_performance")
    assert body["spending_level"] == "awards" and body["geo_layer"] == "district"
    assert body["filters"]["award_type_codes"] == ["02", "03", "04", "05"]
    assert body["filters"]["time_period"] == [{"start_date": "2024-10-01", "end_date": "2025-09-30"}]


def test_unapproved_year_group_or_scope_refused() -> None:
    with pytest.raises(ValueError, match="not approved"):
        ad.AwardDistrictConnector(fiscal_year=2007)


def test_a_new_fiscal_year_opens_on_the_first_of_october() -> None:
    assert ad.approved_years(date(2026, 9, 30))[-1] == 2026
    assert ad.approved_years(date(2026, 10, 1))[-1] == 2027
    assert ad.approved_years(date(2027, 1, 2))[-1] == 2027
    assert ad.approved_years(date(2027, 1, 2))[0] == 2008
    with pytest.raises(ValueError, match="unknown award group"):
        ad.AwardDistrictConnector(groups=("nope",))


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.fixture
def _clean(database: None) -> Iterator[None]:
    yield
    with connect() as conn:
        conn.execute("DELETE FROM fact.award_district_total")
        conn.execute("DELETE FROM core.geography_boundary WHERE geography_id IN (SELECT geography_id FROM core.geography WHERE geoid IN ('9901','9902'))")
        conn.execute("DELETE FROM core.geography WHERE geoid IN ('9901','9902')")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'usaspending.award_districts'")
        conn.commit()


def _seed(vintage: int = 2024, geoids: tuple[str, ...] = ("9901", "9902")) -> None:
    with connect() as conn:
        art = conn.execute(
            "INSERT INTO ingest.artifact (dataset_id, remote_url, local_path, artifact_key, status) "
            "VALUES ('usaspending.award_districts', 'x', 'virtual://seed', 'seed', 'downloaded') RETURNING artifact_id"
        ).fetchone()
        for geoid in geoids:
            g = conn.execute("INSERT INTO core.geography (geography_type, geoid) VALUES ('congressional_district', %s) RETURNING geography_id", (geoid,)).fetchone()
            conn.execute(
                "INSERT INTO core.geography_boundary (geography_id, boundary_vintage, geom, source_artifact_id) "
                "VALUES (%s, %s, ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 0))', 4326), %s)",
                (g["geography_id"], vintage, art["artifact_id"]),
            )
        conn.commit()


def _connector(tmp: Path, monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, object]]) -> ad.AwardDistrictConnector:
    monkeypatch.setattr(provider, "fetch", lambda fy, group, scope, **kw: _payload(rows))
    return ad.AwardDistrictConnector(fiscal_year=2025, groups=("contracts", "grants"), retain_dir=tmp, snapshot_date=date(2026, 12, 19))


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_loads_obligations_and_outlays_separately_and_idempotently(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed()
    rows = [_row("9901", 100.5, 40.25), _row("9902", -3.0, None), _row("", 9.0, 1.0)]
    first = _connector(tmp_path, monkeypatch, rows)
    run_connector(first)
    assert (first.result["parsed"], first.result["inserted"]) == (4, 4)
    assert first.result["unassigned_obligated"]["contracts:place_of_performance"] == 9.0
    second = _connector(tmp_path, monkeypatch, rows)
    run_connector(second)
    assert (second.result["inserted"], second.result["existing"]) == (0, 4)
    with connect() as conn:
        a = conn.execute(
            "SELECT t.* FROM fact.award_district_total t JOIN core.geography g USING (geography_id) WHERE g.geoid='9901' AND award_group='grants'"
        ).fetchone()
        b = conn.execute(
            "SELECT t.* FROM fact.award_district_total t JOIN core.geography g USING (geography_id) WHERE g.geoid='9902' AND award_group='grants'"
        ).fetchone()
    assert (float(a["obligated_amount"]), float(a["outlay_amount"])) == (100.5, 40.25)
    assert (float(b["obligated_amount"]), b["outlay_amount"]) == (-3.0, None)  # deobligation kept; missing outlay stays NULL
    assert a["district_basis"] == "publisher_direct" and a["spending_level"] == "awards" and a["snapshot_date"] == date(2026, 12, 19)


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_district_without_boundary_loads_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed(geoids=("9901",))
    with pytest.raises(ad.AwardDistrictError, match="no 2024 boundary"):
        run_connector(_connector(tmp_path, monkeypatch, [_row("9901"), _row("9902")]))
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.award_district_total").fetchone()["n"] == 0


def test_a_temporary_refusal_is_waited_out(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr(provider.time, "sleep", waits.append)
    answers = iter([httpx.Response(403), httpx.Response(200, json={"results": []})])
    http = httpx.Client(transport=httpx.MockTransport(lambda request: next(answers)))
    assert b"results" in provider.fetch(2015, "loans", "recipient_location", http=http)
    assert waits == [60]


def test_a_lasting_refusal_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(provider.time, "sleep", lambda seconds: None)
    http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(403)))
    with pytest.raises(httpx.HTTPStatusError):
        provider.fetch(2015, "loans", "recipient_location", http=http)
