"""HTTP-only client for GovInfo package collections with MODS records, no API key.

Covers the document collections that explain what Congress did with a bill: committee
reports (``CRPT``), public laws (``PLAW``) and congressional documents (``CDOC``), plus bill text
(``BILLS``) where GovInfo has no bulk XML: 1993-2012, and some later texts. Package
ids come from GovInfo's public per-year sitemap; each package contributes its MODS record
and one HTML text rendition (a pre-formatted GPO text block).
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime
from xml.etree import ElementTree

import httpx

from ..telemetry import instrument
from .paced import retry_after_seconds

SITEMAP_URL = "https://www.govinfo.gov/sitemap/{collection}_{year}_sitemap.xml"
MODS_URL = "https://www.govinfo.gov/metadata/pkg/{package}/mods.xml"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"
PACE_SECONDS = 0.5
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
NOT_FOUND_MARKER = b"The page you requested cannot be found"


class PackageUnavailable(ValueError):
    """The sitemap lists a package whose MODS record GovInfo does not serve (yet)."""


@dataclass(frozen=True)
class Collection:
    """What differs between GovInfo collections: id shape, text rendition, first year."""

    code: str
    document_type: str
    text_path: str  # relative to /content/pkg/{package}/
    text_name: str  # member name inside the retained bundle
    first_year: int  # first year the sitemap lists packages (verified 2026-12-20)
    title: str
    xml_since: int | None = None  # from this year on another source brings most packages as XML; only the others are loaded here


COLLECTIONS: dict[str, Collection] = {
    "CRPT": Collection("CRPT", "govinfo_crpt", "html/{package}.htm", "{package}.htm", 1995, "Congressional committee reports"),
    "PLAW": Collection("PLAW", "govinfo_plaw", "html/{package}.htm", "{package}.htm", 1995, "Public laws"),
    "CDOC": Collection("CDOC", "govinfo_cdoc", "html/{package}.htm", "{package}.htm", 1862, "Congressional documents"),
    # The 113th Congress (2013) onward comes as XML through ``sync-bill-text``, apart from about a hundred texts without XML.
    "BILLS": Collection("BILLS", "govinfo_bill_html", "html/{package}.htm", "{package}.htm", 1993, "Bill text without XML", 2013),
}


def packages_in(code: str, sitemap: bytes, *, changed_before: datetime | None = None) -> list[str]:
    """The packages a sitemap lists, or only those last changed before a moment. A name of an unknown form is an error: skipping such names once hid 41 issues of the Congressional Record."""
    ids = set()
    for url in ElementTree.fromstring(sitemap):
        fields = {el.tag.rsplit("}", 1)[-1]: (el.text or "").strip() for el in url}
        if match := re.search(r"/app/details/([^/]+)$", fields.get("loc", "")):
            if not re.fullmatch(rf"{code}-[0-9A-Za-z]+", match[1]):
                raise ValueError(f"GovInfo lists a {code} package under a name this reader does not know: {match[1]}")
            if changed_before is None or not fields.get("lastmod") or datetime.fromisoformat(fields["lastmod"]) < changed_before:
                ids.add(match[1])
    return sorted(ids)


class GovInfoCollectionClient:
    """Thin, polite HTTP adapter for one GovInfo package collection."""

    def __init__(
        self,
        collection: str | Collection,
        *,
        timeout: float = 60.0,
        client: httpx.Client | None = None,
        pace_seconds: float = PACE_SECONDS,
        retries: int = 3,
    ) -> None:
        if isinstance(collection, str):
            if collection not in COLLECTIONS:
                raise ValueError(f"unsupported GovInfo collection {collection!r}; use one of {sorted(COLLECTIONS)}")
            collection = COLLECTIONS[collection]
        self.collection = collection
        self._owns_client = client is None
        self._client = client or instrument(
            httpx.Client(timeout=timeout, headers={"User-Agent": DEFAULT_USER_AGENT}, follow_redirects=True)
        )
        self._pace = pace_seconds
        self._retries = retries
        self._package = re.compile(rf"^{collection.code}-[0-9A-Za-z]+$")

    def sitemap_url(self, year: int) -> str:
        return SITEMAP_URL.format(collection=self.collection.code, year=year)

    def text_url(self, package: str) -> str:
        return f"https://www.govinfo.gov/content/pkg/{package}/" + self.collection.text_path.format(package=package)

    def estimate_bytes(self, packages: int) -> int:
        """Conservative: 400 KiB of MODS plus text per package."""
        return max(1, packages) * 400 * 1024

    def _get(self, url: str, *, allow_missing: bool = False) -> bytes | None:
        for attempt in range(self._retries + 1):
            try:
                resp = self._client.get(url)
            except httpx.TransportError:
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

    def sitemap(self, year: int) -> bytes | None:
        """The publisher's list of the year's packages, as sent; None when it has no list for the year."""
        return self._get(self.sitemap_url(year), allow_missing=True)

    def list_packages(self, year: int) -> list[str]:
        """Sorted package ids the year's sitemap lists; empty when the publisher has none."""
        content = self.sitemap(year)
        return packages_in(self.collection.code, content) if content is not None else []

    def fetch_package(self, package: str) -> tuple[bytes, bytes | None]:
        """Return the MODS record and the text rendition (None when GPO publishes none)."""
        if not self._package.match(package):
            raise ValueError(f"not a GovInfo {self.collection.code} package id: {package!r}")
        mods = self._get(MODS_URL.format(package=package))
        assert mods is not None
        time.sleep(self._pace)
        if b"<mods" not in mods:  # an HTML error page served as HTTP 200
            raise PackageUnavailable(f"GovInfo serves no MODS record for {package}")
        text = self._get(self.text_url(package), allow_missing=True)
        time.sleep(self._pace)
        if text is not None and NOT_FOUND_MARKER in text:
            text = None  # GovInfo serves some missing renditions as an HTTP 200 error page
        return mods, text

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
