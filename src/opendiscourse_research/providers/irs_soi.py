"""IRS Statistics of Income congressional-district file provider (HTTP only)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..ingestion.base import client

# tax year -> published files and the Congress the IRS states its districts are tabulated on.
# The Congress comes from the IRS documentation guide for that year, not from our own boundaries.
RELEASES: dict[int, dict[str, object]] = {
    2023: {
        "csv": "https://www.irs.gov/pub/irs-soi/23incd.csv",
        "guide": "https://www.irs.gov/pub/irs-soi/23incddocguide.docx",
        "page": "https://www.irs.gov/statistics/soi-tax-stats-data-by-congressional-district-2023",
        "congress": 118,
    }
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
