"""HTTP-only client for the official FBI Crime Data Explorer (CDE) API.

Uses ``FBI_API_KEY`` when set, otherwise falls back to ``CONGRESS_API_KEY`` (both are
free ``api.data.gov`` keys). Never logs or includes the API key in error messages.
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from ..config import settings
from ..telemetry import instrument

BASE_URL = "https://api.usa.gov/crime/fbi/cde"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"

STATE_ABBRS: tuple[str, ...] = (
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL",
    "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
)

OFFENSE_SLUGS: tuple[str, ...] = (
    "violent-crime",
    "property-crime",
    "HOM",
    "RPE",
    "ROB",
    "ASS",
    "BUR",
    "LAR",
    "MVT",
    "ARS",
)


def resolve_fbi_api_key() -> str:
    """Return ``FBI_API_KEY`` or fallback ``CONGRESS_API_KEY`` (both ``api.data.gov`` keys)."""
    key = (os.environ.get("FBI_API_KEY") or os.environ.get("CONGRESS_API_KEY") or settings.congress_api_key or "").strip()
    if not key:
        raise RuntimeError(
            "No data.gov API key found for FBI CDE. Set FBI_API_KEY or CONGRESS_API_KEY in .env."
        )
    return key


class FbiCdeClient:
    """Thin HTTP adapter for ``https://api.usa.gov/crime/fbi/cde``."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = BASE_URL,
        timeout: float = 30.0,
        rate_limit_seconds: float = 0.25,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key or resolve_fbi_api_key()
        self.base_url = base_url.rstrip("/")
        self.rate_limit_seconds = rate_limit_seconds
        self._owns_client = client is None
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        ))

    def _get_bytes(self, path: str, params: dict[str, Any] | None = None) -> tuple[str, bytes]:
        if self.rate_limit_seconds > 0:
            time.sleep(self.rate_limit_seconds)
        query = {**(params or {}), "api_key": self._api_key}
        url = f"{self.base_url}/{path.lstrip('/')}"
        resp = self._client.get(url, params=query)
        if resp.status_code != 200:
            # Never include the query string (contains api_key) in exceptions.
            raise RuntimeError(f"FBI CDE request failed for {path}: HTTP {resp.status_code}")
        return url, resp.content

    def fetch_agencies(self, state_abbr: str) -> tuple[str, bytes]:
        """Download every law-enforcement agency JSON for one state."""
        return self._get_bytes(f"agency/byStateAbbr/{state_abbr.upper()}")

    def fetch_summarized(
        self,
        state_abbr: str,
        offense: str,
        *,
        from_month: str = "01-1985",
        to_month: str = "12-2025",
    ) -> tuple[str, bytes]:
        """Download monthly summarized crime rates/actuals JSON for one state × offense."""
        return self._get_bytes(
            f"summarized/state/{state_abbr.upper()}/{offense}",
            params={"from": from_month, "to": to_month},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
