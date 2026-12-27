"""Unit tests for CDC NCHS mortality & tract life-expectancy parser and Connector."""

from __future__ import annotations

import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

import pytest

from opendiscourse_research.ingestion.cdc_mortality import (
    CdcMortalityConnector,
    parse_mortality_csv,
)
from opendiscourse_research.ingestion.connector import run_connector

LEADING_CSV = (
    "year,_113_cause_name,cause_name,state,deaths,aadr\n"
    '2012,"Nephritis (N00-N07)",Kidney disease,Vermont,21,2.6\n'
)
WEEKLY_CSV = (
    "jurisdiction,week_ending_date,state_abbreviation,mmwryear,mmwrweek,cause_group,"
    "number_of_deaths,cause_subgroup,time_period,suppress,note,average_number_of_deaths,"
    "difference_from_2015_2019_to_2020,percent_difference_from_15_19_to_20,type\n"
    "Alabama,2015-01-10T00:00:00.000,AL,2015,1,Other select causes,22,Sepsis,2015-2019,,,24,,,Predicted (weighted)\n"
)
LIFE_CSV = (
    "state_name,county_name,full_ct_num,le,le_range,se_le\n"
    "Alabama,Autauga,01001020100,75.5,75.2-77.5,0.0328\n"
)


def test_parse_mortality_csv_all_three_datasets(tmp_path: Path) -> None:
    p1 = tmp_path / "leading.csv"
    p1.write_text(LEADING_CSV, encoding="utf-8")
    r1 = parse_mortality_csv(p1, "leading_causes")
    assert r1[0][2] == 2012
    assert r1[0][6] == 21
    assert r1[0][7] == Decimal("2.6")

    p2 = tmp_path / "weekly.csv"
    p2.write_text(WEEKLY_CSV, encoding="utf-8")
    r2 = parse_mortality_csv(p2, "weekly_deaths")
    assert r2[0][3] == datetime.date(2015, 1, 10)
    assert r2[0][8] == 22
    assert r2[0][13] == Decimal(24)

    p3 = tmp_path / "life.csv"
    p3.write_text(LIFE_CSV, encoding="utf-8")
    r3 = parse_mortality_csv(p3, "life_expectancy_tract")
    assert r3[0][4] == "01001020100"
    assert r3[0][5] == Decimal("75.5")
    assert r3[0][7] == Decimal("0.0328")


class _FakeMortalityClient:
    def csv_url(self, sid: str) -> str:
        return f"https://data.cdc.gov/api/v3/views/{sid}/export.csv"

    def row_count(self, _sid: str) -> int:
        return 1

    def stream_csv(self, sid: str, dest: Path) -> tuple[str, int]:
        body = {"bi63-dtpu": LEADING_CSV, "u6jv-9ijr": WEEKLY_CSV, "5h56-n989": LIFE_CSV}[sid].encode("utf-8")
        dest.write_bytes(body)
        return self.csv_url(sid), len(body)


class _FakeConn:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def commit(self) -> None:
        return None


def test_cdc_mortality_connector_runs_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import opendiscourse_research.ingestion.cdc_mortality as mod

    artifact_id = uuid4()
    monkeypatch.setattr(mod, "current_artifacts", lambda _src: {})
    monkeypatch.setattr(mod, "register_artifact", lambda *_a, **_kw: {"artifact_id": artifact_id})
    monkeypatch.setattr(mod, "connect", lambda: _FakeConn())
    monkeypatch.setattr(mod.repo, "replace_dataset", lambda _c, **kw: len(list(kw["rows"])))

    class _FakeRun:
        run_id = uuid4()
        record_count = 0

        def record_target(self, *_a: Any, **_kw: Any) -> None:
            return None

    connector = CdcMortalityConnector(
        client=_FakeMortalityClient(),  # type: ignore[arg-type]
        retain_dir=tmp_path / "raw",
    )
    monkeypatch.setattr(connector, "start_run", lambda: _FakeRun())
    monkeypatch.setattr(connector, "checkpoint", lambda ctx: ctx)

    run_connector(connector)

    assert connector.result == {
        "datasets": {"leading_causes": 1, "weekly_deaths": 1, "life_expectancy_tract": 1},
        "total_rows": 3,
    }
    assert len(list((tmp_path / "raw").glob("*.csv"))) == 3
