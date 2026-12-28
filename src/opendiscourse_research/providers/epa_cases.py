"""HTTP-only client for the official EPA ECHO ``case_downloads.zip`` archive."""

from __future__ import annotations

from pathlib import Path

import httpx

from ..telemetry import instrument

CASES_URL = "https://echo.epa.gov/files/echodownloads/case_downloads.zip"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"


class EpaCasesClient:
    """Thin streaming HTTP adapter for ``case_downloads.zip`` (~80 MB, zero auth)."""

    def __init__(
        self,
        *,
        url: str = CASES_URL,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.url = url
        self._owns_client = client is None
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        ))

    def size(self) -> int | None:
        resp = self._client.head(self.url)
        resp.raise_for_status()
        raw_len = resp.headers.get("content-length")
        return int(raw_len) if raw_len and raw_len.isdigit() else None

    def stream_zip(self, dest: Path) -> tuple[str, int]:
        tmp = dest.with_suffix(dest.suffix + ".part")
        total = 0
        with self._client.stream("GET", self.url) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                    fh.write(chunk)
                    total += len(chunk)
        if total == 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"EPA cases download was empty for {self.url}")
        tmp.replace(dest)
        return self.url, total

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
