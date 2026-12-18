"""HTTP-only client for the CourtListener REST API v4 search endpoint (Free Law Project).

Authentication is a free account token sent as ``Authorization: Token <key>`` (setting
``courtlistener_api_key`` / env ``COURTLISTENER_API_KEY``). The token is never logged and
never put in a URL. Authenticated accounts may make 5,000 queries per hour; requests are
paced and 429/5xx responses are retried, honouring ``Retry-After``.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import httpx

from ..telemetry import instrument

SEARCH_URL = "https://www.courtlistener.com/api/rest/v4/search/"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"
PACE_SECONDS = 1.0
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
BYTES_PER_CLUSTER = 12 * 1024  # metadata and snippets only


class CourtListenerAuthError(RuntimeError):
    """Raised when the API token is missing or rejected."""


class CourtListenerClient:
    """Thin, polite adapter for opinion-cluster search results."""

    def __init__(
        self,
        api_key: str | None,
        *,
        client: httpx.Client | None = None,
        pace_seconds: float = PACE_SECONDS,
        retries: int = 3,
    ) -> None:
        if not api_key:
            raise CourtListenerAuthError(
                "COURTLISTENER_API_KEY is not set; create a free token at "
                "https://www.courtlistener.com/ and add it to .env"
            )
        self._owns_client = client is None
        self._client = client or instrument(
            httpx.Client(
                timeout=60.0,
                headers={"User-Agent": DEFAULT_USER_AGENT},
                follow_redirects=True,
            )
        )
        self._headers = {"Authorization": f"Token {api_key}"}
        self._pace = pace_seconds
        self._retries = retries

    def _get(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        for attempt in range(self._retries + 1):
            resp = self._client.get(url, params=params, headers=self._headers)
            if resp.status_code in (401, 403):
                raise CourtListenerAuthError(
                    f"CourtListener rejected the API token (HTTP {resp.status_code}); "
                    "check COURTLISTENER_API_KEY"
                )
            if resp.status_code in RETRY_STATUSES and attempt < self._retries:
                wait = resp.headers.get("retry-after", "")
                time.sleep(float(wait) if wait.isdigit() else self._pace * (2**attempt) * 2)
                continue
            resp.raise_for_status()
            return resp.json()
        raise RuntimeError("unreachable")  # pragma: no cover

    def search_clusters(
        self, *, court: str, filed_after: str, filed_before: str, limit: int
    ) -> Iterator[dict[str, Any]]:
        """Yield up to ``limit`` opinion clusters for one court and filing window, oldest first."""
        params: dict[str, Any] | None = {
            "type": "o",
            "court": court,
            "filed_after": filed_after,
            "filed_before": filed_before,
            "order_by": "dateFiled asc",
            "stat_Precedential": "on",
        }
        url = SEARCH_URL
        seen = 0
        while url and seen < limit:
            page = self._get(url, params)
            for result in page.get("results", []):
                yield result
                seen += 1
                if seen >= limit:
                    return
            url, params = page.get("next") or "", None
            time.sleep(self._pace)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
