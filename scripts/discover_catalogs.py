#!/usr/bin/env python3
"""Scan official structured metadata catalogs (Census, FRED, BEA) and diff against sources.yaml.

Complements ``scripts/discover_datagov.py`` (free-text search across Data.gov v4)
by inspecting the publishers' own structured dataset registries:

- Census Data API catalog: https://api.census.gov/data.json (no key required)
- FRED releases list:      https://api.stlouisfed.org/fred/releases (FRED_API_KEY)
- BEA dataset list:        https://apps.bea.gov/api/data/?method=GetDatasetList (BEA_API_KEY)

Uses only the Python standard library (+ PyYAML if installed for ``sources.yaml``
diffing, with a lightweight fallback). API key values are never printed or written.
"""

from __future__ import annotations

import argparse
import importlib.util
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
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCES_YAML = REPO_ROOT / "inventory" / "sources.yaml"
DEFAULT_DELAY_SECONDS = 1.2
DEFAULT_MAX_RETRIES = 3
MAX_RETRY_AFTER_SECONDS = 60.0
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})

CENSUS_CATALOG_URL = "https://api.census.gov/data.json"
FRED_RELEASES_URL = "https://api.stlouisfed.org/fred/releases"
BEA_DATASETS_URL = "https://apps.bea.gov/api/data/"

_DATAGOV_MOD = None


def _load_datagov_helpers():
    global _DATAGOV_MOD
    if _DATAGOV_MOD is None:
        path = Path(__file__).resolve().parent / "discover_datagov.py"
        spec = importlib.util.spec_from_file_location("discover_datagov_shared", path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _DATAGOV_MOD = mod
    return _DATAGOV_MOD


@dataclass(frozen=True)
class CatalogEntry:
    """Normalized summary of one series/dataset/release from a publisher catalog."""

    provider: str
    catalog_id: str
    title: str
    min_year: int | None
    max_year: int | None
    vintage_count: int
    status: str  # "tracked" or "candidate"
    matched_dataset_id: str | None = None
    notes: str = ""


def load_dotenv_key(key_name: str, env_path: Path | None = None) -> tuple[str | None, str]:
    """Read one API key from env or ``.env`` without printing its value."""
    val = os.environ.get(key_name, "").strip()
    if val:
        return val, key_name
    target = env_path if env_path is not None else REPO_ROOT / ".env"
    if target.is_file():
        for raw_line in target.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            name, raw_val = line.split("=", 1)
            if name.strip() == key_name:
                cleaned = raw_val.strip().strip('"').strip("'")
                if cleaned:
                    return cleaned, f"{key_name} (.env)"
    return None, "unset"


def fetch_json(
    url: str,
    *,
    timeout: int = 45,
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_backoff: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Fetch JSON with polite 429/5xx retry backoff honoring ``Retry-After``."""
    helpers = _load_datagov_helpers()
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "OpenDiscourse-Discovery/1.0"},
    )
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:240]
            if exc.code in RETRYABLE_STATUS_CODES and attempt < max_retries:
                asked = helpers.retry_after_seconds(
                    exc.headers.get("Retry-After") if exc.headers else None
                )
                wait = (
                    asked
                    if asked is not None
                    else min(base_backoff * (2**attempt), MAX_RETRY_AFTER_SECONDS)
                )
                sleep(wait)
                last_exc = RuntimeError(f"HTTP {exc.code} for {url}: {body}")
                continue
            raise RuntimeError(f"HTTP {exc.code} for {url}: {body}") from exc
    assert last_exc is not None
    raise last_exc


def load_tracked_datasets(sources_yaml: Path = DEFAULT_SOURCES_YAML) -> dict[str, list[str]]:
    """Return ``{provider_id: [dataset_id, ...]}`` from ``inventory/sources.yaml``."""
    if not sources_yaml.is_file():
        return {}
    import yaml

    data = yaml.safe_load(sources_yaml.read_text(encoding="utf-8")) or {}
    out: dict[str, list[str]] = {}
    for provider in data.get("providers") or []:
        pid = str(provider.get("id") or "").strip().lower()
        if not pid:
            continue
        out.setdefault(pid, []).extend(
            str(ds.get("id") or "").strip() for ds in (provider.get("datasets") or []) if ds.get("id")
        )
    return out


_CENSUS_MATCH_RULES: tuple[tuple[str, str], ...] = (
    ("acs/acs1", "census.acs_1"),
    ("acs/acs5", "census.acs_5"),
    ("dec/", "census.decennial"),
    ("pep/", "census.population_estimates"),
    ("timeseries/poverty/saipe", "census.saipe"),
    ("timeseries/healthins/sahie", "census.sahie"),
    ("timeseries/eits/", "census.economic_indicators"),
    ("timeseries/bps", "census.building_permits"),
    ("cps/voting", "census.cps_voting"),
    ("cbp", "census.business_patterns"),
    ("zbp", "census.business_patterns"),
    ("govs", "census.government_finance"),
)


def _match_census(catalog_id: str, tracked: set[str]) -> str | None:
    low = catalog_id.lower()
    for prefix, dataset_id in _CENSUS_MATCH_RULES:
        if low.startswith(prefix) and dataset_id in tracked:
            return dataset_id
    return None


def _safe_year(value: Any) -> int | None:
    if value is None:
        return None
    m = re.match(r"^(\d{4})", str(value).strip())
    return int(m.group(1)) if m else None


def normalize_census_catalog(payload: dict[str, Any], tracked_ids: list[str]) -> list[CatalogEntry]:
    """Group Census ``data.json`` entries by ``c_dataset`` series path."""
    tracked_set = set(tracked_ids)
    groups: dict[str, dict[str, Any]] = {}
    for item in payload.get("dataset") or []:
        if not isinstance(item, dict):
            continue
        parts = item.get("c_dataset") or []
        if not isinstance(parts, list) or not parts:
            continue
        cid = "/".join(str(p).strip() for p in parts if str(p).strip())
        if not cid:
            continue
        title = str(item.get("title") or cid).strip()
        year = _safe_year(item.get("c_vintage"))
        grp = groups.setdefault(
            cid,
            {"title": title, "years": [], "count": 0},
        )
        grp["count"] += 1
        if year is not None:
            grp["years"].append(year)

    entries: list[CatalogEntry] = []
    for cid, grp in sorted(groups.items()):
        years = grp["years"]
        matched = _match_census(cid, tracked_set)
        entries.append(
            CatalogEntry(
                provider="census",
                catalog_id=cid,
                title=grp["title"],
                min_year=min(years) if years else None,
                max_year=max(years) if years else None,
                vintage_count=grp["count"],
                status="tracked" if matched else "candidate",
                matched_dataset_id=matched,
            )
        )
    return entries


def normalize_fred_releases(payload: dict[str, Any], tracked_ids: list[str]) -> list[CatalogEntry]:
    """Normalize FRED ``/fred/releases`` JSON into ``CatalogEntry`` records."""
    has_fred = "fred.series" in set(tracked_ids)
    entries: list[CatalogEntry] = []
    for rel in payload.get("releases") or []:
        if not isinstance(rel, dict):
            continue
        rid = str(rel.get("id") or "").strip()
        name = str(rel.get("name") or "").strip()
        if not rid or not name:
            continue
        entries.append(
            CatalogEntry(
                provider="fred",
                catalog_id=rid,
                title=name,
                min_year=None,
                max_year=None,
                vintage_count=1,
                status="tracked" if has_fred else "candidate",
                matched_dataset_id="fred.series" if has_fred else None,
                notes=str(rel.get("link") or "").strip(),
            )
        )
    return sorted(entries, key=lambda e: int(e.catalog_id) if e.catalog_id.isdigit() else 999999)


def normalize_bea_datasets(payload: dict[str, Any], tracked_ids: list[str]) -> list[CatalogEntry]:
    """Normalize BEA ``GetDatasetList`` JSON into ``CatalogEntry`` records."""
    tracked_set = set(tracked_ids)
    results = ((payload.get("BEAAPI") or {}).get("Results") or {}).get("Dataset") or []
    entries: list[CatalogEntry] = []
    for ds in results:
        if not isinstance(ds, dict):
            continue
        name = str(ds.get("DatasetName") or "").strip()
        desc = str(ds.get("DatasetDescription") or name).strip()
        if not name:
            continue
        low = name.lower()
        matched: str | None = None
        if "regional" in low and "bea.regional" in tracked_set:
            matched = "bea.regional"
        elif low in {"nipa", "nipaunderlyingdetail", "fixedassets", "gdpbyindustry"} and "bea.national" in tracked_set:
            matched = "bea.national"
        entries.append(
            CatalogEntry(
                provider="bea",
                catalog_id=name,
                title=desc,
                min_year=None,
                max_year=None,
                vintage_count=1,
                status="tracked" if matched else "candidate",
                matched_dataset_id=matched,
            )
        )
    return sorted(entries, key=lambda e: e.catalog_id.lower())


def scan_catalogs(
    providers: list[str],
    *,
    sources_yaml: Path = DEFAULT_SOURCES_YAML,
    delay_seconds: float = DEFAULT_DELAY_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[list[CatalogEntry], list[str]]:
    """Fetch selected catalogs and return ``(entries, skipped_notes)``."""
    tracked = load_tracked_datasets(sources_yaml)
    entries: list[CatalogEntry] = []
    skipped: list[str] = []
    fetched_any = False

    for provider in providers:
        if fetched_any and delay_seconds > 0:
            sleep(delay_seconds)
        if provider == "census":
            payload = fetch_json(CENSUS_CATALOG_URL, max_retries=max_retries, sleep=sleep)
            entries.extend(normalize_census_catalog(payload, tracked.get("census", [])))
            fetched_any = True
        elif provider == "fred":
            key, source = load_dotenv_key("FRED_API_KEY")
            if not key:
                skipped.append("fred: skipped (FRED_API_KEY unset)")
                continue
            url = f"{FRED_RELEASES_URL}?{urllib.parse.urlencode({'api_key': key, 'file_type': 'json'})}"
            payload = fetch_json(url, max_retries=max_retries, sleep=sleep)
            entries.extend(normalize_fred_releases(payload, tracked.get("fred", [])))
            skipped.append(f"fred: fetched via {source}")
            fetched_any = True
        elif provider == "bea":
            key, source = load_dotenv_key("BEA_API_KEY")
            if not key:
                skipped.append("bea: skipped (BEA_API_KEY unset)")
                continue
            url = f"{BEA_DATASETS_URL}?{urllib.parse.urlencode({'UserID': key, 'method': 'GetDatasetList', 'ResultFormat': 'JSON'})}"
            payload = fetch_json(url, max_retries=max_retries, sleep=sleep)
            entries.extend(normalize_bea_datasets(payload, tracked.get("bea", [])))
            skipped.append(f"bea: fetched via {source}")
            fetched_any = True
    return entries, skipped


def render_markdown(entries: list[CatalogEntry], *, notes: list[str]) -> str:
    """Render catalog entries as a concise Markdown summary."""
    tracked_count = sum(1 for e in entries if e.status == "tracked")
    candidate_count = sum(1 for e in entries if e.status == "candidate")
    lines = [
        "# Structured Government Catalog Scan",
        "",
        f"- **Total series/datasets discovered:** {len(entries)}",
        f"- **Tracked in `inventory/sources.yaml`:** {tracked_count}",
        f"- **Candidates (not matched by heuristic):** {candidate_count}",
    ]
    for note in notes:
        lines.append(f"- **Note:** {note}")
    lines.extend(
        [
            "",
            "| Provider | Catalog ID | Title | Years | Vintages | Status | Matched Dataset |",
            "|---|---|---|---|---:|---|---|",
        ]
    )
    for e in sorted(entries, key=lambda x: (x.status != "candidate", x.provider, x.catalog_id)):
        years = (
            f"{e.min_year}–{e.max_year}"
            if e.min_year and e.max_year and e.min_year != e.max_year
            else (str(e.min_year) if e.min_year else "—")
        )
        title = e.title.replace("|", "\\|")
        lines.append(
            f"| {e.provider} | `{e.catalog_id}` | {title} | {years} | {e.vintage_count} | {e.status} | {e.matched_dataset_id or '—'} |"
        )
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scan Census, FRED, and BEA structured metadata catalogs against inventory/sources.yaml."
    )
    parser.add_argument(
        "--provider",
        choices=["all", "census", "fred", "bea"],
        default="all",
        help="Catalog provider to scan (default: all).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_DELAY_SECONDS,
        help=f"Seconds to pause between provider catalog requests (default: {DEFAULT_DELAY_SECONDS}).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=DEFAULT_MAX_RETRIES,
        help=f"Retries on HTTP 429/5xx respecting Retry-After (default: {DEFAULT_MAX_RETRIES}).",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of Markdown.")
    parser.add_argument("--out", type=Path, help="Optional output file path.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    providers = ["census", "fred", "bea"] if args.provider == "all" else [args.provider]
    entries, notes = scan_catalogs(
        providers,
        delay_seconds=args.delay,
        max_retries=args.max_retries,
    )
    if args.json:
        output = json.dumps(
            {
                "count": len(entries),
                "notes": notes,
                "entries": [asdict(e) for e in entries],
            },
            indent=2,
        ) + "\n"
    else:
        output = render_markdown(entries, notes=notes)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output, encoding="utf-8")
        print(f"Wrote {len(entries)} catalog entries to {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
