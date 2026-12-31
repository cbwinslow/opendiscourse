"""Unit tests for the ``epa.tri`` provider, parser, and connector."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.data_checks import load_checks
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.epa_tri import (
    SOURCE_ID,
    EpaTriConnector,
    _build_payload_and_keys,
    _canon,
    _repair_note,
    load_epa_tri,
    parse_header,
    place_wide_rows,
)
from opendiscourse_research.ingestion.shifted_rows import Shape, learn_shapes, place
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


HEADERS = [
    "1. REPORTING YEAR", "2. TRIFID", "3. FACILITY NAME", "4. PARTIAL FACILITY IND", "5. PUBLIC CONTACT NAME",
    "6. PUBLIC CONTACT PHONE", "7. PRIMARY NAICS CODE", "8. LATITUDE", "9. LONGITUDE", "10. LANDFILL NAME",
    "11. LANDFILL ADDRESS", "12. LANDFILL STATE",
]  # fmt: skip


def _row(number: int, contact: str = "PAT LEE", landfill: str = "SOUTH LANDFILL") -> str:
    values = ["2025", f"{number:05d}PLANT", f"PLANT {number}", "NO", contact, "5551234567", "336350"]
    return "\t".join([*values, "39.12", "-87.40", landfill, "1 MAIN ST", "IN", ""])


def _zip(path: Path, rows: list[str]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("US_4_2025.txt", "\r\n".join(["\t".join([*HEADERS, "20261021"]), *rows, ""]))
        zf.writestr("US_3b_2025.txt", "The Basic Plus File 3B is only output for reporting years 1987-2010.\r\n")
    return path


NORMAL = [_row(n) for n in range(1200)]


def test_a_tab_inside_a_contact_name_does_not_move_the_later_values(tmp_path: Path) -> None:
    line = _row(7, contact="RAY\tSHELTON")
    with zipfile.ZipFile(_zip(tmp_path / "a.zip", [*NORMAL, line])) as zf:
        placements, short = place_wide_rows(zf, "US_4_2025.txt", len(HEADERS))
    assert list(placements) == [1201]
    assert short == 0
    assert placements[1201].status == "repaired"
    payload, keys = _build_payload_and_keys(HEADERS, [_canon(h) for h in HEADERS], placements[1201].values)
    assert payload["5. PUBLIC CONTACT NAME"] == "RAY SHELTON"
    assert (keys["latitude"], keys["longitude"], keys["primary_naics"]) == (39.12, -87.40, "336350")
    assert "_extra_1" not in payload


def test_a_value_that_could_end_in_two_places_is_left_out_and_reported(tmp_path: Path) -> None:
    line = _row(7, landfill="WASTE -\tHASTINGS LANDFILL")
    with zipfile.ZipFile(_zip(tmp_path / "a.zip", [*NORMAL, line, "2025\tshort"])) as zf:
        placements, short = place_wide_rows(zf, "US_4_2025.txt", len(HEADERS))
    placed = placements[1201]
    assert placed.status == "partly repaired"
    assert [HEADERS[col] for col in placed.undecided] == ["10. LANDFILL NAME", "11. LANDFILL ADDRESS"]
    assert placed.values[7:9] == ["39.12", "-87.40"]
    assert placed.values[11] == "IN"
    note = _repair_note(placements, short) or ""
    assert "0 repaired, 1 partly repaired, 0 not repaired" in note
    assert "1 rows with fewer tabs" in note


def test_a_row_that_fits_no_way_is_not_guessed() -> None:
    shapes = [Shape(re.compile("[0-9]+"), may_be_blank=False), Shape(), Shape(re.compile("[A-Z]{2}"))]
    placed = place(["x", "a", "b", "IN"], shapes)
    assert placed.status == "not repaired"
    assert placed.values == [None, None, None]
    assert place([str(n) for n in range(60)], shapes).status == "not repaired", "too many extra values to try"


def test_one_odd_value_or_too_few_values_teach_no_shape() -> None:
    rows = [["1", "IN", ""]] * 5 + [["1", "Indiana", ""]]
    shapes = learn_shapes(rows, 3, named=2, min_values=6)
    assert shapes[0].fits("22") and not shapes[0].fits("x") and not shapes[0].fits("")
    assert shapes[1].fits("anything")
    assert not shapes[2].fits("a value without a header")
    assert learn_shapes(rows, 3, named=2, min_values=7)[0].fits("x")


class _FakeEpa:
    """EPA's page and files, with a count of the downloads."""

    def __init__(self, rows: list[str], folder: str) -> None:
        self.rows, self.folder, self.downloads = rows, folder, 0

    def discover_years(self) -> dict[int, str]:
        return {year: f"https://www.epa.gov/{self.folder}/us_{year}.zip" for year in (2025, 2024)}

    def stream_url(self, _url: str, dest: Path) -> Path:
        self.downloads += 1
        return _zip(dest, self.rows)

    def close(self) -> None:
        """Nothing to close."""


@pytest.mark.db
def test_loading_again_reuses_the_file_replaces_the_rows_and_follows_a_revision() -> None:
    def problems(check: str) -> list[tuple[str, str]]:
        sql = next(c.sql for c in load_checks() if c.id == check)
        with connect() as conn:
            return [tuple(row.values()) if isinstance(row, dict) else tuple(row) for row in conn.execute(sql)]

    with cloned_database():
        sync_inventory()
        epa = _FakeEpa([*NORMAL, _row(7, contact="RAY\tSHELTON"), _row(8, landfill="WASTE -\tHASTINGS")], "2026-11")
        first = load_epa_tri(years=[2025], client=epa)[0]  # type: ignore[arg-type]
        assert first["total_rows"] == 1202
        assert first["row_notes"] == {"4": "2 rows with an extra tab: 1 repaired, 1 partly repaired, 0 not repaired"}
        again = load_epa_tri(years=[2025], client=epa)[0]  # type: ignore[arg-type]
        assert (epa.downloads, again["replaced_snapshots"]) == (1, 1)
        assert again["artifact_id"] == first["artifact_id"]
        with connect() as conn:
            rows = conn.execute(
                "SELECT latitude, longitude, payload FROM fact.epa_tri_record WHERE payload ? '_row_repair' ORDER BY row_number"
            ).fetchall()
            values = [tuple(r.values()) if isinstance(r, dict) else tuple(r) for r in rows]
        assert [v[:2] for v in values] == [(39.12, -87.40)] * 2
        assert "RAY\tSHELTON" in values[0][2]["_source_line"]
        assert values[1][2]["_undecided_columns"] == ["10. LANDFILL NAME", "11. LANDFILL ADDRESS"]
        assert problems("epa-tri-columns-line-up") == []
        assert problems("epa-tri-years-listed") == [("2024", "EPA lists it, not loaded")]

        epa.folder, epa.rows = "2027-01", NORMAL
        with pytest.raises(FileNotFoundError, match="not kept"):
            load_epa_tri(years=[2025], download=False, client=epa)  # type: ignore[arg-type]
        assert ("2025", "EPA has revised it: https://www.epa.gov/2027-01/us_2025.zip") in problems("epa-tri-years-listed")
        revised = load_epa_tri(years=[2025], client=epa)[0]  # type: ignore[arg-type]
        assert (epa.downloads, revised["total_rows"], revised["replaced_snapshots"]) == (2, 1200, 1)
        assert problems("epa-tri-complete") == []

        with connect() as conn:
            conn.execute("UPDATE fact.epa_tri_record SET longitude = latitude, latitude = NULL WHERE row_number = 5")
            conn.commit()
        assert len(problems("epa-tri-columns-line-up")) == 1
