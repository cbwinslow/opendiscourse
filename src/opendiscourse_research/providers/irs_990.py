"""HTTP-only streaming client for official IRS Form 990 TEOS CSV indexes (Phase 7B)."""

from __future__ import annotations

import httpx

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
        self._client = client or httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        )

    def index_url(self, year: int) -> str:
        return f"{self.base_url}/{year}/index_{year}.csv"

    def estimate_bytes(self, limit: int) -> int:
        """Conservative byte estimate (~200 bytes per CSV index row)."""
        return max(1, limit + 1) * 256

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

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
