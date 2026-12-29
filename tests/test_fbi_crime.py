"""Unit tests for the FBI Crime Data Explorer parser and Connector."""

from __future__ import annotations

import datetime
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

import pytest

from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.fbi_crime import (
    FbiCrimeConnector,
    parse_agencies_json,
    parse_summarized_json,
)

SAMPLE_AGENCIES = json.dumps(
    {
        "PARK": [
            {
                "ori": "WY0150200",
                "state_abbr": "WY",
                "state_name": "Wyoming",
                "agency_name": "Powell Police Department",
                "agency_type_name": "City",
                "counties": "PARK",
                "is_nibrs": True,
                "nibrs_start_date": "01/01/2018",
                "latitude": 44.754875,
                "longitude": -108.7561,
            }
        ]
    }
).encode("utf-8")

SAMPLE_SUMMARIZED = json.dumps(
    {
        "offenses": {
            "rates": {
                "California Offenses": {"01-2023": 38.5, "02-2023": 36.1},
                "California Clearances": {"01-2023": 14.2, "02-2023": 13.8},
                "United States Offenses": {"01-2023": 30.0, "02-2023": 29.0},
            },
            "actuals": {
                "California Offenses": {"01-2023": 15000, "02-2023": 14000},
                "California Clearances": {"01-2023": 5500, "02-2023": 5300},
            },
        },
        "populations": {
            "population": {"California": {"01-2023": 39000000, "02-2023": 39000000}},
            "participated_population": {"California": {"01-2023": 38000000, "02-2023": 38000000}},
        },
        "tooltips": {
            "Percent of Population Coverage": {"California": {"01-2023": 97.4, "02-2023": 97.4}},
        },
        "cde_properties": {
            "max_data_date": {"UCR": "12-2024"},
            "last_refresh_date": {"UCR": "12-01-2026"},
        },
    }
).encode("utf-8")


def test_parse_agencies_and_summarized_json() -> None:
    agencies = parse_agencies_json(SAMPLE_AGENCIES, state_abbr="WY")
    assert len(agencies) == 1
    assert agencies[0]["ori"] == "WY0150200"
    assert agencies[0]["is_nibrs"] is True
    assert agencies[0]["latitude"] == 44.754875

    max_date, refresh_date, rows = parse_summarized_json(
        SAMPLE_SUMMARIZED, state_abbr="CA", offense="violent-crime"
    )
    assert max_date == "12-2024"
    assert refresh_date == "12-01-2026"
    assert len(rows) == 2
    r0 = rows[0]
    assert r0[0] == "CA"
    assert r0[1] == "violent-crime"
    assert r0[2] == datetime.date(2023, 1, 1)
    assert r0[3] == Decimal("38.5")
    assert r0[4] == Decimal("14.2")
    assert r0[5] == 15000
    assert r0[6] == 5500
    assert r0[7] == 39000000
    assert r0[9] == Decimal("97.4")


class _FakeFbiClient:
    def fetch_agencies(self, state_abbr: str) -> tuple[str, bytes]:
        return f"https://api.usa.gov/crime/fbi/cde/agency/byStateAbbr/{state_abbr}", SAMPLE_AGENCIES

    def fetch_summarized(self, state_abbr: str, offense: str, **_kw: Any) -> tuple[str, bytes]:
        return f"https://api.usa.gov/crime/fbi/cde/summarized/state/{state_abbr}/{offense}", SAMPLE_SUMMARIZED


class _FakeConn:
    rowcount = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def cursor(self) -> Self:
        return self

    def execute(self, *args: object) -> None:
        return None

    def commit(self) -> None:
        return None


def test_fbi_crime_connector_runs_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import opendiscourse_research.ingestion.fbi_crime as mod

    artifact_id = uuid4()
    monkeypatch.setattr(mod, "current_artifacts", lambda _src: {})
    monkeypatch.setattr(mod, "register_artifact", lambda *_a, **_kw: {"artifact_id": artifact_id})
    monkeypatch.setattr(mod, "connect", lambda: _FakeConn())
    monkeypatch.setattr(mod.repo, "upsert_agencies", lambda _c, rows, **_kw: len(list(rows)))
    monkeypatch.setattr(mod.repo, "replace_series", lambda _c, **kw: len(list(kw["monthly_rows"])))

    class _FakeRun:
        run_id = uuid4()
        record_count = 0

        def record_target(self, *_a: Any, **_kw: Any) -> None:
            return None

    connector = FbiCrimeConnector(
        states=("WY",),
        offenses=("violent-crime",),
        client=_FakeFbiClient(),  # type: ignore[arg-type]
        retain_dir=tmp_path / "raw",
    )
    monkeypatch.setattr(connector, "start_run", lambda: _FakeRun())
    monkeypatch.setattr(connector, "checkpoint", lambda ctx: ctx)

    run_connector(connector)

    assert connector.result == {"states": 1, "offenses": 1, "agencies": 1, "monthly_rows": 2}
    assert list((tmp_path / "raw").rglob("*.json"))
