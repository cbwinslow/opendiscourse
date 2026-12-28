"""HTTP-only client for U.S. House Clerk Financial Disclosure XML indexes (Phase 5B)."""

from __future__ import annotations

import time

import httpx

from ..telemetry import instrument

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
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        ))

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

    def trade_report(self, year: int, doc_id: str, *, tries: int = 4, pause: float = 0.2) -> bytes | None:
        """One periodic transaction report as PDF bytes, or None when the House lists it but has no file."""
        url = f"{self.base_url}/ptr-pdfs/{year}/{doc_id}.pdf"
        problem = ""
        for attempt in range(tries):
            time.sleep(pause if attempt == 0 else 5 * 3**attempt)
            try:
                resp = self._client.get(url)
            except httpx.TransportError as exc:
                problem = type(exc).__name__
                continue
            if resp.status_code == 404:
                return None
            if resp.status_code == 200 and resp.content.startswith(b"%PDF"):
                return resp.content
            problem = f"HTTP {resp.status_code}" if resp.status_code != 200 else "the answer was not a PDF"
            if resp.status_code not in (200, 429) and resp.status_code < 500:
                break
        raise RuntimeError(f"House Clerk did not return {url}: {problem}")

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
