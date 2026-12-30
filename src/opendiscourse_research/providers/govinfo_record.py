"""HTTP-only client for GovInfo Congressional Record daily issues (``CREC``), no API key.

Issue ids come from GovInfo's public per-year sitemap; each issue is one package zip
(about 10 MB) holding per-granule HTML/PDF plus MODS metadata.
"""

from __future__ import annotations

import re
import time
import zipfile
from io import BytesIO
from xml.etree import ElementTree

import httpx

from ..telemetry import instrument
from .paced import retry_after_seconds

SITEMAP_URL = "https://www.govinfo.gov/sitemap/CREC_{year}_sitemap.xml"
ISSUE_URL = "https://www.govinfo.gov/content/pkg/{issue}.zip"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"
#: On a day with two issues the name goes on with the number of the issue or the volume: CREC-2022-05-11-i79, CREC-2018-01-03-v164.
ISSUE_ID = re.compile(r"^CREC-\d{4}-\d{2}-\d{2}(?:-[iv]\d+)?$")
_DETAILS = re.compile(r"/app/details/(CREC-[^/]+)$")
#: Listed a second time: CREC-2025-03-11 holds both issues of that day, and every page of these two (compared text by text, 2026-12-30).
REPEATED = frozenset({"CREC-2025-03-11-i45", "CREC-2025-03-11-i46"})
#: Served by GovInfo, but on none of its lists. Found by a break in the issue numbers (check ``congressional-record-numbers``, 2026-12-30).
UNLISTED = ("CREC-2023-05-31-i93", "CREC-2025-01-03-v171", "CREC-2026-01-03-v172")
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
PACE_SECONDS = 1.0
ESTIMATED_ISSUE_BYTES = 16 * 1024 * 1024


def issues_in(sitemap: bytes) -> list[str]:
    """The issues a sitemap lists. A name of an unknown form is an error: skipping such names hid 41 issues until 2026-12-30."""
    ids = set()
    for el in ElementTree.fromstring(sitemap).iter():
        if (el.tag.endswith("}loc") or el.tag == "loc") and (match := _DETAILS.search((el.text or "").strip())):
            if not ISSUE_ID.match(match[1]):
                raise ValueError(f"GovInfo lists an issue of the Congressional Record under a name this reader does not know: {match[1]}")
            ids.add(match[1])
    return sorted(ids - REPEATED)


class GovInfoRecordClient:
    """Thin, polite HTTP adapter for the GovInfo CREC collection."""

    def __init__(
        self,
        *,
        timeout: float = 180.0,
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

    def issue_url(self, issue: str) -> str:
        if not ISSUE_ID.match(issue):
            raise ValueError(f"not a Congressional Record issue id: {issue!r}")
        return ISSUE_URL.format(issue=issue)

    def estimate_bytes(self, issues: int) -> int:
        return max(1, issues) * ESTIMATED_ISSUE_BYTES

    def _get(self, url: str) -> bytes:
        for attempt in range(self._retries + 1):
            try:
                resp = self._client.get(url)
            except httpx.TransportError:
                # dropped/truncated connection or timeout: retry with backoff, then fail loudly
                if attempt >= self._retries:
                    raise
                time.sleep(self._pace * (2**attempt) * 2)
                continue
            if resp.status_code in RETRY_STATUSES and attempt < self._retries:
                asked = retry_after_seconds(resp.headers.get("Retry-After", "")) if resp.status_code == 429 else None
                time.sleep(asked if asked is not None else self._pace * (2**attempt) * 2)
                continue
            resp.raise_for_status()
            return resp.content
        raise RuntimeError(f"unreachable: {url}")  # pragma: no cover

    def sitemap(self, year: int) -> bytes:
        """The publisher's list of the year's issues, as sent."""
        return self._get(self.sitemap_url(year))

    def list_issues(self, year: int) -> list[str]:
        """Sorted ids of the issues listed in the year's sitemap (``UNLISTED`` ones are not on it)."""
        return issues_in(self.sitemap(year))

    def fetch_issue(self, issue: str) -> bytes:
        """Download one issue zip and check that it really is a zip."""
        content = self._get(self.issue_url(issue))
        time.sleep(self._pace)
        if not zipfile.is_zipfile(BytesIO(content)):
            raise ValueError(f"{issue}: response was not a zip archive")
        return content

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
