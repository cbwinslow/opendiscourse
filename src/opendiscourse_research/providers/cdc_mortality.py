"""HTTP-only client for official CDC NCHS mortality & tract life-expectancy CSVs."""

from __future__ import annotations

from pathlib import Path

import httpx

from ..telemetry import instrument

BASE_URL = "https://data.cdc.gov"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"

# Official Socrata resource IDs verified HTTP 200 on 2026-12-27 (public domain, zero auth).
DATASETS: dict[str, str] = {
    "leading_causes": "bi63-dtpu",
    "weekly_deaths": "u6jv-9ijr",
    "life_expectancy_tract": "5h56-n989",
}


class CdcMortalityClient:
    """Thin streaming HTTP adapter for Socrata v3 CSV exports on ``data.cdc.gov``."""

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
        return f"{self.base_url}/api/v3/views/{socrata_id}/export.csv"

    def row_count(self, socrata_id: str) -> int:
        resp = self._client.get(f"{self.base_url}/resource/{socrata_id}.json", params={"$select": "count(*)"})
        resp.raise_for_status()
        payload = resp.json()
        if not payload or "count" not in payload[0]:
            raise RuntimeError(f"data.cdc.gov did not return row count for {socrata_id}")
        return int(payload[0]["count"])

    def stream_csv(self, socrata_id: str, dest: Path) -> tuple[str, int]:
        url = self.csv_url(socrata_id)
        tmp = dest.with_suffix(dest.suffix + ".part")
        total = 0
        with self._client.stream("GET", url) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                    fh.write(chunk)
                    total += len(chunk)
        if total == 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"CDC mortality download was empty for {url}")
        tmp.replace(dest)
        return url, total

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
