"""HTTP-only client for the official U.S. Senate LDA public API (Phase 7A)."""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

BASE_URL = "https://lda.gov/api/v1/filings/"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"


class SenateLdaClient:
    """Thin HTTP adapter for ``https://lda.gov/api/v1/filings/``."""

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
        )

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

    def _get_with_retry(self, url: str, *, max_attempts: int = 5) -> httpx.Response:
        """GET with polite backoff on HTTP 429/5xx responses."""
        for attempt in range(max_attempts):
            resp = self._client.get(url)
            if resp.status_code in (429, 502, 503, 504) and attempt + 1 < max_attempts:
                retry_after = resp.headers.get("retry-after")
                delay = (
                    min(30.0, float(retry_after))
                    if retry_after and retry_after.replace(".", "", 1).isdigit()
                    else min(15.0, 2.0 * (attempt + 1))
                )
                time.sleep(delay)
                continue
            resp.raise_for_status()
            return resp
        resp.raise_for_status()
        return resp

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
