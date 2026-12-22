"""IRS Statistics of Income congressional-district file provider (HTTP only)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..ingestion.base import client

# tax year -> published files and the Congress the IRS states its districts are tabulated on.
# The Congress comes from the IRS documentation guide for that year, not from our own boundaries.
# The IRS also publishes 2017, but its guide names no Congress, so that year is left out rather than guessed.
CONGRESS_BY_YEAR = {2018: 116, 2019: 116, 2020: 117, 2021: 117, 2022: 117, 2023: 118}
RELEASES: dict[int, dict[str, object]] = {
    year: {
        "csv": f"https://www.irs.gov/pub/irs-soi/{year % 100}incd.csv",
        "guide": f"https://www.irs.gov/pub/irs-soi/{year % 100}incddocguide.docx",
        "page": f"https://www.irs.gov/statistics/soi-tax-stats-data-by-congressional-district-{year}",
        "congress": congress,
    }
    for year, congress in CONGRESS_BY_YEAR.items()
}
EXPECTED_BYTES = 16 * 1024 * 1024  # the CSV is about 8 MB; capacity preview only


def download(url: str, dest: Path, *, kind: str) -> tuple[int, str]:
    """Stream ``url`` to ``dest``; ``kind`` is ``csv`` or ``docx`` and rejects HTML error pages."""
    digest = hashlib.sha256()
    size = 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    with client() as http, http.stream("GET", url, headers={"User-Agent": "Mozilla/5.0 opendiscourse-research"}) as response:
        response.raise_for_status()
        with dest.open("wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                head = chunk[:64].lstrip().lower()
                if size == 0 and (head.startswith((b"<!doctype", b"<html")) or (kind == "docx" and not chunk.startswith(b"PK"))):
                    raise ValueError(f"{url} did not return a {kind} file")
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    if size == 0:
        raise ValueError(f"{url} returned no bytes")
    return size, digest.hexdigest()
