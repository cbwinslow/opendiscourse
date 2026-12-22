"""Census County Business Patterns congressional-district workbook provider (HTTP only)."""

from __future__ import annotations

from .cvap import (
    download,  # an .xlsx is a zip container; same fetch, checksum and not-HTML guard
)

__all__ = ["EXPECTED_BYTES", "RELEASES", "download"]

# reference year -> published workbook, the Congress it is tabulated on (stated in the file's
# own column header) and the TIGER boundary vintage that Congress maps to in the warehouse.
# 2017 is published too, but with other columns and withheld cells; earlier years have no workbook.
_CONGRESS_BY_YEAR = {2018: 116, 2019: 116, 2020: 116, 2021: 118, 2022: 118, 2023: 119}


def _boundary_vintage(congress: int) -> int:
    """Historical shapes are keyed by the Congress's first year; the 119th is the Census 2024 set."""
    return 2024 if congress == 119 else 1789 + 2 * (congress - 1)


RELEASES: dict[int, dict[str, object]] = {
    year: {
        "url": f"https://www2.census.gov/programs-surveys/cbp/datasets/{year}/cbp{year % 100}cd.xlsx",
        "page": f"https://www.census.gov/data/datasets/{year}/econ/cbp/{year}-cbp.html",
        "congress": congress,
        "boundary_vintage": _boundary_vintage(congress),
    }
    for year, congress in _CONGRESS_BY_YEAR.items()
}
EXPECTED_BYTES = 2 * 1024 * 1024  # published workbook is about 0.6 MB; capacity preview only
