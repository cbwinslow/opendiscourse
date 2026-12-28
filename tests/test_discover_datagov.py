"""Unit tests for scripts/discover_datagov.py (offline, no live HTTP)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from unittest.mock import patch

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "discover_datagov.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("discover_datagov", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_resolve_api_key_precedence() -> None:
    mod = _load_module()
    assert mod.resolve_api_key({}) == ("DEMO_KEY", "DEMO_KEY")
    assert mod.resolve_api_key({"FEC_API_KEY": "fec"}) == ("fec", "FEC_API_KEY")
    assert mod.resolve_api_key({"CONGRESS_API_KEY": "cong", "FEC_API_KEY": "fec"}) == (
        "cong",
        "CONGRESS_API_KEY",
    )
    assert mod.resolve_api_key({"GOVINFO_API_KEY": "gov", "CONGRESS_API_KEY": "cong"}) == (
        "gov",
        "GOVINFO_API_KEY",
    )
    assert mod.resolve_api_key({"DATA_GOV_API_KEY": "dg", "GOVINFO_API_KEY": "gov"}) == (
        "dg",
        "DATA_GOV_API_KEY",
    )


def test_build_search_url_uses_v4_and_cursor() -> None:
    mod = _load_module()
    url = mod.build_search_url("budget outlays", per_page=5, after="cur123")
    assert url.startswith("https://api.gsa.gov/technology/datagov/v4/search?")
    assert "q=budget+outlays" in url
    assert "per_page=5" in url
    assert "after=cur123" in url


def test_detect_join_keys_and_formats() -> None:
    mod = _load_module()
    raw = {
        "id": "abc-123",
        "title": "Federal Grants by Congressional District and County FIPS",
        "publisher": {"title": "U.S. Treasury"},
        "description": "Includes Treasury Account Symbol (TAS), UEI, EIN, NAICS, and ZIP code.",
        "distribution": [
            {"format": "CSV", "downloadURL": "https://example.gov/data.csv"},
            {"mediaType": "application/json", "accessURL": "https://example.gov/api"},
        ],
    }
    ds = mod.normalize_record(raw, query="grants")
    assert ds.formats == ["csv", "json", "api"]
    for key in ("fips", "county", "zip_zcta", "congressional_district", "uei_duns", "ein", "naics", "tas_account"):
        assert key in ds.join_keys


def test_search_datasets_paginates_and_dedupes() -> None:
    mod = _load_module()
    pages = [
        {
            "after": "p2",
            "results": [
                {"id": "1", "title": "Budget A", "publisher": "OMB", "description": "TAS account"},
                {"id": "2", "title": "Budget A", "publisher": "OMB", "description": "duplicate"},
            ],
        },
        {
            "after": None,
            "results": [
                {"id": "3", "title": "Budget B", "publisher": "CBO", "description": "county FIPS"},
            ],
        },
    ]
    with patch.object(mod, "fetch_page", side_effect=pages) as mock_fetch:
        found = mod.search_datasets(["budget"], api_key="DEMO_KEY", per_page=2, pages=3)

    assert len(found) == 2
    assert [d.title for d in found] == ["Budget A", "Budget B"]
    assert mock_fetch.call_count == 2
    md = mod.render_markdown(found, key_source="DEMO_KEY", queries=["budget"])
    assert "| [Budget A]" in md
    assert "tas_account" in md
    assert "county" in md


def test_url_identifier_not_double_prefixed() -> None:
    mod = _load_module()
    raw = {
        "id": "https://data.ny.gov/api/views/e3kc-m93t",
        "title": "NY Budget",
        "publisher": "data.ny.gov",
        "description": "State budget",
    }
    ds = mod.normalize_record(raw, query="budget")
    assert ds.source_url == "https://data.ny.gov/api/views/e3kc-m93t"
