"""GovInfo listing of federal court cases with published opinions (collection USCOURTS, HTTP only)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any

import httpx

from ..ingestion.base import client as http_client
from .paced import retry_after_seconds

BASE = "https://api.govinfo.gov/published"
PAGE_SIZE = 1000
FIRST_YEAR = 1970
_WAITS = (5, 30, 120)


class CourtListError(RuntimeError):
    """GovInfo did not return the listing; the message never holds the API key."""


def list_url(year: int) -> str:
    """The listing address for one year, without the key."""
    return f"{BASE}/{year}-01-01/{year}-12-31?collection=USCOURTS"


def pages(year: int, api_key: str, *, http: httpx.Client | None = None) -> Iterator[dict[str, Any]]:
    """Yield every page of one year's cases; each holds up to 1,000."""
    session = http or http_client()
    mark: str | None = "*"
    try:
        while mark:
            page = _page(session, year, mark, api_key)
            yield page
            following = page.get("nextPage")
            mark = httpx.URL(following).params.get("offsetMark") if following else None
    finally:
        if http is None:
            session.close()


def _page(session: httpx.Client, year: int, mark: str, api_key: str) -> dict[str, Any]:
    problem = ""
    for wait in (*_WAITS, None):
        asked: float | None = None
        try:
            response = session.get(
                f"{BASE}/{year}-01-01/{year}-12-31", headers={"X-Api-Key": api_key}, timeout=120,
                params={"collection": "USCOURTS", "pageSize": PAGE_SIZE, "offsetMark": mark},
            )
            if response.status_code == 200:
                page = json.loads(response.content)
                if isinstance(page.get("packages"), list) and isinstance(page.get("count"), int):
                    return page
                raise CourtListError(f"court cases {year}: unexpected answer")
            problem = f"HTTP {response.status_code}"
            if response.status_code != 429 and response.status_code < 500:
                break
            if response.status_code == 429:
                asked = retry_after_seconds(response.headers.get("Retry-After", ""))
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            problem = type(exc).__name__
        if wait is not None:
            time.sleep(asked if asked is not None else wait)
    raise CourtListError(f"court cases {year}: {problem}")
