"""Census CVAP special tabulation provider (HTTP only).

Each 5-year ACS Citizen Voting Age Population special tabulation is published
by the U.S. Census Bureau Redistricting Data Office as one zip of CSV files. Only the
network fetch lives here; parsing and loading are in ``ingestion/cvap.py``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..ingestion.base import client

_PAGE = "https://www.census.gov/programs-surveys/decennial-census/about/voting-rights/cvap.{year}.html"
# Releases 2009-2015 exist but hold no congressional-district file, so they cannot be loaded here.
RELEASES: dict[int, dict[str, str]] = {
    year: {
        "url": (
            f"https://www2.census.gov/programs-surveys/decennial/rdo/datasets/{year}/{year}-cvap/"
            f"CVAP_{year - 4}-{year}_ACS_csv_files.zip"
        ),
        "documentation": _PAGE.format(year=year),
        "page": _PAGE.format(year=year),
    }
    for year in range(2016, 2025)
}
RELEASES[2024]["documentation"] = (
    "https://www2.census.gov/programs-surveys/decennial/rdo/technical-documentation/special-tabulation/"
    "CVAP_2020-2024_ACS_documentation_v1.pdf"
)
EXPECTED_BYTES = 70 * 1024 * 1024  # published zip is about 59 MB; used for the capacity preview only


def download(url: str, dest: Path) -> tuple[int, str]:
    """Stream ``url`` to ``dest`` and return ``(bytes, sha256)``; refuses non-zip responses."""
    digest = hashlib.sha256()
    size = 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    with client() as http, http.stream("GET", url) as response:
        response.raise_for_status()
        with dest.open("wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                if size == 0 and not chunk.startswith(b"PK"):
                    raise ValueError(f"{url} did not return a zip file")
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    if size == 0:
        raise ValueError(f"{url} returned no bytes")
    return size, digest.hexdigest()
