"""Unit tests for the ``epa.tri`` provider, parser, and connector."""

from __future__ import annotations

from opendiscourse_research.ingestion.epa_tri import (
    SOURCE_ID,
    EpaTriConnector,
    _build_payload_and_keys,
    _canon,
    parse_header,
)
from opendiscourse_research.providers.epa_tri import parse_year_urls


def test_parse_year_urls_extracts_all_years_sorted() -> None:
    html = """
    <select class="usa-select" id="select_year" name="select_year">
      <option value="/system/files/other-files/2026-12/us_1987_1.zip">1987</option>
      <option value="/system/files/other-files/2026-11/us_2025.zip">2025</option>
      <option value="/system/files/other-files/2026-12/us_2024_1.zip">2024</option>
    </select>
    """
    urls = parse_year_urls(html)
    assert list(urls.keys()) == [2025, 2024, 1987]
    assert urls[2025] == "https://www.epa.gov/system/files/other-files/2026-11/us_2025.zip"
    assert urls[1987] == "https://www.epa.gov/system/files/other-files/2026-12/us_1987_1.zip"


def test_parse_header_strips_trailing_stamp_and_empty_tabs() -> None:
    hdrs, stamp, notice = parse_header("1. FORM TYPE\t2. REPORTING YEAR\t20261021\t\n")
    assert hdrs == ["1. FORM TYPE", "2. REPORTING YEAR"]
    assert stamp == "20261021"
    assert notice is None


def test_parse_header_detects_3b_retirement_notice() -> None:
    text = "The Basic Plus File 3B is only output for reporting years 1987-2010.\n"
    hdrs, stamp, notice = parse_header(text)
    assert hdrs == []
    assert stamp is None
    assert "1987-2010" in (notice or "")


def test_build_payload_and_keys_handles_trifd_and_overflow_columns() -> None:
    headers = [
        "1. FORM TYPE",
        "2. TRIFID",
        "3. FACILITY  STATE",
        "4. LATITUDE",
        "5. CAS NUMBER",
    ]
    canon = [_canon(h) for h in headers]
    values = ["R", "82717TRTNC9543N", "WY", "44.291", "7439-97-6", "extra-value"]
    payload, keys = _build_payload_and_keys(headers, canon, values)
    assert keys["form_type"] == "R"
    assert keys["trifid"] == "82717TRTNC9543N"
    assert keys["state"] == "WY"
    assert keys["latitude"] == 44.291
    assert keys["cas_number"] == "7439-97-6"
    assert payload["_extra_1"] == "extra-value"


def test_connector_source_id() -> None:
    assert EpaTriConnector.source_id == SOURCE_ID
