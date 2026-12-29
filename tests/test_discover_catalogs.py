"""Offline unit tests for scripts/discover_catalogs.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "discover_catalogs.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("discover_catalogs", SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_normalize_census_catalog_groups_and_matches() -> None:
    mod = _load_module()
    payload = {
        "dataset": [
            {"c_dataset": ["acs", "acs5"], "c_vintage": 2020, "title": "ACS 5-Year"},
            {"c_dataset": ["acs", "acs5"], "c_vintage": 2023, "title": "ACS 5-Year"},
            {"c_dataset": ["timeseries", "intltrade"], "c_vintage": 2024, "title": "International Trade"},
        ]
    }
    entries = mod.normalize_census_catalog(payload, ["census.acs_5"])
    by_id = {e.catalog_id: e for e in entries}
    assert by_id["acs/acs5"].status == "tracked"
    assert by_id["acs/acs5"].matched_dataset_id == "census.acs_5"
    assert by_id["acs/acs5"].min_year == 2020
    assert by_id["acs/acs5"].max_year == 2023
    assert by_id["acs/acs5"].vintage_count == 2
    assert by_id["timeseries/intltrade"].status == "candidate"
    assert by_id["timeseries/intltrade"].matched_dataset_id is None


def test_normalize_fred_releases() -> None:
    mod = _load_module()
    payload = {
        "releases": [
            {"id": 10, "name": "Consumer Price Index", "link": "https://fred.stlouisfed.org/"},
            {"id": 2, "name": "Employment Situation"},
        ]
    }
    entries = mod.normalize_fred_releases(payload, ["fred.series"])
    assert [e.catalog_id for e in entries] == ["2", "10"]
    assert all(e.status == "tracked" for e in entries)


def test_normalize_bea_datasets() -> None:
    mod = _load_module()
    payload = {
        "BEAAPI": {
            "Results": {
                "Dataset": [
                    {"DatasetName": "Regional", "DatasetDescription": "Regional Data"},
                    {"DatasetName": "ITA", "DatasetDescription": "International Transactions"},
                ]
            }
        }
    }
    entries = mod.normalize_bea_datasets(payload, ["bea.regional", "bea.national"])
    by_id = {e.catalog_id: e for e in entries}
    assert by_id["Regional"].status == "tracked"
    assert by_id["Regional"].matched_dataset_id == "bea.regional"
    assert by_id["ITA"].status == "candidate"


def test_scan_catalogs_skips_missing_keys_gracefully() -> None:
    mod = _load_module()
    fake_census = {"dataset": [{"c_dataset": ["acs", "acs1"], "c_vintage": 2023, "title": "ACS 1-Year"}]}
    with (
        patch.object(mod, "fetch_json", return_value=fake_census),
        patch.object(mod, "load_dotenv_key", return_value=(None, "unset")),
    ):
        entries, notes = mod.scan_catalogs(["census", "fred", "bea"], delay_seconds=0.0)
    assert len(entries) == 1
    assert entries[0].provider == "census"
    assert any("FRED_API_KEY unset" in n for n in notes)
    assert any("BEA_API_KEY unset" in n for n in notes)
    md = mod.render_markdown(entries, notes=notes)
    assert "acs/acs1" in md
    assert "FRED_API_KEY unset" in md
