"""HTTP-only client for the official USAspending.gov public API (Phase 7C).

Zero authentication is required. Searches are bounded to a single fiscal year
and a handful of top awards per group (contracts and grants), then each award's
detail endpoint supplies the place-of-performance Congressional district that
the search endpoint does not return.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from ..telemetry import instrument

BASE_URL = "https://api.usaspending.gov/api/v2"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"

# USAspending requires all award_type_codes in one search to belong to one group.
AWARD_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("contracts", ("A", "B", "C", "D")),
    ("grants", ("02", "03", "04", "05")),
)

SEARCH_FIELDS: tuple[str, ...] = (
    "Award ID",
    "Recipient Name",
    "Recipient UEI",
    "Award Amount",
    "Awarding Agency",
    "Awarding Agency Code",
    "Awarding Sub Agency",
    "Awarding Sub Agency Code",
    "Start Date",
    "End Date",
    "Description",
    "Place of Performance City Code",
    "Place of Performance State Code",
    "Place of Performance Country Code",
    "Place of Performance Zip5",
    "generated_internal_id",
)
DETAIL_WORKERS = 8
MAX_SEARCH_PAGE_LIMIT = 100


def fiscal_year_window(fiscal_year: int) -> tuple[str, str]:
    """Return the inclusive (start, end) dates for a U.S. federal fiscal year."""
    return f"{fiscal_year - 1}-10-01", f"{fiscal_year}-09-30"


class UsaspendingClient:
    """Thin HTTP adapter for ``api.usaspending.gov/api/v2``."""

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
        ))

    def search_url(self) -> str:
        return f"{self.base_url}/search/spending_by_award/"

    def award_url(self, generated_internal_id: str) -> str:
        return f"{self.base_url}/awards/{generated_internal_id}/"

    def estimate_bytes(self, limit: int) -> int:
        """Conservative byte estimate (~16 KiB per award incl. detail JSON)."""
        return max(1, limit) * 16 * 1024

    def _search_body(
        self,
        codes: tuple[str, ...],
        start_date: str,
        end_date: str,
        limit: int,
        page: int = 1,
    ) -> dict[str, Any]:
        return {
            "filters": {
                "award_type_codes": list(codes),
                "time_period": [{"start_date": start_date, "end_date": end_date}],
            },
            "fields": list(SEARCH_FIELDS),
            "page": page,
            "limit": min(limit, MAX_SEARCH_PAGE_LIMIT),
            "sort": "Award Amount",
            "order": "desc",
        }

    def _fetch_detail(self, generated_internal_id: str) -> tuple[dict[str, Any] | None, str | None]:
        url = self.award_url(generated_internal_id)
        try:
            resp = self._client.get(url)
            resp.raise_for_status()
            return resp.json(), None
        except (httpx.HTTPError, ValueError) as exc:
            return None, str(exc)

    def fetch_awards(self, *, fiscal_year: int, limit: int = 200) -> tuple[str, bytes]:
        """Fetch a bounded, lossless bundle of contracts and grants for ``fiscal_year``."""
        start_date, end_date = fiscal_year_window(fiscal_year)
        groups = list(AWARD_GROUPS)
        allocations = {name: limit // len(groups) for name, _ in groups}
        for idx in range(limit % len(groups)):
            allocations[groups[idx][0]] += 1

        queries: dict[str, dict[str, Any]] = {}
        search_rows: list[tuple[str, dict[str, Any]]] = []
        for group_name, codes in groups:
            group_limit = allocations[group_name]
            if group_limit <= 0:
                continue
            group_results: list[dict[str, Any]] = []
            page = 1
            first_body: dict[str, Any] | None = None
            last_meta: Any = None
            last_messages: list[Any] = []
            while len(group_results) < group_limit:
                remaining = group_limit - len(group_results)
                page_limit = min(remaining, MAX_SEARCH_PAGE_LIMIT)
                body = self._search_body(codes, start_date, end_date, page_limit, page=page)
                if first_body is None:
                    first_body = body
                resp = self._client.post(self.search_url(), json=body)
                resp.raise_for_status()
                payload = resp.json()
                results = payload.get("results") or []
                last_meta = payload.get("page_metadata")
                last_messages = payload.get("messages") or []
                if not results:
                    break
                for row in results:
                    if isinstance(row, dict):
                        group_results.append(row)
                has_next = isinstance(last_meta, dict) and bool(last_meta.get("hasNext"))
                if len(results) < page_limit or not has_next:
                    break
                page += 1
            trimmed = group_results[:group_limit]
            queries[group_name] = {
                "url": self.search_url(),
                "request": first_body,
                "pages_fetched": page,
                "page_metadata": last_meta,
                "messages": last_messages,
                "result_count": len(trimmed),
            }
            for row in trimmed:
                search_rows.append((group_name, row))

        generated_ids = [
            str(row.get("generated_internal_id") or "").strip() for _, row in search_rows
        ]
        with ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as pool:
            details = list(
                pool.map(
                    lambda gid: self._fetch_detail(gid) if gid else (None, "missing generated_internal_id"),
                    generated_ids,
                )
            )

        awards: list[dict[str, Any]] = []
        for (group_name, row), (detail, error) in zip(search_rows, details, strict=True):
            gid = str(row.get("generated_internal_id") or "").strip()
            entry: dict[str, Any] = {
                "award_group": group_name,
                "search": row,
                "detail_url": self.award_url(gid) if gid else None,
                "detail": detail,
            }
            if error is not None:
                entry["detail_error"] = error
            awards.append(entry)

        bundle = {
            "source": "usaspending.awards",
            "fiscal_year": fiscal_year,
            "time_period": {"start_date": start_date, "end_date": end_date},
            "queries": queries,
            "awards": awards,
        }
        return self.search_url(), json.dumps(bundle, sort_keys=True).encode("utf-8")

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
