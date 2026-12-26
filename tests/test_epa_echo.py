"""Unit tests for the EPA ECHO Exporter ZIP reader and Connector."""

from __future__ import annotations

import datetime
import json
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

import pytest

from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.epa_echo import EpaEchoConnector, iter_echo_rows


def _make_sample_zip(path: Path) -> Path:
    csv_text = (
        "REGISTRY_ID,FAC_NAME,FAC_STATE,FAC_LAT,FAC_LONG,FAC_DERIVED_STCTY_FIPS,"
        "FAC_DERIVED_CD113,FAC_INSPECTION_COUNT,FAC_DATE_LAST_INSPECTION,"
        "FAC_TOTAL_PENALTIES,TRI_REPORTER,GHG_CO2_RELEASES,CAA_HPV_FLAG\n"
        "110049824339,RODS PLACE,VA,37.522251,-78.668194,51029,05,3,05/14/2025,12500.50,Y,450.25,N\n"
        "110049824340,CLEAN SITE,NC,35.1,-80.8,37119,12,0,,0,N,,\n"
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("ECHO_EXPORTER.csv", csv_text)
    return path


def test_iter_echo_rows_parses_typed_columns_and_preserves_raw_record(tmp_path: Path) -> None:
    zip_path = _make_sample_zip(tmp_path / "echo_exporter.zip")
    snap = uuid4()
    member, row_iter = iter_echo_rows(zip_path, snapshot_id=snap)
    rows = list(row_iter)
    assert member == "ECHO_EXPORTER.csv"
    assert len(rows) == 2

    first = rows[0]
    assert first[0] == snap
    assert first[1] == 1
    assert first[2] == "110049824339"
    assert first[3] == "RODS PLACE"
    assert first[6] == "VA"
    assert first[14] == 37.522251
    assert first[16] == "51029"
    assert first[18] == "05"
    assert first[28] == 3
    assert first[29] == datetime.date(2025, 5, 14)
    assert first[33] == Decimal("12500.50")
    assert first[43] == "Y"
    assert first[53] == Decimal("450.25")
    raw = json.loads(first[57])
    assert raw["CAA_HPV_FLAG"] == "N"


def test_iter_echo_rows_keeps_facilities_without_registry_id(tmp_path: Path) -> None:
    no_rid_zip = tmp_path / "no_rid.zip"
    with zipfile.ZipFile(no_rid_zip, "w") as zf:
        zf.writestr("ECHO_EXPORTER.csv", "REGISTRY_ID,FAC_NAME,RCRA_IDS\n,RESIDENCE,CAC003421076\n")
    _, row_iter = iter_echo_rows(no_rid_zip, snapshot_id=uuid4())
    rows = list(row_iter)
    assert len(rows) == 1
    assert rows[0][1] == 1
    assert rows[0][2] is None
    assert json.loads(rows[0][57])["RCRA_IDS"] == "CAC003421076"


class _FakeEchoClient:
    url = "https://echo.epa.gov/files/echodownloads/echo_exporter.zip"

    def size(self) -> int:
        return 1024

    def stream_zip(self, dest: Path) -> tuple[str, int]:
        _make_sample_zip(dest)
        return self.url, dest.stat().st_size


class _FakeConn:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def commit(self) -> None:
        return None


def test_epa_echo_connector_runs_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import opendiscourse_research.ingestion.epa_echo as mod

    artifact_id = uuid4()
    captured: dict[str, Any] = {}

    monkeypatch.setattr(mod, "current_artifacts", lambda _src: {})
    monkeypatch.setattr(
        mod,
        "storage_preview",
        lambda *_a, **_kw: {"approved": True, "reason": "ok", "path": str(tmp_path)},
    )
    monkeypatch.setattr(mod, "register_artifact", lambda *_a, **_kw: {"artifact_id": artifact_id})
    monkeypatch.setattr(mod, "connect", lambda: _FakeConn())

    def _fake_replace(_conn: Any, **kwargs: Any) -> int:
        rows = list(kwargs["rows"])
        captured["n"] = len(rows)
        captured["member"] = kwargs["member_name"]
        return len(rows)

    monkeypatch.setattr(mod.repo, "replace_snapshot", _fake_replace)

    class _FakeRun:
        run_id = uuid4()
        record_count = 0

        def record_target(self, *_a: Any, **_kw: Any) -> None:
            return None

    connector = EpaEchoConnector(
        client=_FakeEchoClient(),  # type: ignore[arg-type]
        retain_dir=tmp_path / "raw",
    )
    monkeypatch.setattr(connector, "start_run", lambda: _FakeRun())
    monkeypatch.setattr(connector, "checkpoint", lambda ctx: ctx)

    run_connector(connector)

    assert connector.result["facilities"] == 2
    assert captured == {"n": 2, "member": "ECHO_EXPORTER.csv"}
    assert list((tmp_path / "raw").glob("*.zip"))
