"""HTTP-only client for official FEC bulk download archives (Phase 5A)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from ..telemetry import instrument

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
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        ))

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

    def published(self, cycle: int, family: str) -> tuple[int, str]:
        """Size and ``Last-Modified`` of the archive the FEC serves now; both identify a publication."""
        url = self.archive_url(cycle, family)
        resp = self._client.head(url)
        resp.raise_for_status()
        size, modified = resp.headers.get("content-length", ""), resp.headers.get("last-modified", "")
        if not size.isdigit() or not modified:
            raise RuntimeError(f"FEC server did not state the size and date of {url}")
        return int(size), modified

    def download(self, cycle: int, family: str) -> tuple[str, bytes]:
        url = self.archive_url(cycle, family)
        resp = self._client.get(url)
        resp.raise_for_status()
        return url, resp.content

    def download_to_file(
        self,
        cycle: int,
        family: str,
        dest: Path,
        *,
        chunk_bytes: int = 1024 * 1024,
    ) -> tuple[str, str, int]:
        """Stream an FEC bulk zip archive directly to ``dest``, returning ``(url, sha256, bytes)``."""
        url = self.archive_url(cycle, family)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(dest.suffix + ".part")
        hasher = hashlib.sha256()
        total = 0
        with self._client.stream("GET", url) as resp:
            resp.raise_for_status()
            with part.open("wb") as handle:
                for chunk in resp.iter_bytes(chunk_size=chunk_bytes):
                    if not chunk:
                        continue
                    handle.write(chunk)
                    hasher.update(chunk)
                    total += len(chunk)
        part.replace(dest)
        return url, hasher.hexdigest(), total

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
