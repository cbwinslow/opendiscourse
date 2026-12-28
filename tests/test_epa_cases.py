"""Unit tests for the EPA enforcement cases ZIP reader and Connector."""

from __future__ import annotations

import datetime
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

import pytest

from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.epa_cases import (
    EpaCasesConnector,
    iter_defendants,
    iter_enforcements,
    iter_facilities,
    iter_penalties,
)


def _make_sample_zip(path: Path) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "CASE_ENFORCEMENTS.csv",
            "ACTIVITY_ID,ACTIVITY_NAME,STATE_CODE,REGION_CODE,FISCAL_YEAR,CASE_NUMBER,CASE_NAME,"
            "ACTIVITY_TYPE_CODE,ACTIVITY_TYPE_DESC,ACTIVITY_STATUS_CODE,ACTIVITY_STATUS_DESC,"
            "ACTIVITY_STATUS_DATE,LEAD,CASE_STATUS_DATE,DOJ_DOCKET_NMBR,ENF_OUTCOME_CODE,"
            "ENF_OUTCOME_DESC,TOTAL_PENALTY_ASSESSED_AMT,TOTAL_COST_RECOVERY_AMT,TOTAL_COMP_ACTION_AMT,"
            "HQ_DIVISION,BRANCH,VOLUNTARY_SELF_DISCLOSURE_FLAG,MULTIMEDIA_FLAG,ENF_SUMMARY_TEXT\n"
            "4012,MURATTI,PR,02,1990,02-1990-0398,MURATTI,AFR,Administrative - Formal,CLS,Closed,"
            "05/14/1992,EPA,05/14/1992,,FAP,Final Penalty,15000.25,0,5000,OECA,,N,N,Summary text\n",
        )
        zf.writestr(
            "CASE_FACILITIES.csv",
            "ACTIVITY_ID,CASE_NUMBER,REGISTRY_ID,FACILITY_NAME,LOCATION_ADDRESS,CITY,STATE_CODE,ZIP,PRIMARY_SIC_CODE,PRIMARY_NAICS_CODE\n"
            "4012,02-1990-0398,110000318193,SWEPCO,1 CLIFTON,CLIFTON,NJ,07015,3317,331210\n",
        )
        zf.writestr(
            "CASE_PENALTIES.csv",
            "ACTIVITY_ID,CASE_NUMBER,FED_PENALTY,ST_LCL_PENALTY,TOTAL_SEP,COMPLIANCE_ACTION_COST,FEDERAL_COST_RECOVERY_AMT,STATE_LOCAL_COST_RECOVERY_AMT,PENALTY_COLLECTED_AMT\n"
            "4012,02-1990-0398,15000.25,0,0,5000,,,15000.25\n",
        )
        zf.writestr(
            "CASE_DEFENDANTS.csv",
            "ACTIVITY_ID,CASE_NUMBER,DEFENDANT_NAME,NAMED_IN_COMPLAINT_FLAG,NAMED_IN_SETTLEMENT_FLAG\n"
            "4012,02-1990-0398,MURATTI CONSTRUCTION,Y,Y\n",
        )
    return path


def test_iterators_parse_all_four_epa_case_tables(tmp_path: Path) -> None:
    zip_path = _make_sample_zip(tmp_path / "case_downloads.zip")
    snap = uuid4()

    enfs = list(iter_enforcements(zip_path, snap))
    assert len(enfs) == 1
    assert enfs[0][1] == "4012"
    assert enfs[0][5] == 1990
    assert enfs[0][12] == datetime.date(1992, 5, 14)
    assert enfs[0][18] == Decimal("15000.25")

    facs = list(iter_facilities(zip_path, snap))
    assert facs[0][4] == "110000318193"

    pens = list(iter_penalties(zip_path, snap))
    assert pens[0][4] == Decimal("15000.25")
    assert pens[0][10] == Decimal("15000.25")

    defs = list(iter_defendants(zip_path, snap))
    assert defs[0][4] == "MURATTI CONSTRUCTION"


class _FakeCasesClient:
    url = "https://echo.epa.gov/files/echodownloads/case_downloads.zip"

    def size(self) -> int:
        return 1024

    def stream_zip(self, dest: Path) -> tuple[str, int]:
        _make_sample_zip(dest)
        return self.url, dest.stat().st_size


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


def test_epa_cases_connector_runs_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import opendiscourse_research.ingestion.epa_cases as mod

    artifact_id = uuid4()
    monkeypatch.setattr(mod, "current_artifacts", lambda _src: {})
    monkeypatch.setattr(
        mod,
        "storage_preview",
        lambda *_a, **_kw: {"approved": True, "reason": "ok", "path": str(tmp_path)},
    )
    monkeypatch.setattr(mod, "register_artifact", lambda *_a, **_kw: {"artifact_id": artifact_id})
    monkeypatch.setattr(mod, "connect", lambda: _FakeConn())
    monkeypatch.setattr(
        mod.repo,
        "replace_snapshot",
        lambda _c, **kw: {
            "enforcements": len(list(kw["enforcements"])),
            "facilities": len(list(kw["facilities"])),
            "penalties": len(list(kw["penalties"])),
            "defendants": len(list(kw["defendants"])),
        },
    )

    class _FakeRun:
        run_id = uuid4()
        record_count = 0

        def record_target(self, *_a: Any, **_kw: Any) -> None:
            return None

    connector = EpaCasesConnector(
        client=_FakeCasesClient(),  # type: ignore[arg-type]
        retain_dir=tmp_path / "raw",
    )
    monkeypatch.setattr(connector, "start_run", lambda: _FakeRun())
    monkeypatch.setattr(connector, "checkpoint", lambda ctx: ctx)

    run_connector(connector)

    assert connector.result["enforcements"] == 1
    assert connector.result["facilities"] == 1
    assert connector.result["penalties"] == 1
    assert connector.result["defendants"] == 1
    assert connector.result["total_rows"] == 4


def test_clean_strips_nul_bytes() -> None:
    from opendiscourse_research.ingestion.epa_cases import _clean

    assert _clean("ABC\x00DEF ") == "ABCDEF"
    assert _clean("\x00  ") is None
