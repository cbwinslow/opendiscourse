"""The optional legacy lake must never be required, and never hardcoded."""

from pathlib import Path

import pytest

from opendiscourse_research import audit, config, legvalidate
from opendiscourse_research.ingestion import fec_bulk


def test_unset_lake_means_no_path(monkeypatch) -> None:
    monkeypatch.setattr(config.settings, "legacy_lake_root", None)
    assert config.legacy_lake_path("government") is None
    with pytest.raises(FileNotFoundError, match="LEGACY_LAKE_ROOT"):
        legvalidate.billstatus_root()


def test_set_lake_resolves_under_root(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(config.settings, "legacy_lake_root", str(tmp_path))
    assert legvalidate.billstatus_root() == tmp_path.joinpath(*legvalidate.BILLSTATUS_PARTS)
    assert fec_bulk.legacy_root() == tmp_path / "government" / "fec_bulk_data"


def test_fec_discovery_is_empty_without_a_lake(monkeypatch) -> None:
    monkeypatch.setattr(config.settings, "legacy_lake_root", None)
    assert fec_bulk.discover_family("pas2") == []


def test_audit_reports_roots_missing_without_a_lake(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(config.settings, "legacy_lake_root", None)
    monkeypatch.setattr(config.settings, "data_root", str(tmp_path / "raw"))
    result = audit.audit_leg()
    assert all(not root["exists"] for root in result["roots"])


def test_no_machine_specific_paths_in_source() -> None:
    root = Path(__file__).resolve().parents[1] / "src"
    offenders = [
        str(p)
        for p in root.rglob("*.py")
        if "/mnt/storage" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_fec_preview_fails_closed_when_nothing_to_measure(monkeypatch) -> None:
    monkeypatch.setattr(config.settings, "legacy_lake_root", None)
    monkeypatch.setattr(fec_bulk, "_registered_artifacts", lambda family: [])
    preview = fec_bulk.preview_family("pas2")
    assert preview["approved"] is False
    assert preview["reason"] == "sizes unavailable"


def test_fec_preview_measures_registered_files(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(config.settings, "legacy_lake_root", None)
    archive = tmp_path / "pas224.zip"
    archive.write_bytes(b"x" * 1000)
    monkeypatch.setattr(
        fec_bulk, "_registered_artifacts", lambda family: [{"local_path": str(archive)}]
    )
    preview = fec_bulk.preview_family("pas2")
    assert preview["download_bytes"] == 1000
