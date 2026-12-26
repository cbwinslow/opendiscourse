"""Unit tests for CDC PLACES CSV parser and Connector."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

import pytest

from opendiscourse_research.ingestion.cdc_places import (
    CdcPlacesConnector,
    parse_places_csv,
)
from opendiscourse_research.ingestion.connector import run_connector

SAMPLE_COUNTY_CSV = (
    "year,stateabbr,statedesc,locationname,datasource,category,measure,data_value_unit,"
    "data_value_type,data_value,data_value_footnote_symbol,data_value_footnote,"
    "low_confidence_limit,high_confidence_limit,totalpopulation,totalpop18plus,"
    "locationid,categoryid,measureid,datavaluetypeid,short_question_text,geolocation\n"
    '2023,AR,Arkansas,Drew,BRFSS,Health Outcomes,Arthritis among adults,%,Crude prevalence,29.9,,,26.6,33.3,16945,13230,05043,HLTHOUT,ARTHRITIS,CrdPrv,Arthritis,"POINT (-91.7196 33.5894)"\n'
    "2023,AL,Alabama,Autauga,BRFSS,Prevention,Health insurance,%,Crude prevalence,,*,Suppressed,,,59759,45721,01001,PREVENT,ACCESS2,CrdPrv,Health Insurance,\n"
)


def test_parse_places_csv_preserves_every_column_and_handles_suppressed_values(tmp_path: Path) -> None:
    csv_path = tmp_path / "county.csv"
    csv_path.write_text(SAMPLE_COUNTY_CSV, encoding="utf-8")

    measures, estimates = parse_places_csv(csv_path, release_year=2025, geography_level="county")
    assert len(measures) == 2
    assert len(estimates) == 2

    first = estimates[0]
    assert first[0] == 2025
    assert first[1] == "county"
    assert first[2] == "05043"
    assert first[3] == "ARTHRITIS"
    assert first[4] == "CrdPrv"
    assert first[5] == 2023
    assert first[11] == Decimal("29.9")
    assert first[12] == Decimal("26.6")
    assert first[13] == Decimal("33.3")
    assert first[14] == 16945
    assert first[18] == "POINT (-91.7196 33.5894)"

    suppressed = estimates[1]
    assert suppressed[11] is None
    assert suppressed[16] == "*"
    assert suppressed[17] == "Suppressed"


def test_parse_places_csv_fails_fast_on_missing_required_column(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("year,locationname\n2023,Drew\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required columns"):
        parse_places_csv(bad, release_year=2025, geography_level="county")


class _FakePlacesClient:
    def csv_url(self, socrata_id: str) -> str:
        return f"https://data.cdc.gov/api/v3/views/{socrata_id}/export.csv"

    def row_count(self, _socrata_id: str) -> int:
        return 2

    def stream_csv(self, socrata_id: str, dest: Path) -> tuple[str, int]:
        data = SAMPLE_COUNTY_CSV.encode("utf-8")
        dest.write_bytes(data)
        return self.csv_url(socrata_id), len(data)


class _FakeConn:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def commit(self) -> None:
        return None


def test_cdc_places_connector_verifies_publisher_count(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import opendiscourse_research.ingestion.cdc_places as mod

    artifact_id = uuid4()
    loaded_calls: list[dict[str, Any]] = []

    monkeypatch.setattr(mod, "current_artifacts", lambda _src: {})
    monkeypatch.setattr(
        mod,
        "storage_preview",
        lambda *_a, **_kw: {"approved": True, "reason": "ok", "path": str(tmp_path)},
    )
    monkeypatch.setattr(mod, "register_artifact", lambda *_a, **_kw: {"artifact_id": artifact_id})
    monkeypatch.setattr(mod, "connect", lambda: _FakeConn())

    def _fake_replace(_conn: Any, **kwargs: Any) -> int:
        rows = list(kwargs["estimate_rows"])
        loaded_calls.append({"level": kwargs["geography_level"], "n": len(rows)})
        return len(rows)

    monkeypatch.setattr(mod.repo, "replace_level", _fake_replace)

    class _FakeRun:
        run_id = uuid4()
        record_count = 0

        def record_target(self, *_a: Any, **_kw: Any) -> None:
            return None

    connector = CdcPlacesConnector(
        year=2025,
        levels=("county",),
        client=_FakePlacesClient(),  # type: ignore[arg-type]
        retain_dir=tmp_path / "raw",
    )
    monkeypatch.setattr(connector, "start_run", lambda: _FakeRun())
    monkeypatch.setattr(connector, "checkpoint", lambda ctx: ctx)

    run_connector(connector)

    assert connector.result == {"year": 2025, "levels": {"county": 2}, "total_rows": 2}
    assert loaded_calls == [{"level": "county", "n": 2}]
    assert list((tmp_path / "raw").glob("*.csv"))
