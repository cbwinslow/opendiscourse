"""HTTP client for DOJ Foreign Agents Registration Act (FARA) bulk CSVs (``doj.fara``)."""

from __future__ import annotations

from pathlib import Path

import httpx

from ..telemetry import instrument

BASE_URL = "https://efile.fara.gov/bulk/zip"
FILES: dict[str, str] = {
    "registrants": f"{BASE_URL}/FARA_All_Registrants.csv.zip",
    "foreign_principals": f"{BASE_URL}/FARA_All_ForeignPrincipals.csv.zip",
    "short_forms": f"{BASE_URL}/FARA_All_ShortForms.csv.zip",
    "documents": f"{BASE_URL}/FARA_All_RegistrantDocs.csv.zip",
}


class DojFaraClient:
    """Thin HTTP client for streaming DOJ FARA bulk CSV ZIP archives."""

    def __init__(self, *, timeout: float = 120.0) -> None:
        self._client = instrument(httpx.Client(timeout=timeout, follow_redirects=True))

    def stream_url(self, url: str, dest: Path) -> Path:
        """Stream a single FARA bulk ZIP to ``dest`` atomically via a ``.part`` file."""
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
