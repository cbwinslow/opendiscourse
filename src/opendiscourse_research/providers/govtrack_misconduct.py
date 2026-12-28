"""HTTP-only client for the GovTrack Congressional misconduct dataset (CC0-1.0)."""

from __future__ import annotations

import httpx

from ..telemetry import instrument

DEFAULT_URL = "https://raw.githubusercontent.com/govtrack/misconduct/master/misconduct.yaml"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"


class GovTrackMisconductClient:
    """Thin HTTP adapter for ``govtrack/misconduct`` ``misconduct.yaml``."""

    def __init__(
        self,
        *,
        url: str = DEFAULT_URL,
        timeout: float = 30.0,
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
        """Return Content-Length when served, or None if chunked."""
        resp = self._client.head(self.url)
        resp.raise_for_status()
        raw_len = resp.headers.get("content-length")
        return int(raw_len) if raw_len and raw_len.isdigit() else None

    def download(self) -> tuple[str, bytes]:
        """Download the raw YAML bytes from GovTrack's repository."""
        resp = self._client.get(self.url)
        resp.raise_for_status()
        if not resp.content.strip():
            raise RuntimeError(f"GovTrack misconduct file at {self.url} was empty")
        return self.url, resp.content

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
