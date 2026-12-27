"""Unit tests for the EPA SDWA connector, parsers, and streaming ZIP readers."""

from __future__ import annotations

import datetime
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Self
from uuid import uuid4

import pytest

from opendiscourse_research.ingestion import epa_sdwa


def _make_sample_zip(path: Path) -> None:
    files = {
        "SDWA_REF_CODE_VALUES.csv": "VALUE_TYPE,VALUE_CODE,VALUE_DESCRIPTION\nENF,EFJ,Federal NOV\n",
        "SDWA_REF_ANSI_AREAS.csv": "ANSI_STATE_CODE,ANSI_ENTITY_CODE,ANSI_NAME,STATE_CODE\n36,115,Washington,NY\n",
        "SDWA_PUB_WATER_SYSTEMS.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,PWS_NAME,POPULATION_SERVED_COUNT,SERVICE_CONNECTIONS_COUNT,"
            "FIRST_REPORTED_DATE,STATE_CODE,ZIP_CODE\n"
            "2026Q3,MO3171198,HIGH POINT ELEMENTARY SCHOOL,250,1,01/15/2005,MO,65042\n"
        ),
        "SDWA_GEOGRAPHIC_AREAS.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,GEO_ID,AREA_TYPE_CODE,TRIBAL_CODE,STATE_SERVED,"
            "ANSI_ENTITY_CODE,ZIP_CODE_SERVED,CITY_SERVED,COUNTY_SERVED,LAST_REPORTED_DATE\n"
            "2026Q3,MO3171198,123,CT,,MO,001,65042,HIGH POINT,MONITEAU,06/01/2020\n"
        ),
        "SDWA_SERVICE_AREAS.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,SERVICE_AREA_TYPE_CODE,IS_PRIMARY_SERVICE_AREA_CODE,"
            "FIRST_REPORTED_DATE,LAST_REPORTED_DATE\n"
            "2026Q3,MO3171198,SC,Y,,12/07/1999\n"
        ),
        "SDWA_FACILITIES.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,FACILITY_ID,FACILITY_NAME,FIRST_REPORTED_DATE\n"
            "2026Q3,MO3171198,1,WELL 1,03/04/2002\n"
        ),
        "SDWA_EVENTS_MILESTONES.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,EVENT_SCHEDULE_ID,EVENT_ACTUAL_DATE\n"
            "2026Q3,MO3171198,964,07/01/1994\n"
        ),
        "SDWA_LCR_SAMPLES.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,SAMPLE_ID,CONTAMINANT_CODE,SAMPLE_MEASURE,UNIT_OF_MEASURE\n"
            "2026Q3,MO3171198,S1,PB90,0.0052,mg/L\n"
        ),
        "SDWA_PN_VIOLATION_ASSOC.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,PN_VIOLATION_ID,RELATED_VIOLATION_ID\n"
            "2026Q3,MO3171198,10,20\n"
        ),
        "SDWA_SITE_VISITS.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,VISIT_ID,VISIT_DATE\n"
            "2026Q3,MO3171198,50,07/31/2026\n"
        ),
        "SDWA_VIOLATIONS_ENFORCEMENT.csv": (
            "SUBMISSIONYEARQUARTER,PWSID,VIOLATION_ID,IS_HEALTH_BASED_IND,VIOL_MEASURE,SEVERITY_IND_CNT,ENFORCEMENT_DATE\n"
            "2026Q3,MO3171198,8404628,Y,1.25,2,08/10/2026\n"
        ),
    }
    with zipfile.ZipFile(path, "w") as zf:
        for name, body in files.items():
            zf.writestr(name, body)


def test_iter_all_streams_parses_all_11_members(tmp_path: Path) -> None:
    zip_path = tmp_path / "SDWA_latest_downloads.zip"
    _make_sample_zip(zip_path)
    sid = uuid4()
    streams = epa_sdwa.iter_all_streams(zip_path, sid)
    assert len(streams) == 11
    materialized = {k: list(v) for k, v in streams.items()}
    assert all(len(rows) == 1 for rows in materialized.values())

    pws = materialized["water_systems"][0]
    assert pws[0] == sid
    assert pws[1] == 1
    assert pws[3] == "MO3171198"
    assert pws[15] == 250
    assert pws[40] == datetime.date(2005, 1, 15)

    lcr = materialized["lcr_samples"][0]
    assert lcr[11] == "PB90"
    assert lcr[13] == Decimal("0.0052")

    viol = materialized["violations"][0]
    assert viol[13] == "Y"
    assert viol[15] == Decimal("1.25")
    assert viol[20] == 2
    assert viol[34] == datetime.date(2026, 8, 10)


def test_open_ended_date_marker_returns_none() -> None:
    assert epa_sdwa._opt_date("--->") is None


def test_invalid_date_fails_fast() -> None:
    with pytest.raises(ValueError, match="unrecognized date format"):
        epa_sdwa._opt_date("2026-08-10")


def test_default_zip_path_returns_path() -> None:
    path = epa_sdwa._default_zip_path()
    assert isinstance(path, Path)
    assert path.name == "SDWA_latest_downloads.zip"


def test_invalid_decimal_fails_fast() -> None:
    with pytest.raises(ValueError, match="invalid decimal"):
        epa_sdwa._opt_dec("not-a-number")


def test_load_epa_sdwa_uses_ingest_run_schema_and_register_artifact_signature(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zip_path = tmp_path / "SDWA_latest_downloads.zip"
    _make_sample_zip(zip_path)

    executed: list[tuple[str, tuple[object, ...]]] = []
    registered: list[tuple[tuple[object, ...], dict[str, object]]] = []

    class _FakeCursor:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def execute(self, sql: str, params: tuple[object, ...]) -> None:
            executed.append((sql, params))

    class _FakeConn:
        committed = 0

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def cursor(self) -> _FakeCursor:
            return _FakeCursor()

        def commit(self) -> None:
            self.committed += 1

        def rollback(self) -> None:
            return None

    fake_conn = _FakeConn()
    artifact_id = uuid4()

    def _fake_register(*args: object, **kwargs: object) -> dict[str, object]:
        registered.append((args, kwargs))
        return {"artifact_id": artifact_id}

    monkeypatch.setattr(epa_sdwa, "connect", lambda: fake_conn)
    monkeypatch.setattr(epa_sdwa, "register_artifact", _fake_register)
    monkeypatch.setattr(epa_sdwa, "retained_path", lambda path, _sha: path)
    monkeypatch.setattr(
        epa_sdwa.repo,
        "replace_snapshot",
        lambda *_args, **_kwargs: {key: 1 for key, _member, _map in epa_sdwa._MEMBER_SPECS},
    )

    result = epa_sdwa.load_epa_sdwa(zip_path=zip_path, download=False)
    assert result["total_rows"] == 11
    assert "dataset_id" in executed[0][0]
    assert "mode" in executed[0][0]
    assert "source_id" not in executed[0][0]
    assert "'succeeded'" in executed[1][0]
    assert executed[1][1][0] == 11
    assert len(registered) == 1
    assert registered[0][0][0] == epa_sdwa.SOURCE_ID
    assert registered[0][1]["conn"] is fake_conn
    assert registered[0][1]["status"] == "downloaded"
