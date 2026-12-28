"""HTTP client for EPA Toxics Release Inventory (Basic Plus) (``epa.tri``)."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

import httpx

from ..telemetry import instrument

LANDING_URL = (
    "https://www.epa.gov/toxics-release-inventory-tri-program/"
    "tri-basic-plus-data-files-calendar-years-1987-present"
)
_SELECT_RE = re.compile(
    r'<select[^>]*id=["\']select_year["\'][^>]*>(.*?)</select>',
    re.IGNORECASE | re.DOTALL,
)
_OPTION_RE = re.compile(
    r'<option[^>]*value=["\']([^"\']*?us_(\d{4})(?:_\d+)?\.zip)["\'][^>]*>',
    re.IGNORECASE,
)


def parse_year_urls(html: str, *, base_url: str = LANDING_URL) -> dict[int, str]:
    """Extract ``{reporting_year: absolute_zip_url}`` from EPA's ``#select_year`` dropdown.

    Reading the dropdown dynamically makes the client resilient whenever EPA
    revises a reporting year and moves it under a new ``/YYYY-MM/`` directory.
    """
    match = _SELECT_RE.search(html)
    scope = match.group(1) if match else html
    urls: dict[int, str] = {}
    for rel_url, year_str in _OPTION_RE.findall(scope):
        year = int(year_str)
        urls[year] = urljoin(base_url, rel_url.strip())
    if not urls:
        raise ValueError("No EPA TRI Basic Plus ZIP URLs found in #select_year dropdown")
    return dict(sorted(urls.items(), reverse=True))


class EpaTriClient:
    """Thin HTTP client for discovering and streaming EPA TRI Basic Plus annual ZIPs."""

    def __init__(self, *, landing_url: str = LANDING_URL, timeout: float = 120.0) -> None:
        self.landing_url = landing_url
        self._client = instrument(httpx.Client(timeout=timeout, follow_redirects=True))

    def discover_years(self) -> dict[int, str]:
        """Fetch the EPA landing page and return ``{year: zip_url}`` newest-first."""
        resp = self._client.get(self.landing_url)
        resp.raise_for_status()
        return parse_year_urls(resp.text, base_url=self.landing_url)

    def stream_url(self, url: str, dest: Path) -> Path:
        """Stream a single ZIP URL to ``dest`` atomically via a ``.part`` file."""
        tmp = dest.with_suffix(dest.suffix + ".part")
        with self._client.stream("GET", url) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                    fh.write(chunk)
        tmp.replace(dest)
        return dest

    def close(self) -> None:
        self._client.close()
