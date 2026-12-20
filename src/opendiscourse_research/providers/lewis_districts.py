"""UCLA/Lewis historical congressional district boundaries provider (HTTP only).

Jeffrey B. Lewis, Brandon DeVine, Lincoln Pitcher and Kenneth C. Martis publish a shapefile of every U.S.
congressional district for each Congress, 1st to 119th, as release assets of the MIT-licensed GitHub
repository ``JeffreyBLewis/congressional-district-boundaries`` (tag ``latest-shapefiles``). Only the network
fetch lives here; reading and loading are in ``ingestion/lewis_districts.py``.
"""

from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path

import httpx

from ..ingestion.base import client

REPO = "JeffreyBLewis/congressional-district-boundaries"
RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/tags/latest-shapefiles"
CITATION = (
    "Jeffrey B. Lewis, Brandon DeVine, Lincoln Pitcher, and Kenneth C. Martis. (2013) Digital Boundary Definitions "
    "of U.S. Congressional Districts, 1789-2012 (maintained to 2025). https://cdmaps.polisci.ucla.edu"
)
_ASSET = re.compile(r"^districts(\d{3})\.zip$")


def list_assets() -> dict[int, dict[str, object]]:
    """Return ``{congress: {name, url, size}}`` from the release listing."""
    with client() as http:
        response = http.get(RELEASE_API, headers={"Accept": "application/vnd.github+json"})
        response.raise_for_status()
        assets = response.json().get("assets", [])
    found: dict[int, dict[str, object]] = {}
    for asset in assets:
        match = _ASSET.match(str(asset.get("name", "")))
        if match:
            found[int(match.group(1))] = {
                "name": asset["name"],
                "url": asset["browser_download_url"],
                "size": int(asset["size"]),
            }
    if not found:
        raise ValueError("the Lewis release lists no districtsNNN.zip assets")
    return found


def download(url: str, dest: Path, *, attempts: int = 5) -> tuple[int, str]:
    """Stream ``url`` to ``dest`` and return ``(bytes, sha256)``; retries transient failures, refuses non-zip responses."""
    last: Exception | None = None
    for attempt in range(attempts):
        digest = hashlib.sha256()
        size = 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with client() as http, http.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(300.0, connect=30.0)) as response:
                response.raise_for_status()
                with dest.open("wb") as out:
                    for chunk in response.iter_bytes(1 << 20):
                        if size == 0 and not chunk.startswith(b"PK"):
                            raise ValueError(f"{url} did not return a zip file")
                        out.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            last = exc
            time.sleep(2**attempt)
            continue
        if size == 0:
            raise ValueError(f"{url} returned no bytes")
        return size, digest.hexdigest()
    raise RuntimeError(f"download failed after {attempts} attempts: {url}: {last}")
