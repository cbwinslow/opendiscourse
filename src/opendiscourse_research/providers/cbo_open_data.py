"""HTTP client for the official CBO Open Data GitHub repository (``US-CBO/cbo-data``)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from ..telemetry import instrument

RAW_BASE_URL = "https://raw.githubusercontent.com/US-CBO/cbo-data/main"
CATALOG_URL = f"{RAW_BASE_URL}/catalog.json"


class CboOpenDataClient:
    """Thin HTTP client for fetching CBO Open Data catalog and CSV distributions."""

    def __init__(self, *, timeout: float = 120.0) -> None:
        self._client = instrument(httpx.Client(timeout=timeout, follow_redirects=True))

    def fetch_catalog(self) -> dict[str, Any]:
        """Download and parse ``catalog.json`` from ``US-CBO/cbo-data``."""
        resp = self._client.get(CATALOG_URL)
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("datasets"), list):
            raise ValueError("Unexpected CBO catalog.json shape: missing 'datasets' list")
        return payload

    def download_file(self, relative_path: str, dest: Path) -> Path:
        """Stream a relative CSV path from ``US-CBO/cbo-data`` atomically into ``dest``."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = f"{RAW_BASE_URL}/{relative_path.lstrip('/')}"
        tmp = dest.with_suffix(dest.suffix + ".part")
        with self._client.stream("GET", url) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                    fh.write(chunk)
        tmp.replace(dest)
        return dest

    def close(self) -> None:
        self._client.close()
