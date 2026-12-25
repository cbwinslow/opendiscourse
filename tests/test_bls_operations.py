"""Tests for the curated BLS plan and manifest contract."""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml

from opendiscourse_research.ingestion import bls
from opendiscourse_research.plans import HANDLERS, load_plans, validate_plans


class TestBLSOperations(unittest.TestCase):
    def test_bls_core_plan_is_curated_and_valid(self) -> None:
        plan = next(item for item in load_plans() if item["id"] == "blscore")
        self.assertEqual(plan["handler"], "bls_core")
        self.assertEqual(plan["cadence"], "weekly")
        self.assertEqual(plan["parameters"], {"max_priority": 1})
        self.assertIn("never attempt all", plan["notes"])

    def test_bls_core_handler_is_validated(self) -> None:
        self.assertIn("bls_core", HANDLERS)
        self.assertEqual(validate_plans(), [])

    def test_bls_manifest_entries_are_well_formed(self) -> None:
        path = (
            Path(__file__).resolve().parents[1]
            / "inventory"
            / "core_bls_series.yaml"
        )
        series = yaml.safe_load(path.read_text())["series"]
        self.assertTrue(series)
        for entry in series:
            self.assertIn(entry["dataset"], {"bls.cpi", "bls.laus"})
            self.assertIn(entry["priority"], (1, 2, 3))
            self.assertTrue(entry["series_id"])
            self.assertTrue(entry["label"])
            self.assertTrue(entry["title"] and entry["survey"] and entry["unit"])  # what the series search shows
            self.assertIn(entry["multiplier"], (1, 1000))
            self.assertIs(entry["adjusted"], "not seasonally" not in entry["title"])
            self.assertIs(entry["adjusted"], entry["series_id"][2] == "S")  # BLS's own letter for it


def test_year_windows_cover_the_range_without_gaps() -> None:
    assert bls.year_windows(2000, 2026, 10) == [(2000, 2009), (2010, 2019), (2020, 2026)]
    assert bls.year_windows(2026, 2026, 10) == [(2026, 2026)]
    with pytest.raises(ValueError, match="after end year"):
        bls.year_windows(2027, 2026, 10)


class _Http:
    """Stands in for the HTTP client; answers each POST with one month per series."""

    def __init__(self, message: list[str]) -> None:
        self.message, self.requests = message, []

    def __enter__(self) -> _Http:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def post(self, url: str, json: dict) -> dict:
        self.requests.append(json)
        data = [{"year": json["startyear"], "period": "M01", "value": "-"}, {"year": json["startyear"], "period": "M13", "value": "9"}]
        return {
            "status": "REQUEST_SUCCEEDED",
            "message": self.message,
            "Results": {"series": [{"seriesID": s, "data": data} for s in json["seriesid"] if s != "EMPTY"]},
        }


@pytest.fixture
def fake_bls(monkeypatch: pytest.MonkeyPatch):
    def install(message: list[str]) -> tuple[_Http, list]:
        http, stored = _Http(message), []
        run = MagicMock()
        run.return_value.__enter__.return_value.record_count = 0
        run.return_value.__exit__.return_value = None
        monkeypatch.setattr(bls, "client", lambda: http)
        monkeypatch.setattr(bls, "json_response", lambda response: response)
        monkeypatch.setattr(bls, "IngestionRun", run)
        monkeypatch.setattr(bls, "_store", lambda ds, sid, obs, pid: stored.append((sid, obs[0]["year"])) or 1)
        monkeypatch.setattr(bls.settings, "bls_api_key", None)
        return http, stored

    return install


def test_batch_shares_requests_and_reaches_back_to_2000(fake_bls) -> None:
    http, stored = fake_bls([])
    counts = bls.ingest_batch("bls.cpi", ["A", "B", "EMPTY"], end_year=2026)
    assert [(r["startyear"], r["endyear"]) for r in http.requests] == [("2000", "2009"), ("2010", "2019"), ("2020", "2026")]
    assert counts == {"A": 3, "B": 3}  # EMPTY is reported by its absence
    assert ("A", "2000") in stored


def test_batch_refuses_a_silently_shortened_year_range(fake_bls) -> None:
    fake_bls(["Year range has been reduced to the system-allowed limit of 10 years."])
    with pytest.raises(ValueError, match="cut the requested years"):
        bls.ingest_batch("bls.cpi", ["A"], end_year=2026)
