"""HTTP-only client for the official U.S. Senate LDA public API (Phase 7A)."""

from __future__ import annotations

import json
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
            resp = self._client.get(url)
            resp.raise_for_status()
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

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
