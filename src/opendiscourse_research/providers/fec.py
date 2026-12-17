"""HTTP-only client for official FEC bulk download archives (Phase 5A)."""

from __future__ import annotations

import httpx

BASE_URL = "https://www.fec.gov/files/bulk-downloads"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"


class FecBulkClient:
    """Thin HTTP adapter for ``https://www.fec.gov/files/bulk-downloads/{cycle}/{family}{yy}.zip``."""

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        )

    def archive_url(self, cycle: int, family: str) -> str:
        yy = cycle % 100
        return f"{self.base_url}/{cycle}/{family}{yy:02d}.zip"

    def size(self, cycle: int, family: str) -> int:
        url = self.archive_url(cycle, family)
        resp = self._client.head(url)
        resp.raise_for_status()
        raw_len = resp.headers.get("content-length")
        if raw_len is None or not raw_len.isdigit():
            raise RuntimeError(f"FEC server did not return Content-Length for {url}")
        return int(raw_len)

    def download(self, cycle: int, family: str) -> tuple[str, bytes]:
        url = self.archive_url(cycle, family)
        resp = self._client.get(url)
        resp.raise_for_status()
        return url, resp.content

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
