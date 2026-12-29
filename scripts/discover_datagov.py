#!/usr/bin/env python3
"""Reusable discovery CLI for Data.gov Catalog API v4.

Data.gov retired its legacy CKAN API (catalog.data.gov/api/3/...) and now
serves dataset discovery from the OpenSearch-backed Catalog API v4 at:

    https://api.gsa.gov/technology/datagov/v4/search

This script lets operators and AI agents scan federal, state, and local open
data catalogs for new datasets that can join to OpenDiscourse warehouse keys
(FIPS, county, ZCTA/ZIP, tract, congressional district, BioGuide, EIN, UEI,
CIK, NAICS, TAS, OMB account, agency).

It uses only the Python standard library and reads free api.data.gov keys from
the environment in priority order:
    DATA_GOV_API_KEY -> GOVINFO_API_KEY -> CONGRESS_API_KEY -> FEC_API_KEY -> DEMO_KEY
Key values are never printed or written to reports.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

API_BASE_URL = "https://api.gsa.gov/technology/datagov/v4/search"
DEFAULT_DELAY_SECONDS = 1.2
DEFAULT_MAX_RETRIES = 3
MAX_RETRY_AFTER_SECONDS = 60.0
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})

KEY_ENV_ORDER = (
    "DATA_GOV_API_KEY",
    "GOVINFO_API_KEY",
    "CONGRESS_API_KEY",
    "FEC_API_KEY",
)

SCAN_PRESETS: dict[str, list[str]] = {
    "budget": [
        "public budget database OMB",
        "appropriations budget authority outlays",
        "congressional budget office spending",
        "state enacted budget appropriations",
    ],
    "spending": [
        "federal awards grants contracts recipient",
        "treasury account symbol TAS outlays",
        "community project funding earmarks",
        "GAO recommendations cost savings",
    ],
    "ethics": [
        "financial disclosure ethics lobbying",
        "foreign agents registration FARA",
        "inspectors general audit report",
    ],
    "environment": [
        "EPA toxic release inventory TRI",
        "safe drinking water SDWA violations",
        "greenhouse gas emissions facility",
    ],
    "education": [
        "NCES common core of data schools",
        "civil rights data collection schools",
    ],
    "housing": [
        "HMDA mortgage lending census tract",
        "HUD fair market rent housing vouchers",
    ],
    "health": [
        "CDC PLACES census tract health",
        "hospital quality CMS Medicare spending",
    ],
    "crime": [
        "FBI uniform crime reporting NIBRS",
        "bureau of justice statistics incarceration",
    ],
}

JOIN_KEY_PATTERNS: dict[str, re.Pattern[str]] = {
    "fips": re.compile(r"\bfips\b", re.IGNORECASE),
    "state": re.compile(r"\bstate\s*(code|fips|abbrev)?\b", re.IGNORECASE),
    "county": re.compile(r"\bcount(y|ies)\b", re.IGNORECASE),
    "zip_zcta": re.compile(r"\b(zip\s*code|zcta|postal\s*code)\b", re.IGNORECASE),
    "census_tract": re.compile(r"\b(census\s*tract|tract|block\s*group|geoid)\b", re.IGNORECASE),
    "congressional_district": re.compile(
        r"\b(congressional\s*district|cd\s*\d+|district\s*code)\b", re.IGNORECASE
    ),
    "bioguide": re.compile(r"\bbioguide\b", re.IGNORECASE),
    "uei_duns": re.compile(r"\b(uei|duns|sam\.gov|unique\s*entity)\b", re.IGNORECASE),
    "ein": re.compile(r"\b(ein|employer\s*identification|taxpayer\s*id|tin)\b", re.IGNORECASE),
    "cik": re.compile(r"\bcik\b", re.IGNORECASE),
    "naics": re.compile(r"\bnaics\b", re.IGNORECASE),
    "tas_account": re.compile(
        r"\b(treasury\s*account|tas|omb\s*account|budget\s*account|subfunction)\b", re.IGNORECASE
    ),
    "agency": re.compile(r"\b(agency\s*code|bureau\s*code|cgac|federal\s*agency)\b", re.IGNORECASE),
}

FORMAT_PRIORITY = ("csv", "json", "parquet", "xml", "zip", "xlsx", "geojson", "api", "pdf")


@dataclass(frozen=True)
class DiscoveredDataset:
    """Normalized summary of a Data.gov Catalog API v4 dataset record."""

    dataset_id: str
    title: str
    publisher: str
    source_url: str
    query: str
    modified: str
    formats: list[str]
    join_keys: list[str]
    description_snippet: str


def load_dotenv_keys(env_path: Path | None = None) -> dict[str, str]:
    """Read only ``KEY_ENV_ORDER`` entries from a local ``.env`` file (never prints values)."""
    target = env_path if env_path is not None else Path.cwd() / ".env"
    loaded: dict[str, str] = {}
    if not target.is_file():
        return loaded
    allowed = set(KEY_ENV_ORDER)
    for raw_line in target.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, _, value = line.partition("=")
        key = key.strip()
        if key not in allowed:
            continue
        value = value.strip().strip('"').strip("'")
        if value:
            loaded[key] = value
    return loaded


def resolve_api_key(
    env: dict[str, str] | None = None,
    *,
    env_path: Path | None = None,
) -> tuple[str, str]:
    """Return ``(api_key, source_name)`` without exposing the key value."""
    source_env = os.environ if env is None else env
    for name in KEY_ENV_ORDER:
        value = source_env.get(name, "").strip()
        if value:
            return value, name
    if env is None or env_path is not None:
        dotenv_values = load_dotenv_keys(env_path)
        for name in KEY_ENV_ORDER:
            value = dotenv_values.get(name, "").strip()
            if value:
                return value, f"{name} (.env)"
    return "DEMO_KEY", "DEMO_KEY"


def retry_after_seconds(value: str | None, *, now: datetime | None = None) -> float | None:
    """Parse ``Retry-After`` header (integer seconds or HTTP-date), capped."""
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.isdigit():
        return min(float(int(cleaned)), MAX_RETRY_AFTER_SECONDS)
    try:
        when = parsedate_to_datetime(cleaned)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    wait = (when - (now or datetime.now(UTC))).total_seconds()
    return min(max(wait, 0.0), MAX_RETRY_AFTER_SECONDS)


def build_search_url(query: str, *, per_page: int = 10, after: str | None = None) -> str:
    """Build a Data.gov Catalog API v4 search URL."""
    params: dict[str, str | int] = {"q": query, "per_page": per_page}
    if after:
        params["after"] = after
    return f"{API_BASE_URL}?{urllib.parse.urlencode(params)}"


def detect_join_keys(text: str) -> list[str]:
    """Detect likely OpenDiscourse join keys mentioned in dataset metadata."""
    return [name for name, pattern in JOIN_KEY_PATTERNS.items() if pattern.search(text)]


def detect_formats(record: dict[str, Any]) -> list[str]:
    """Extract normalized distribution formats from a v4 dataset record."""
    found: set[str] = set()
    distributions = record.get("distribution") or record.get("resources") or []
    if isinstance(distributions, list):
        for item in distributions:
            if not isinstance(item, dict):
                continue
            raw_fmt = str(
                item.get("format")
                or item.get("mediaType")
                or item.get("media_type")
                or ""
            ).lower()
            url = str(item.get("downloadURL") or item.get("accessURL") or item.get("url") or "").lower()
            combined = f"{raw_fmt} {url}"
            for fmt in FORMAT_PRIORITY:
                if fmt in combined:
                    found.add(fmt)
    return [fmt for fmt in FORMAT_PRIORITY if fmt in found]


def normalize_record(record: dict[str, Any], *, query: str) -> DiscoveredDataset:
    """Convert a raw Data.gov v4 API result item into a ``DiscoveredDataset``."""
    dataset_id = str(
        record.get("id")
        or record.get("identifier")
        or record.get("name")
        or record.get("slug")
        or ""
    )
    title = str(record.get("title") or "").strip()
    publisher_obj = record.get("publisher") or record.get("organization") or ""
    if isinstance(publisher_obj, dict):
        publisher = str(publisher_obj.get("name") or publisher_obj.get("title") or "").strip()
    else:
        publisher = str(publisher_obj).strip()

    description = str(record.get("description") or record.get("notes") or "").strip()
    description = re.sub(r"\s+", " ", description)
    snippet = description[:240] + ("..." if len(description) > 240 else "")

    source_url = str(record.get("landingPage") or record.get("landing_page") or record.get("url") or "").strip()
    if not source_url and dataset_id:
        source_url = dataset_id if dataset_id.startswith(("http://", "https://")) else f"https://catalog.data.gov/dataset/{dataset_id}"
    modified = str(record.get("modified") or record.get("metadata_modified") or "")

    metadata_blob = " ".join([title, publisher, description, " ".join(map(str, record.get("keyword") or []))])
    return DiscoveredDataset(
        dataset_id=dataset_id,
        title=title,
        publisher=publisher,
        source_url=source_url,
        query=query,
        modified=modified,
        formats=detect_formats(record),
        join_keys=detect_join_keys(metadata_blob),
        description_snippet=snippet,
    )


def fetch_page(
    query: str,
    *,
    api_key: str,
    per_page: int = 10,
    after: str | None = None,
    timeout: int = 30,
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_backoff: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Fetch one page from Data.gov Catalog API v4 with 429/5xx retry backoff."""
    url = build_search_url(query, per_page=per_page, after=after)
    req = urllib.request.Request(url, headers={"X-Api-Key": api_key, "Accept": "application/json"})
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:300]
            if exc.code in RETRYABLE_STATUS_CODES and attempt < max_retries:
                asked = retry_after_seconds(exc.headers.get("Retry-After") if exc.headers else None)
                wait = asked if asked is not None else min(base_backoff * (2**attempt), MAX_RETRY_AFTER_SECONDS)
                sleep(wait)
                last_exc = RuntimeError(f"Data.gov v4 HTTP {exc.code} for query {query!r}: {body}")
                continue
            raise RuntimeError(f"Data.gov v4 HTTP {exc.code} for query {query!r}: {body}") from exc
    assert last_exc is not None
    raise last_exc


def search_datasets(
    queries: list[str],
    *,
    api_key: str,
    per_page: int = 10,
    pages: int = 1,
    timeout: int = 30,
    delay_seconds: float = DEFAULT_DELAY_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
    sleep: Callable[[float], None] = time.sleep,
) -> list[DiscoveredDataset]:
    """Run one or more queries against Data.gov v4 with pacing and deduplicate."""
    seen: set[tuple[str, str]] = set()
    results: list[DiscoveredDataset] = []
    request_count = 0
    for query in queries:
        after: str | None = None
        for _ in range(pages):
            if request_count > 0 and delay_seconds > 0:
                sleep(delay_seconds)
            payload = fetch_page(
                query,
                api_key=api_key,
                per_page=per_page,
                after=after,
                timeout=timeout,
                max_retries=max_retries,
                sleep=sleep,
            )
            request_count += 1
            items = payload.get("results") or []
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                ds = normalize_record(raw, query=query)
                dedupe_key = (ds.title.lower(), ds.publisher.lower())
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                results.append(ds)
            next_after = payload.get("after")
            if not next_after or not items:
                break
            after = str(next_after)
    return sort_datasets_by_join_keys(results)


def sort_datasets_by_join_keys(datasets: list[DiscoveredDataset]) -> list[DiscoveredDataset]:
    """Rank datasets with more detected OpenDiscourse join keys first without filtering any out."""
    return sorted(
        datasets,
        key=lambda ds: (-len(ds.join_keys), -len(ds.formats), ds.title.lower()),
    )


def render_markdown(datasets: list[DiscoveredDataset], *, key_source: str, queries: list[str]) -> str:
    """Render discovered datasets as a Markdown table."""
    lines = [
        "# Data.gov Catalog API v4 Discovery Report",
        "",
        f"- **API endpoint:** `{API_BASE_URL}`",
        f"- **Key source:** `{key_source}`",
        f"- **Queries:** {', '.join(f'`{q}`' for q in queries)}",
        f"- **Unique datasets returned:** {len(datasets)}",
        "",
        "| Title | Publisher | Formats | Detected Join Keys | Query |",
        "|---|---|---|---|---|",
    ]
    for ds in datasets:
        title = ds.title.replace("|", "\\|")
        if ds.source_url:
            title = f"[{title}]({ds.source_url})"
        pub = ds.publisher.replace("|", "\\|") or "unknown"
        fmts = ", ".join(ds.formats) or "unspecified"
        keys = ", ".join(ds.join_keys) or "review metadata"
        q = ds.query.replace("|", "\\|")
        lines.append(f"| {title} | {pub} | {fmts} | {keys} | {q} |")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Search Data.gov Catalog API v4 for datasets linking to OpenDiscourse keys."
    )
    parser.add_argument("-q", "--query", action="append", default=[], help="Search query (repeatable).")
    parser.add_argument(
        "--scan",
        choices=[*sorted(SCAN_PRESETS), "all"],
        help="Run a preset multi-query domain scan.",
    )
    parser.add_argument("--per-page", type=int, default=10, help="Results per page (default: 10).")
    parser.add_argument("--pages", type=int, default=1, help="Pages to fetch per query (default: 1).")
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_DELAY_SECONDS,
        help=f"Seconds to pause between API requests (default: {DEFAULT_DELAY_SECONDS}).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=DEFAULT_MAX_RETRIES,
        help=f"Retries on HTTP 429/5xx respecting Retry-After (default: {DEFAULT_MAX_RETRIES}).",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown.")
    parser.add_argument("--out", type=Path, help="Optional file path to write the report.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    queries = list(args.query)
    if args.scan == "all":
        for preset_queries in SCAN_PRESETS.values():
            queries.extend(preset_queries)
    elif args.scan:
        queries.extend(SCAN_PRESETS[args.scan])

    if not queries:
        print("Provide at least one --query or --scan preset.", file=sys.stderr)
        return 2

    api_key, key_source = resolve_api_key()
    datasets = search_datasets(
        queries,
        api_key=api_key,
        per_page=args.per_page,
        pages=args.pages,
        delay_seconds=args.delay,
        max_retries=args.max_retries,
    )

    if args.json:
        output = json.dumps(
            {
                "endpoint": API_BASE_URL,
                "key_source": key_source,
                "queries": queries,
                "count": len(datasets),
                "datasets": [asdict(ds) for ds in datasets],
            },
            indent=2,
        ) + "\n"
    else:
        output = render_markdown(datasets, key_source=key_source, queries=queries)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output, encoding="utf-8")
        print(f"Wrote {len(datasets)} datasets to {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
