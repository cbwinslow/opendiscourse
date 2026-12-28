"""HTTP-only client for NYC Open Data Socrata municipal legislation (Phase 4B)."""

from __future__ import annotations

import httpx

from ..telemetry import instrument

DEFAULT_BASE_URL = "https://data.cityofnewyork.us/resource/6ctv-n46c.json"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"


class NycOpenDataClient:
    """Thin HTTP adapter for NYC Open Data Socrata dataset ``6ctv-n46c``."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url
        self._owns_client = client is None
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
        ))

    def build_url(self, *, limit: int = 200, offset: int = 0) -> str:
        """Build a deterministic Socrata JSON query URL."""
        return (
            f"{self.base_url}"
            f"?$order=modified_date%20DESC,matter_id%20DESC"
            f"&$limit={limit}&$offset={offset}"
        )

    def estimate_bytes(self, limit: int) -> int:
        """Conservative byte estimate for capacity preview (~2 KiB per legislation row)."""
        return max(1, limit) * 2048

    def fetch_legislation_json(self, *, limit: int = 200, offset: int = 0) -> tuple[str, bytes]:
        """Download a bounded JSON page of NYC Council bills and local laws."""
        url = self.build_url(limit=limit, offset=offset)
        response = self._client.get(url)
        response.raise_for_status()
        return url, response.content

    def count(self) -> int:
        """How many bills and local laws the city publishes now."""
        response = self._client.get(f"{self.base_url}?$select=count(*)")
        response.raise_for_status()
        return int(response.json()[0]["count"])

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
