"""HTTP-only client for GovInfo committee hearings (``CHRG``), no API key required.

Package ids come from GovInfo's public per-year sitemap; each package contributes its
MODS metadata record and the GPO plain-text rendition. Requests are paced and retried.
"""

from __future__ import annotations

import re
import time
from xml.etree import ElementTree

import httpx

from ..telemetry import instrument
from .paced import retry_after_seconds

SITEMAP_URL = "https://www.govinfo.gov/sitemap/CHRG_{year}_sitemap.xml"
MODS_URL = "https://www.govinfo.gov/metadata/pkg/{package}/mods.xml"
HTML_URL = "https://www.govinfo.gov/content/pkg/{package}/html/{package}.htm"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"
PACE_SECONDS = 0.5
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
PACKAGE_ID = re.compile(r"^CHRG-[0-9A-Za-z]+$")
_DETAILS = re.compile(r"/app/details/(CHRG-[0-9A-Za-z]+)$")


class GovInfoHearingsClient:
    """Thin, polite HTTP adapter for the GovInfo CHRG collection."""

    def __init__(
        self,
        *,
        timeout: float = 60.0,
        client: httpx.Client | None = None,
        pace_seconds: float = PACE_SECONDS,
        retries: int = 3,
    ) -> None:
        self._owns_client = client is None
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        ))
        self._pace = pace_seconds
        self._retries = retries

    def sitemap_url(self, year: int) -> str:
        return SITEMAP_URL.format(year=year)

    def estimate_bytes(self, limit: int) -> int:
        """Conservative estimate: ~300 KiB of MODS plus text per hearing."""
        return max(1, limit) * 300 * 1024

    def _get(self, url: str, *, allow_missing: bool = False) -> bytes | None:
        for attempt in range(self._retries + 1):
            try:
                resp = self._client.get(url)
            except httpx.TransportError:
                # dropped/truncated connection or timeout: retry with backoff, then fail loudly
                if attempt >= self._retries:
                    raise
                time.sleep(self._pace * (2**attempt) * 2)
                continue
            if resp.status_code == 404 and allow_missing:
                return None
            if resp.status_code in RETRY_STATUSES and attempt < self._retries:
                asked = retry_after_seconds(resp.headers.get("Retry-After", "")) if resp.status_code == 429 else None
                time.sleep(asked if asked is not None else self._pace * (2**attempt) * 2)
                continue
            resp.raise_for_status()
            return resp.content
        raise RuntimeError(f"unreachable: {url}")  # pragma: no cover

    def list_packages(self, year: int) -> list[str]:
        """Sorted hearing package ids published in the year's sitemap."""
        content = self._get(self.sitemap_url(year))
        assert content is not None
        root = ElementTree.fromstring(content)
        ids = set()
        for el in root.iter():
            if el.tag.endswith("}loc") or el.tag == "loc":
                match = _DETAILS.search((el.text or "").strip())
                if match:
                    ids.add(match.group(1))
        return sorted(ids)

    def fetch_package(self, package: str) -> tuple[bytes, bytes | None]:
        """Return the MODS record and the text rendition (None when GPO publishes none)."""
        if not PACKAGE_ID.match(package):
            raise ValueError(f"not a GovInfo hearing package id: {package!r}")
        mods = self._get(MODS_URL.format(package=package))
        assert mods is not None
        time.sleep(self._pace)
        text = self._get(HTML_URL.format(package=package), allow_missing=True)
        time.sleep(self._pace)
        return mods, text

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
