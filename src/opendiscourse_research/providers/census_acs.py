"""Census Data API client for ACS 5-year Detailed Tables (HTTP only).

The API key travels in the query string, so no error raised here carries a request URL.
"""

from __future__ import annotations

import time

import httpx

from ..ingestion.base import client
from .paced import retry_after_seconds

BASE = "https://api.census.gov/data"
FIRST_YEAR = 2009
GEOGRAPHIES = {
    "nation": "us:1",
    "state": "state:*",
    "county": "county:*",
    "congressional_district": "congressional district:*",
}
_RETRY = frozenset({429, 500, 502, 503, 504})


class CensusApiError(RuntimeError):
    """The Census API did not return the expected JSON."""


def table_url(year: int, table: str, geography: str) -> str:
    """The request for one table and geography, without the key."""
    return f"{BASE}/{year}/acs/acs5?get=group({table})&for={GEOGRAPHIES[geography]}"


class AcsClient:
    """Reads table lists, field names and data rows; retries busy responses."""

    def __init__(self, api_key: str, *, http: httpx.Client | None = None, wait: float = 2.0) -> None:
        self._key = api_key
        self._http = http or client()
        self._wait = wait

    def close(self) -> None:
        """Close the connection pool."""
        self._http.close()

    def _get(self, url: str, what: str, **params: str) -> bytes:
        for attempt in range(5):
            asked: float | None = None
            try:
                response = self._http.get(url, params=params or None)
            except httpx.HTTPError as exc:
                problem = type(exc).__name__
            else:
                if response.status_code == 200 and response.content.lstrip()[:1] in (b"[", b"{"):
                    return response.content
                problem = f"HTTP {response.status_code}"
                if response.status_code == 200:
                    raise CensusApiError(f"{what}: the Census API did not return data; check CENSUS_API_KEY")
                if response.status_code not in _RETRY:
                    break
                if response.status_code == 429:
                    asked = retry_after_seconds(response.headers.get("Retry-After", ""))
            time.sleep(asked if asked is not None else self._wait * 2**attempt)
        raise CensusApiError(f"{what}: {problem}")

    def groups(self, year: int) -> bytes:
        """Every table published for a release."""
        return self._get(f"{BASE}/{year}/acs/acs5/groups.json", f"ACS {year} table list")

    def variables(self, year: int, table: str) -> bytes:
        """Field names and labels of one table."""
        return self._get(f"{BASE}/{year}/acs/acs5/groups/{table}.json", f"ACS {year} {table} fields")

    def rows(self, year: int, table: str, geography: str) -> bytes:
        """All rows of one table for one geography level."""
        return self._get(
            f"{BASE}/{year}/acs/acs5", f"ACS {year} {table} {geography}",
            get=f"group({table})", **{"for": GEOGRAPHIES[geography]}, key=self._key,
        )
