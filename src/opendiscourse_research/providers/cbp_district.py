"""Census County Business Patterns congressional-district workbook provider (HTTP only)."""

from __future__ import annotations

from .cvap import (
    download,  # an .xlsx is a zip container; same fetch, checksum and not-HTML guard
)

__all__ = ["EXPECTED_BYTES", "RELEASES", "download"]

# reference year -> published workbook, the Congress it is tabulated on (stated in the file's
# own column header) and the TIGER boundary vintage that Congress maps to in the warehouse.
RELEASES: dict[int, dict[str, object]] = {
    2023: {
        "url": "https://www2.census.gov/programs-surveys/cbp/datasets/2023/cbp23cd.xlsx",
        "page": "https://www.census.gov/data/datasets/2023/econ/cbp/2023-cbp.html",
        "congress": 119,
        "boundary_vintage": 2024,
    }
}
EXPECTED_BYTES = 2 * 1024 * 1024  # published workbook is about 0.6 MB; capacity preview only
