"""Download whole national file sets listed in ``inventory/census_files.yaml``.

A product is every file of one publication for one year. The publisher's folder is read first, and the
download is refused when any part of the country is missing: each ``expect`` pattern must match a file, and a
product published one file per state must list all fifty states and the District of Columbia.
Files are kept unchanged through the shared resumable downloader. Loading them is a separate step.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import yaml

from ..capacity import GiB, RemoteObject, storage_preview
from ..config import PROJECT_ROOT
from ..files import verify
from ..providers.census import DirectoryEntry, list_directory
from .bulk import ArtifactSpec, download_retrying
from .connector import BaseConnector, ConnectorContext

PRODUCTS_FILE = PROJECT_ROOT / "inventory" / "census_files.yaml"
FREE_SPACE_FLOOR = 300 * GiB
STATE_FIPS = frozenset(f"{n:02d}" for n in range(1, 57) if n not in (3, 7, 14, 43, 52))
STATE_POSTAL = frozenset({
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "dc", "fl", "ga", "hi", "id", "il", "in", "ia", "ks",
    "ky", "la", "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc",
    "nd", "oh", "ok", "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy",
})


class IncompleteCoverageError(ValueError):
    """The publisher's folder does not hold the whole country, or a listed part is gone."""


@dataclass(frozen=True)
class Product:
    """One publication: where its yearly files are and what a complete year must contain."""

    name: str
    dataset: str
    title: str
    years: tuple[int, ...]
    folders: tuple[dict[str, Any], ...]
    host: str = "https://www2.census.gov/"

    def folders_for(self, year: int) -> list[dict[str, Any]]:
        """Folder rules that apply to ``year``, with the year filled in."""
        chosen = [f for f in self.folders if f.get("from", 0) <= year <= f.get("to", 9999)]
        fill = {"year": year, "yy": f"{year % 100:02d}"}
        return [{**f, **{k: [p.format(**fill) for p in f.get(k, [])] for k in ("include", "expect")}, "path": f["path"].format(**fill)} for f in chosen]


def _years(value: Any) -> tuple[int, ...]:
    if isinstance(value, dict):
        skipped = set(value.get("except", []))
        return tuple(y for y in range(value["from"], value["to"] + 1, value.get("step", 1)) if y not in skipped)
    return tuple(value)


def products(path: Path = PRODUCTS_FILE) -> dict[str, Product]:
    """Every product in the catalog by name."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["products"]
    return {
        name: Product(name, item["dataset"], item["title"], _years(item["years"]), tuple(item["folders"]), item.get("host", Product.host))
        for name, item in raw.items()
    }


def require_whole_country(names: list[str], folder: dict[str, Any], label: str) -> None:
    """Stop unless ``names`` cover everything the folder rule promises."""
    missing = [p for p in folder["expect"] if not any(re.fullmatch(p, n) for n in names)]
    if missing:
        raise IncompleteCoverageError(f"{label}: no file matches {missing}")
    if pattern := folder.get("state_pattern"):
        found = {m.group(1).lower() for n in names if (m := re.search(pattern, n))}
        wanted = STATE_POSTAL if any(code.isalpha() for code in found) else STATE_FIPS
        if absent := sorted(wanted - found):
            raise IncompleteCoverageError(f"{label}: {len(absent)} states missing: {', '.join(absent)}")


def select_files(product: Product, year: int, listing: Callable[[str], list[DirectoryEntry]] = list_directory) -> list[DirectoryEntry]:
    """All files of ``product`` for ``year``, after the whole-country test."""
    chosen: dict[str, DirectoryEntry] = {}
    folders = product.folders_for(year)
    if year not in product.years or not folders:
        raise ValueError(f"{product.name} has no {year} release; published: {product.years[0]}-{product.years[-1]}")
    for folder in folders:
        found = [e for e in listing(product.host + folder["path"]) if any(re.fullmatch(p, unquote(e.name)) for p in folder["include"])]
        require_whole_country([unquote(e.name) for e in found], folder, f"{product.name} {year}")
        chosen.update({e.url: e for e in found})
    return sorted(chosen.values(), key=lambda e: e.url)


class CensusFilesConnector(BaseConnector):
    """Retain every file of one product and year; a rerun keeps finished files and resumes partial ones."""

    run_mode = "download"

    def __init__(
        self, product: Product, year: int, *, listing: Callable[[str], list[DirectoryEntry]] = list_directory,
        fetch: Callable[..., Path] = download_retrying, report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.source_id = product.dataset
        self.product, self.year = product, year
        self._listing, self._fetch = listing, fetch
        self._report = report or (lambda text: None)
        self.files: list[DirectoryEntry] = []

    def run_parameters(self) -> dict[str, Any]:
        return {"product": self.product.name, "year": self.year}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self.files = select_files(self.product, self.year, self._listing)
        ctx.artifact_urls = tuple(e.url for e in self.files)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(e.url, e.bytes, "official-index") for e in self.files],
            stage_multiplier=0.0, database_multiplier=0.0, reserve_bytes=FREE_SPACE_FLOOR,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        total = 0
        for number, entry in enumerate(self.files, start=1):
            name = unquote(entry.name)
            self._report(f"{self.product.title} {self.year}: file {number} of {len(self.files)}, {name}")
            path = self._fetch(
                ArtifactSpec(
                    self.source_id, f"{self.product.name}:{self.year}:{unquote(urlparse(entry.url).path)}", entry.url,
                    f"{self.product.name}/{self.year}/{name}", metadata={"product": self.product.name, "year": self.year},
                ),
                attempts=12, backoff_seconds=10,
            )
            verify(path)
            total += path.stat().st_size
        run.record_count = len(self.files)
        self.result = {"product": self.product.name, "year": self.year, "files": len(self.files), "bytes": total}
        return ctx
