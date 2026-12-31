#!/usr/bin/env python3
"""Search the dataset lists that federal publishers put online, on this machine.

A federal agency lists its public datasets in one file, usually ``data.json``
(the DCAT-US format). ``fetch`` saves those lists, ``search`` looks through every
title, description and keyword in them, and ``show`` prints one record in full.

``scripts/discover_datagov.py`` asks Data.gov's search service instead: it needs a
key and returns ten records at a time. Use this one to read whole lists.

    python3 scripts/search_catalogs.py fetch
    python3 scripts/search_catalogs.py search medicaid enrollment --key state
    python3 scripts/search_catalogs.py show cms.medicaid "New Adult Group"

A match is a lead. Size, years, keys and licence are confirmed at the publisher
and written in a charter before a source is loaded. Standard library only.
"""

from __future__ import annotations

import argparse
import gzip
import http.client
import importlib.util
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

CATALOGS: dict[str, str] = {
    "census": "https://api.census.gov/data.json",
    "cms": "https://data.cms.gov/data.json",
    "cms.medicaid": "https://data.medicaid.gov/data.json",
    "cdc": "https://data.cdc.gov/data.json",
    "cfpb": "https://www.consumerfinance.gov/data.json",
    "dol": "https://www.dol.gov/data.json",
    "dot": "https://data.transportation.gov/data.json",
    "eac": "https://www.eac.gov/data.json",
    "ed": "https://data.ed.gov/data.json",
    "energy": "https://www.energy.gov/data.json",
    "epa": "https://pasteur.epa.gov/metadata.json",
    "epa.geo": "https://edg.epa.gov/data.json",
    "fcc": "https://opendata.fcc.gov/data.json",
    "fema": "https://www.fema.gov/api/open/v1/OpenFemaDataSets?$format=json&$top=1000",
    "ftc": "https://www.ftc.gov/data.json",
    "gsa": "https://www.gsa.gov/data.json",
    "hhs": "https://healthdata.gov/data.json",
    "hud.gis": "https://hudgis-hud.opendata.arcgis.com/api/feed/dcat-us/1.1.json",
    "justice": "https://www.justice.gov/data.json",
    "nasa": "https://data.nasa.gov/data.json",
    "nrc": "https://www.nrc.gov/data.json",
    "nsf": "https://www.nsf.gov/data.json",
    "opm": "https://www.opm.gov/data.json",
    "sba": "https://data.sba.gov/data.json",
    "sec": "https://www.sec.gov/data.json",
    "ssa": "https://www.ssa.gov/data.json",
    "usda": "https://www.usda.gov/data.json",
    "va": "https://www.data.va.gov/data.json",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; dataset-catalog-reader)",
    "Accept": "application/json, */*",
    "Accept-Encoding": "gzip",
}
MAX_AGE_DAYS = 7


def _datagov() -> Any:
    """Load the sibling scanner, which owns the join-key and file-format rules."""
    name = "discover_datagov"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def default_cache() -> Path:
    """Return the folder the lists are kept in: a cache, not retained evidence."""
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "opendiscourse" / "catalogs"


def records(payload: Any) -> list[dict[str, Any]]:
    """Return the dataset records of a publisher's list, or raise ``ValueError``."""
    found = payload
    if isinstance(payload, dict):
        found = payload.get("dataset") or payload.get("OpenFemaDataSets")
    if not isinstance(found, list) or not found:
        raise ValueError("the file holds no list of datasets")
    return [item for item in found if isinstance(item, dict)]


def _text(value: Any) -> str:
    """Return a readable string for a value publishers write in several shapes."""
    if isinstance(value, dict):
        value = value.get("name") or value.get("title") or ""
    if isinstance(value, list):
        value = ", ".join(_text(item) for item in value)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(value or ""))).strip()


def normalize(record: dict[str, Any], catalog: str) -> dict[str, Any]:
    """Reduce one publisher record to the fields a search needs."""
    datagov = _datagov()
    title = _text(record.get("title") or record.get("name"))
    if record.get("c_vintage") and str(record["c_vintage"]) not in title:
        title = f"{title} ({record['c_vintage']})"
    description, keywords = _text(record.get("description")), _text(record.get("keyword"))
    files = [
        url
        for item in record.get("distribution") or []
        if isinstance(item, dict) and (url := item.get("downloadURL") or item.get("accessURL"))
    ]
    return {
        "catalog": catalog,
        "title": title,
        "publisher": _text(record.get("publisher")),
        "description": description,
        "keywords": keywords,
        "modified": _text(record.get("modified"))[:10],
        "years": _text(record.get("temporal")),
        "licence": _text(record.get("license")),
        "access": _text(record.get("accessLevel")),
        "page": _text(record.get("landingPage") or record.get("identifier")),
        "files": files,
        "formats": datagov.detect_formats(record),
        "keys": datagov.detect_join_keys(f"{title} {description} {keywords}"),
    }


def fetch_one(name: str, url: str, cache: Path, *, timeout: int = 90, attempts: int = 2) -> str:
    """Save one publisher's list and return a line that says what happened.

    The old copy stays in place unless the new one was read in full.
    """
    problem = ""
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
            if body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
            count = len(records(json.loads(body.decode("utf-8-sig"))))
        except urllib.error.HTTPError as error:
            problem = f"the publisher answered {error.code}"
            if error.code < 500:
                break
        except (OSError, EOFError, ValueError, http.client.HTTPException) as error:
            problem = str(error)
        else:
            # A name of its own, so that two runs at once cannot mix their files.
            with tempfile.NamedTemporaryFile(dir=cache, suffix=".part", delete=False) as part:
                part.write(body)
            Path(part.name).replace(cache / f"{name}.json")
            return f"{name}: {count:,} datasets"
        if attempt + 1 < attempts:
            time.sleep(2)
    kept = " (the copy saved earlier is kept)" if (cache / f"{name}.json").exists() else ""
    return f"{name}: FAILED, {problem}{kept}"


def fetch(names: list[str], cache: Path, *, max_age_days: float = MAX_AGE_DAYS) -> bool:
    """Save the named lists, one request to each publisher. Return whether all worked."""
    cache.mkdir(parents=True, exist_ok=True)
    limit = time.time() - max_age_days * 86400
    due = []
    for name in dict.fromkeys(names):
        saved = cache / f"{name}.json"
        if saved.exists() and saved.stat().st_mtime > limit:
            print(f"{name}: saved less than {max_age_days:g} days ago, not asked again")
        else:
            due.append(name)
    with ThreadPoolExecutor(max_workers=6) as pool:
        lines = list(pool.map(lambda name: fetch_one(name, CATALOGS[name], cache), due))
    print("\n".join(sorted(lines)))
    return not any(": FAILED" in line for line in lines)


def load(names: list[str], cache: Path) -> tuple[list[tuple[str, dict[str, Any]]], list[str]]:
    """Return every saved record with its list's name, and the lists that are not saved."""
    found, missing = [], []
    for name in names:
        path = cache / f"{name}.json"
        if not path.exists():
            missing.append(name)
            continue
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        found += [(name, record) for record in records(payload)]
    return found, missing


def search(
    saved: list[tuple[str, dict[str, Any]]],
    words: list[str],
    *,
    keys: list[str] | None = None,
    since: str = "",
) -> list[dict[str, Any]]:
    """Return the records that hold every word, best first.

    A word matches at the start of a word, so ``enroll`` finds ``enrollment``.
    Words in the title count more than words in the description; then come the
    records that mention more of the keys this project joins on.
    """
    patterns = [re.compile(rf"\b{re.escape(word)}", re.IGNORECASE) for word in words]
    ranked = []
    seen = set()
    for catalog, record in saved:
        # Reading a record in full is slow, so first drop those that cannot match.
        rough = " ".join(str(record.get(field) or "") for field in ("title", "name", "keyword", "description", "c_vintage"))
        if not all(pattern.search(rough) for pattern in patterns):
            continue
        entry = normalize(record, catalog)
        body = f"{entry['title']} {entry['keywords']} {entry['description']}"
        if not all(pattern.search(body) for pattern in patterns):
            continue
        if not set(keys or []) <= set(entry["keys"]) or entry["modified"] < since:
            continue
        identity = (entry["title"].lower(), tuple(entry["files"]) or entry["page"])
        if identity in seen:
            continue
        seen.add(identity)
        in_title = sum(bool(pattern.search(entry["title"])) for pattern in patterns)
        ranked.append(((-in_title, -len(entry["keys"]), entry["title"].lower()), entry))
    return [entry for _, entry in sorted(ranked, key=lambda pair: pair[0])]


def main(argv: list[str] | None = None) -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--cache", type=Path, default=default_cache(), help="Folder of saved lists.")
    commands = parser.add_subparsers(dest="command", required=True)

    get = commands.add_parser("fetch", help="Save the publishers' lists.")
    get.add_argument("--max-age-days", type=float, default=MAX_AGE_DAYS)
    get.add_argument("--catalog", action="append", choices=sorted(CATALOGS))

    find = commands.add_parser("search", help="List the datasets that hold every word given.")
    find.add_argument("words", nargs="+")
    find.add_argument("--catalog", action="append", choices=sorted(CATALOGS))
    find.add_argument("--key", action="append", choices=sorted(_datagov().JOIN_KEY_PATTERNS))
    find.add_argument("--since", default="", help="Only records changed on or after YYYY-MM-DD.")
    find.add_argument("--limit", type=int, default=25)
    find.add_argument("--json", action="store_true")

    one = commands.add_parser("show", help="Print the publisher's own records whose title holds a phrase.")
    one.add_argument("catalog", choices=sorted(CATALOGS))
    one.add_argument("title")

    stats = commands.add_parser("stats", help="Count the saved records of each publisher.")
    stats.set_defaults(catalog=None)

    args = parser.parse_args(argv)
    if args.command == "fetch":
        names = args.catalog or list(CATALOGS)
        return 0 if fetch(names, args.cache, max_age_days=args.max_age_days) else 1

    chosen = [args.catalog] if isinstance(args.catalog, str) else args.catalog or list(CATALOGS)
    entries, missing = load(chosen, args.cache)
    if missing:
        print(f"Not searched, because not saved: {', '.join(missing)}. Run `fetch`.", file=sys.stderr)
    if not entries:
        return 1

    if args.command == "stats":
        for name, count in Counter(name for name, _ in entries).most_common():
            print(f"{count:>7,}  {name}")
        print(f"{len(entries):>7,}  all")
        return 0
    if args.command == "show":
        matches = [
            record
            for name, record in entries
            if args.title.lower() in normalize(record, name)["title"].lower()
        ]
        print(json.dumps(matches, indent=2))
        return 0 if matches else 1

    matches = search(entries, args.words, keys=args.key, since=args.since)
    if args.json:
        print(json.dumps(matches[: args.limit], indent=2))
        return 0
    for entry in matches[: args.limit]:
        print(f"{entry['catalog']} | {entry['title']}")
        print(f"    changed {entry['modified'] or 'unknown'} | {', '.join(entry['formats']) or 'format not stated'}"
              f" | keys: {', '.join(entry['keys']) or 'none mentioned'}")
        print(f"    {(entry['files'] or [entry['page']])[0]}")
    print(f"{min(args.limit, len(matches))} of {len(matches):,} matches in {len(entries):,} datasets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
