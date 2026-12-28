"""HTTP-only client for official CDC PLACES bulk CSV downloads on ``data.cdc.gov``."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import httpx

from ..telemetry import instrument

BASE_URL = "https://data.cdc.gov"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"

# Official Socrata 4x4 resource IDs verified from https://api.us.socrata.com/api/catalog/v1
# on 2026-12-26 (public domain, zero authentication required).
RELEASE_DATASETS: dict[int, dict[str, str]] = {
    2025: {
        "county": "swc5-untb",
        "tract": "cwsq-ngmh",
        "zcta": "qnzd-25i4",
        "place": "eav7-hnsx",
    },
}


class CdcPlacesClient:
    """Thin streaming HTTP adapter for ``data.cdc.gov`` PLACES bulk CSV exports."""

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        ))

    def csv_url(self, socrata_id: str) -> str:
        """Full unpaginated CSV download URL for a Socrata v3 dataset ID."""
        return f"{self.base_url}/api/v3/views/{socrata_id}/export.csv"

    def row_count(self, socrata_id: str) -> int:
        """Publisher's exact row count via SODA ``$select=count(*)``."""
        url = f"{self.base_url}/resource/{socrata_id}.json"
        resp = self._client.get(url, params={"$select": "count(*)"})
        resp.raise_for_status()
        payload = resp.json()
        if not payload or "count" not in payload[0]:
            raise RuntimeError(f"data.cdc.gov did not return row count for {socrata_id}")
        return int(payload[0]["count"])

    def stream_csv(self, socrata_id: str, dest: Path) -> tuple[str, int]:
        """Stream a full CDC PLACES CSV export to ``dest`` and return ``(url, bytes_written)``."""
        url = self.csv_url(socrata_id)
        tmp = dest.with_suffix(dest.suffix + ".part")
        total = 0
        with self._client.stream("GET", url) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in _iter_chunks(resp.iter_bytes(chunk_size=1024 * 256)):
                    fh.write(chunk)
                    total += len(chunk)
        if total == 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"CDC PLACES download was empty for {url}")
        tmp.replace(dest)
        return url, total

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


def _iter_chunks(chunks: Iterator[bytes]) -> Iterator[bytes]:
    yield from chunks
