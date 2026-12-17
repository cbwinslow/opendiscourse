"""HTTP-only client for U.S. House Clerk Financial Disclosure XML indexes (Phase 5B)."""

from __future__ import annotations

import httpx

BASE_URL = "https://disclosures-clerk.house.gov/public_disc"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"


class HouseFdClient:
    """Thin HTTP adapter for ``https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.zip``."""

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        )

    def archive_url(self, year: int) -> str:
        return f"{self.base_url}/financial-pdfs/{year}FD.zip"

    def size(self, year: int) -> int:
        url = self.archive_url(year)
        resp = self._client.head(url)
        resp.raise_for_status()
        raw_len = resp.headers.get("content-length")
        if raw_len is None or not raw_len.isdigit():
            raise RuntimeError(f"House Clerk server did not return Content-Length for {url}")
        return int(raw_len)

    def download(self, year: int) -> tuple[str, bytes]:
        url = self.archive_url(year)
        resp = self._client.get(url)
        resp.raise_for_status()
        return url, resp.content

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
