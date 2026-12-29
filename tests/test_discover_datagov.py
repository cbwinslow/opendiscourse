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
    assert [d.title for d in found] == ["Budget B", "Budget A"]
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


def test_load_dotenv_keys_and_resolve_fallback(tmp_path: Path) -> None:
    mod = _load_module()
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\n"
        "export GOVINFO_API_KEY='secret-gov'\n"
        'CONGRESS_API_KEY="secret-cong"\n'
        "UNRELATED_SECRET=ignored\n",
        encoding="utf-8",
    )
    loaded = mod.load_dotenv_keys(env_file)
    assert loaded == {"GOVINFO_API_KEY": "secret-gov", "CONGRESS_API_KEY": "secret-cong"}
    assert mod.resolve_api_key({}, env_path=env_file) == ("secret-gov", "GOVINFO_API_KEY (.env)")
    assert mod.resolve_api_key({"DATA_GOV_API_KEY": "env-dg"}, env_path=env_file) == (
        "env-dg",
        "DATA_GOV_API_KEY",
    )


def test_retry_after_seconds_integer_and_invalid() -> None:
    mod = _load_module()
    assert mod.retry_after_seconds("7") == 7.0
    assert mod.retry_after_seconds("999") == 60.0
    assert mod.retry_after_seconds("not-a-date") is None
    assert mod.retry_after_seconds(None) is None


def test_fetch_page_retries_429_respecting_retry_after() -> None:
    import io
    import json
    import urllib.error
    from email.message import Message

    mod = _load_module()
    slept: list[float] = []
    calls = {"n": 0}

    headers = Message()
    headers["Retry-After"] = "5"

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"results": [{"id": "1", "title": "OK"}]}).encode("utf-8")

    def fake_urlopen(req, timeout=30):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(
                req.full_url,
                429,
                "Too Many Requests",
                headers,
                io.BytesIO(b"OVER_RATE_LIMIT"),
            )
        return FakeResp()

    with patch.object(mod.urllib.request, "urlopen", side_effect=fake_urlopen):
        payload = mod.fetch_page("budget", api_key="DEMO_KEY", sleep=slept.append)

    assert calls["n"] == 2
    assert slept == [5.0]
    assert payload["results"][0]["title"] == "OK"


def test_search_datasets_paces_between_requests() -> None:
    mod = _load_module()
    slept: list[float] = []
    with patch.object(mod, "fetch_page", return_value={"results": [], "after": None}):
        mod.search_datasets(["q1", "q2", "q3"], api_key="DEMO_KEY", delay_seconds=1.5, sleep=slept.append)
    assert slept == [1.5, 1.5]


def test_sort_datasets_by_join_keys_keeps_all_records() -> None:
    mod = _load_module()
    items = [
        mod.DiscoveredDataset(
            dataset_id="1",
            title="No Keys",
            publisher="A",
            source_url="https://example.gov/1",
            query="q",
            modified="",
            formats=["csv"],
            join_keys=[],
            description_snippet="",
        ),
        mod.DiscoveredDataset(
            dataset_id="2",
            title="Two Keys",
            publisher="B",
            source_url="https://example.gov/2",
            query="q",
            modified="",
            formats=["csv"],
            join_keys=["county", "fips"],
            description_snippet="",
        ),
        mod.DiscoveredDataset(
            dataset_id="3",
            title="One Key More Formats",
            publisher="C",
            source_url="https://example.gov/3",
            query="q",
            modified="",
            formats=["csv", "json"],
            join_keys=["state"],
            description_snippet="",
        ),
    ]
    ranked = mod.sort_datasets_by_join_keys(items)
    assert len(ranked) == 3
    assert [d.title for d in ranked] == ["Two Keys", "One Key More Formats", "No Keys"]
