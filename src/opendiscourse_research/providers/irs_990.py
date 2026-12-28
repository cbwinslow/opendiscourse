"""HTTP-only streaming client for official IRS Form 990 TEOS CSV indexes (Phase 7B)."""

from __future__ import annotations

import httpx

from ..telemetry import instrument

BASE_URL = "https://apps.irs.gov/pub/epostcard/990/xml"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"


class Irs990Client:
    """Thin HTTP adapter streaming bounded slices of ``index_{year}.csv`` from ``apps.irs.gov``."""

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

    def index_url(self, year: int) -> str:
        return f"{self.base_url}/{year}/index_{year}.csv"

    def estimate_bytes(self, limit: int | None) -> int:
        """Conservative byte estimate (~256 bytes per CSV index row, or ~120 MB for a full year)."""
        if limit is None:
            return 120 * 1024 * 1024
        return max(1, limit + 1) * 256

    def remote_size(self, year: int) -> int | None:
        """Return Content-Length for ``index_{year}.csv`` if the server advertises it."""
        url = self.index_url(year)
        resp = self._client.head(url)
        resp.raise_for_status()
        raw_len = resp.headers.get("content-length")
        return int(raw_len) if raw_len and raw_len.isdigit() else None

    def fetch_index_slice(self, *, year: int, limit: int = 500) -> tuple[str, bytes]:
        """Stream header + up to ``limit`` rows from ``index_{year}.csv`` without downloading all 90+ MB."""
        url = self.index_url(year)
        lines: list[str] = []
        with self._client.stream("GET", url) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines():
                if not raw_line:
                    continue
                lines.append(raw_line)
                if len(lines) >= limit + 1:
                    break
        return url, ("\n".join(lines) + "\n").encode("utf-8")

    def fetch_index_full(self, *, year: int) -> tuple[str, bytes]:
        """Download the entire ``index_{year}.csv`` archive (~90-100 MB, ~500k returns)."""
        url = self.index_url(year)
        chunks: list[bytes] = []
        with self._client.stream("GET", url, timeout=180.0) as resp:
            resp.raise_for_status()
            for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                if chunk:
                    chunks.append(chunk)
        return url, b"".join(chunks)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
