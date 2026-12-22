"""USAspending ``spending_by_geography`` provider (HTTP only): publisher-aggregated district totals."""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from ..ingestion.base import client as http_client
from .usaspending import BASE_URL, fiscal_year_window

URL = f"{BASE_URL}/search/spending_by_geography/"
# USAspending requires every award_type_code in one search to belong to one group.
AWARD_GROUPS: dict[str, tuple[str, ...]] = {
    "contracts": ("A", "B", "C", "D"),
    "grants": ("02", "03", "04", "05"),
    "direct_payments": ("06", "10"),
    "loans": ("07", "08"),
    "other": ("09", "11"),
}
SCOPES = ("place_of_performance", "recipient_location")
# The publisher answers 403 for a while after many requests, then accepts the same request again.
REFUSED_WAIT_SECONDS = 60
APPROX_BYTES_PER_CALL = 200 * 1024  # about 442 district rows; capacity preview only


def request_body(fiscal_year: int, group: str, scope: str) -> dict[str, Any]:
    """The request for one fiscal year, award group and scope at award level."""
    start, end = fiscal_year_window(fiscal_year)
    return {
        "scope": scope,
        "geo_layer": "district",
        "spending_level": "awards",
        "filters": {"time_period": [{"start_date": start, "end_date": end}], "award_type_codes": list(AWARD_GROUPS[group])},
    }


def fetch(fiscal_year: int, group: str, scope: str, *, http: httpx.Client | None = None) -> bytes:
    """POST one request and return the response bytes; retries transient errors, rejects non-JSON bodies."""
    owns = http is None
    session = http or http_client()
    try:
        for attempt in range(4):
            try:
                resp = session.post(URL, json=request_body(fiscal_year, group, scope), timeout=120)
            except httpx.TransportError:
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            if resp.status_code == 403 and attempt < 3:
                time.sleep(REFUSED_WAIT_SECONDS * (attempt + 1))
                continue
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                raise ValueError("USAspending returned an unexpected body (no results list)")
            return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        raise RuntimeError("unreachable")
    finally:
        if owns:
            session.close()
