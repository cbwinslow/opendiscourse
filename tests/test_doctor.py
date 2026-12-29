"""Offline tests for ``research-db doctor``."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from opendiscourse_research import doctor


def test_check_api_keys_never_leaks_secret_values() -> None:
    secret = "SUPER_SECRET_KEY_VALUE_12345"
    result = doctor.check_api_keys({"CONGRESS_API_KEY": secret})
    assert result.status == "ok"
    assert "CONGRESS_API_KEY" in result.detail
    assert secret not in result.detail


def test_check_api_keys_warns_when_none_set() -> None:
    result = doctor.check_api_keys({})
    assert result.status == "warn"
    assert "0/" in result.detail


def test_check_disk_thresholds(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    gb = 1024**3
    monkeypatch.setattr(
        doctor.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(free=400 * gb, total=1000 * gb),
    )
    assert doctor.check_disk(tmp_path).status == "ok"

    monkeypatch.setattr(
        doctor.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(free=150 * gb, total=1000 * gb),
    )
    assert doctor.check_disk(tmp_path).status == "warn"

    monkeypatch.setattr(
        doctor.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(free=20 * gb, total=1000 * gb),
    )
    assert doctor.check_disk(tmp_path).status == "fail"


def test_check_services_skips_off_linux(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    assert doctor.check_services().status == "skip"


def test_format_report_json_and_exit_code() -> None:
    checks = [
        doctor.DoctorCheck("disk", "ok", "500 GB free"),
        doctor.DoctorCheck("postgres", "fail", "down", hint="start postgres"),
    ]
    payload = json.loads(doctor.format_report(checks, as_json=True))
    assert payload["ok"] is False
    assert len(payload["checks"]) == 2
    assert doctor.doctor_exit_code(checks) == 1
    assert doctor.doctor_exit_code([checks[0]]) == 0


def test_check_alembic_revision_states() -> None:
    assert doctor.check_alembic_revision(("b5d0f3a2c948",), ("b5d0f3a2c948",)).status == "ok"
    behind = doctor.check_alembic_revision(("a4c9e2f1b837",), ("b5d0f3a2c948",))
    assert behind.status == "warn"
    assert "alembic upgrade head" in behind.hint
    empty = doctor.check_alembic_revision((), ("b5d0f3a2c948",))
    assert empty.status == "warn"
    assert doctor.check_alembic_revision(("abc",), None).status in {"ok", "warn", "skip"}


def test_check_api_keys_reads_dotenv_without_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("export FRED_API_KEY='super-secret-value'\nCENSUS_API_KEY=\"another-secret\"\n", encoding="utf-8")
    result = doctor.check_api_keys({}, env_path=env_file)
    assert result.status == "ok"
    assert "FRED_API_KEY" in result.detail
    assert "CENSUS_API_KEY" in result.detail
    assert "super-secret-value" not in result.detail
    assert "another-secret" not in result.detail
