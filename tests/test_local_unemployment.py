"""Unemployment by area: what BLS answers is stored, what it does not publish is recorded, and a day's limit only pauses the load."""

from __future__ import annotations

import json
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import local_unemployment as lu
from opendiscourse_research.ingestion.connector import run_connector

KEY = "a-test-value"
DE, OLD = lu.area_code("CN10001"), lu.area_code("CN09001")


class Bls:
    """Answers like BLS: figures of 2024 for areas it knows, a message for others, and a limit on requests."""

    def __init__(self, limit: int = 99) -> None:
        self.limit, self.asked, self.rate, self.fail = limit, [], "4.0", 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["registrationkey"] == KEY and len(body["seriesid"]) <= 50 and int(body["endyear"]) - int(body["startyear"]) < 20
        if self.fail:
            self.fail -= 1
            return httpx.Response(503)
        if len(self.asked) >= self.limit:
            return httpx.Response(200, json={"status": "REQUEST_NOT_PROCESSED", "message": [f"daily threshold for user with key {KEY} has been reached"], "Results": {}})
        self.asked.append(body)
        series, message = [], []
        for name in body["seriesid"]:
            data: list[dict[str, Any]] = []
            if name[3:-2] == OLD:
                message.append(f"Series does not exist for Series {name}")
            elif int(body["startyear"]) <= 2024 <= int(body["endyear"]):
                value = {3: self.rate, 4: "40", 5: "960", 6: "1000"}.get(int(name[-2:]), "50.5")
                data = [{"year": "2024", "period": "M13", "value": value, "footnotes": [{}]},
                        {"year": "2024", "period": "M01", "value": "-" if name.endswith("03") else value, "footnotes": [{"code": "P", "text": "Preliminary."}]}]
            series.append({"seriesID": name, "data": data, "catalog": {"area": f"Area {name[3:10]}"} if body["catalog"] else None})
        return httpx.Response(200, json={"status": "REQUEST_SUCCEEDED", "message": message, "Results": {"series": series}})


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(lu.settings, "bls_api_key", KEY)
    monkeypatch.setattr(lu, "data_root", lambda: tmp_path)
    with cloned_database():
        sync_inventory()
        with connect() as conn:
            conn.execute("""INSERT INTO core.geography (geography_type, geoid, name) VALUES ('county', '10001', 'Kent'), ('county', '09001', 'Fairfield'),
                ('cbsa', '37980', 'Philadelphia-Camden-Wilmington, PA-NJ-DE-MD'), ('place', '1077580', 'Wilmington'), ('county_subdivision', '0900382590', 'West Hartford')""")
        yield


def _run(bls: Bls, *kinds: str, requests: int = 99) -> dict[str, Any]:
    connector = lu.LocalUnemploymentConnector(kinds=kinds, requests=requests, http=httpx.Client(transport=httpx.MockTransport(bls)), sleep=lambda seconds: None)
    run_connector(connector)
    return connector.result


def _query(sql: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(sql)]


@pytest.mark.db
def test_counties_are_loaded_once_and_the_unpublished_one_is_recorded(database: None, tmp_path: Path) -> None:
    bls = Bls()
    bls.fail = 1
    result = _run(bls, "county")
    windows = len(lu.windows(lu.KINDS[2], lu.datetime.now(lu.UTC).year))
    assert result["finished"] and result["areas"] == {"county": {"published": 1, "not_published": 1}} and len(bls.asked) == 1 + windows and result["requests"] == 2 + windows
    assert _query("SELECT area_code, geoid, name, published FROM fact.local_unemployment_area ORDER BY 1") == [(OLD, "09001", "Area CN09001", False), (DE, "10001", "Area CN10001", True)]
    figures = "SELECT area_code, month, unemployment_rate, unemployed, labor_force, population, notes FROM fact.local_unemployment ORDER BY month"
    assert _query(figures) == [(DE, 1, None, 40, 1000, None, ["P"]), (DE, 13, Decimal("4.0"), 40, 1000, None, None)]
    kept = [p.read_bytes() for p in tmp_path.rglob("*.gz")]
    assert len(kept) == 1 + windows and not any(KEY.encode() in lu.gzip.decompress(content) for content in kept)
    asked = len(bls.asked)
    assert _run(bls, "county")["requests"] == 0 and len(bls.asked) == asked

    with connect() as conn:  # a month later only the current years are due, and a changed figure replaces the old one
        conn.execute("UPDATE fact.local_unemployment_window SET loaded_at = now() - interval '40 days'")
    bls.rate = "4.4"
    assert _run(bls, "county")["requests"] == 1 and _query(figures)[1][2] == Decimal("4.4") and len(_query(figures)) == 2


@pytest.mark.db
@pytest.mark.parametrize("ours", [True, False])
def test_a_used_up_day_pauses_the_load_and_the_next_run_goes_on(database: None, ours: bool) -> None:
    first = _run(Bls(limit=99 if ours else 2), "county", requests=2 if ours else 99)
    assert not first["finished"] and "tomorrow" in first["stopped"] and KEY not in str(first)
    held = _query("SELECT count(*) FROM fact.local_unemployment_window")
    assert held == [(1,)] and _query("SELECT status FROM ingest.run WHERE dataset_id = 'bls.laus'") == [("partial",)]
    assert _run(Bls(), "county")["finished"]


@pytest.mark.db
def test_every_way_an_area_may_be_coded_is_asked(database: None) -> None:
    with connect() as conn:
        metro, city = lu.candidates(conn, "metro"), lu.candidates(conn, "city")
        assert {code[:9] for code in metro} == {p + s + "37980" for p in ("MT", "MC") for s in ("42", "34", "10", "24")} and set(metro.values()) == {"37980"}
        assert city == {lu.area_code("CT1077580"): "1077580", lu.area_code("CT0982590"): "0900382590"}
        assert len(lu.candidates(conn, "division")) == 100
    with pytest.raises(RuntimeError, match="load-boundaries"):
        _run(Bls(), "state")


def _answer(*series: tuple[str, list[tuple[str, str, str]]], message: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"message": list(message), "Results": {"series": [{"seriesID": n, "data": [{"year": y, "period": p, "value": v} for y, p, v in d]} for n, d in series]}}


@pytest.mark.parametrize("answer", [
    _answer(), _answer(("LAU" + DE + "04", [("2024", "M01", "4.5")])), _answer(("LAU" + DE + "04", [("2024", "Q01", "4")])),
    _answer(("LAU" + DE + "04", [("2024", "M01", "4"), ("2024", "M01", "5")])), _answer(("LAU" + DE + "04", []), ("LAU" + DE + "04", [])),
])
def test_an_answer_that_does_not_fit_is_refused(answer: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="BLS did not answer|not a figure|unknown period|printed twice"):
        lu.read_answer(answer, ["LAU" + DE + "04"])


def test_only_the_known_gaps_are_accepted() -> None:
    connector, code = lu.LocalUnemploymentConnector(), lu.area_code("ST72")
    connector._note_gaps([code, DE], False, {lu.series_id(code, m, False) for m in (7, 8, 9)})
    connector._note_gaps([code], True, {lu.series_id(code, m, True) for m in range(3, 9)})
    assert connector.gaps == {code: "no employment_ratio, participation_rate, population", f"{code} seasonally adjusted": "nothing"}
    for adjusted, measures in ((False, (3, 4, 5, 6)), (True, (4,))):
        with pytest.raises(ValueError, match="BLS lists CN10001"):
            connector._note_gaps([DE], adjusted, {lu.series_id(DE, m, adjusted) for m in measures})


def test_a_key_is_needed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lu.settings, "bls_api_key", None)
    with pytest.raises(RuntimeError, match="BLS_API_KEY"):
        run_connector(lu.LocalUnemploymentConnector())
