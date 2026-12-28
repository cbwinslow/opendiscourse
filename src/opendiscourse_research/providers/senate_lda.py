"""HTTP-only client for the official U.S. Senate LDA public API (Phase 7A)."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

from ..telemetry import instrument

BASE_URL = "https://lda.gov/api/v1/filings/"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"


PAGE_SIZE = 25  # the API's maximum; larger values are silently reduced
MAX_RETRY_AFTER = 120.0
#: Early filings were posted thousands at a time under one time of day. The API's pages overlap where the order has ties, so
#: a crowded day is read in one order after another until as many different filings are held as the API counts.
DAY_ORDERINGS = ("registrant__name,client__name", "-dt_posted,client__name", "client__name,registrant__name", "filing_uuid", "-registrant__name", "dt_posted")


@dataclass(frozen=True)
class LdaPages:
    """Consecutive result pages of one filing year, as fetched."""

    url: str
    payload: bytes
    total: int  # filings the API says the year holds
    last_page: int
    complete: bool  # every requested page was full, so later filings cannot change them


class SenateLdaClient:
    """Thin HTTP adapter for ``https://lda.gov/api/v1/filings/``."""

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout: float = 60.0,
        api_key: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url
        self._owns_client = client is None
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={
                "User-Agent": DEFAULT_USER_AGENT,
                "Accept": "application/json",
                **({"Authorization": f"Token {api_key}"} if api_key else {}),
            },
            follow_redirects=True,
        ))

    def build_url(self, *, year: int, page: int = 1, page_size: int = 25) -> str:
        return f"{self.base_url}?filing_year={year}&page={page}&page_size={page_size}"

    def estimate_bytes(self, limit: int) -> int:
        """Conservative byte estimate (~6 KiB per LDA filing JSON object)."""
        return max(1, limit) * 6144

    def fetch_filings(self, *, year: int, limit: int = 100) -> tuple[str, bytes]:
        """Fetch up to ``limit`` filings for ``year`` across pages and return serialized JSON."""
        collected: list[dict[str, Any]] = []
        page = 1
        page_size = min(25, limit)
        first_url = self.build_url(year=year, page=1, page_size=page_size)
        while len(collected) < limit:
            url = self.build_url(year=year, page=page, page_size=page_size)
            resp = self._get_with_retry(url)
            payload = resp.json()
            results = payload.get("results") or []
            if not results:
                break
            collected.extend(results)
            if not payload.get("next"):
                break
            page += 1
        trimmed = collected[:limit]
        return first_url, json.dumps(trimmed, sort_keys=True).encode("utf-8")

    def fetch_pages(self, *, year: int, first_page: int, pages: int) -> LdaPages:
        """Fetch up to ``pages`` pages of a year, oldest posting first so new filings append at the end."""
        filings: list[dict[str, Any]] = []
        first_url = ""
        total, page, full = 0, first_page, True
        for page in range(first_page, first_page + pages):
            url = f"{self.build_url(year=year, page=page, page_size=PAGE_SIZE)}&ordering=dt_posted"
            first_url = first_url or url
            body = self._get_with_retry(url).json()
            results = body.get("results") or []
            total = int(body["count"])
            filings.extend(results)
            full = len(results) == PAGE_SIZE
            if not body.get("next"):
                break
        complete = full and page == first_page + pages - 1
        return LdaPages(first_url, json.dumps(filings, sort_keys=True).encode("utf-8"), total, page, complete)

    def _posted(self, year: int, first: date, last: date) -> str:
        """Both days whole. The API reads a bare end date as the midnight that starts it, which would leave that day out."""
        return f"{self.base_url}?filing_year={year}&filing_dt_posted_after={first}&filing_dt_posted_before={last}T23:59:59.999999"

    def count_posted(self, *, year: int, first: date, last: date) -> int:
        """How many filings of ``year`` the publisher counts as posted from ``first`` through ``last``."""
        return int(self._get_with_retry(f"{self._posted(year, first, last)}&page=1&page_size=1").json()["count"])

    def fetch_day(self, *, year: int, day: date) -> LdaPages:
        """Every filing of ``year`` posted on ``day``, each once; ``complete`` says whether the publisher's count was reached."""
        filings: dict[str, dict[str, Any]] = {}
        first_url, total, page = "", 0, 0
        for ordering in DAY_ORDERINGS:
            page, more = 0, True
            while more:
                page += 1
                url = f"{self._posted(year, day, day)}&page={page}&page_size={PAGE_SIZE}&ordering={ordering}"
                first_url = first_url or url
                body = self._get_with_retry(url).json()
                total = int(body["count"])
                filings.update((filing["filing_uuid"], filing) for filing in body.get("results") or [])
                more = bool(body.get("next")) and len(filings) < total
            if len(filings) >= total:
                break
        payload = json.dumps(list(filings.values()), sort_keys=True).encode("utf-8")
        return LdaPages(first_url, payload, total, page, len(filings) >= total)

    def _get_with_retry(self, url: str, *, max_attempts: int = 8) -> httpx.Response:
        """GET with polite backoff on HTTP 429/5xx responses."""
        for attempt in range(max_attempts):
            try:
                resp = self._client.get(url)
            except httpx.TransportError:
                if attempt + 1 == max_attempts:
                    raise
                time.sleep(min(60.0, 2.0 ** (attempt + 1)))
                continue
            if resp.status_code in (429, 502, 503, 504) and attempt + 1 < max_attempts:
                retry_after = resp.headers.get("retry-after")
                delay = (
                    min(MAX_RETRY_AFTER, float(retry_after) + 1)
                    if retry_after and retry_after.replace(".", "", 1).isdigit()
                    else min(60.0, 2.0 ** (attempt + 1))
                )
                time.sleep(delay)
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError(f"no response from {url}")

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
