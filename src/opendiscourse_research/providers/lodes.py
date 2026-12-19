"""LEHD LODES provider (HTTP only): per-state gzip CSV files from the Census LEHD server."""

from __future__ import annotations

import gzip
import hashlib
from pathlib import Path

from ..ingestion.base import client

BASE = "https://lehd.ces.census.gov/data/lodes/LODES8"
# Release table: LODES version 8 is tabulated on 2020 census blocks; its crosswalk carries the
# 119th-Congress district (``stcd119``), which our 2024 boundary vintage matches.
RELEASES: dict[int, dict[str, object]] = {2022: {"boundary_vintage": 2024, "congress": 119}}
BYTES_PER_STATE_TRIAL = 120 * 1024 * 1024  # generous capacity estimate; Alabama is about 17 MB


def file_urls(state: str, year: int) -> dict[str, str]:
    """The four per-state files: crosswalk, workplace (WAC), residence (RAC) and origin-destination."""
    return {
        "xwalk": f"{BASE}/{state}/{state}_xwalk.csv.gz",
        "wac": f"{BASE}/{state}/wac/{state}_wac_S000_JT00_{year}.csv.gz",
        "rac": f"{BASE}/{state}/rac/{state}_rac_S000_JT00_{year}.csv.gz",
        "od": f"{BASE}/{state}/od/{state}_od_main_JT00_{year}.csv.gz",
    }


def download(url: str, dest: Path) -> tuple[int, str]:
    """Stream ``url`` to ``dest`` and return ``(bytes, sha256)``; refuses anything that is not gzip."""
    digest = hashlib.sha256()
    size = 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    with client() as http, http.stream("GET", url) as response:
        response.raise_for_status()
        with dest.open("wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                if size == 0 and not chunk.startswith(b"\x1f\x8b"):
                    raise ValueError(f"{url} did not return a gzip file")
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    if size == 0:
        raise ValueError(f"{url} returned no bytes")
    with gzip.open(dest) as check:  # fail now on a truncated download, not mid-load
        while check.read(1 << 22):
            pass
    return size, digest.hexdigest()
