"""Download whole national file sets listed in ``inventory/census_files.yaml``.

A product is every file of one publication for one year. The publisher's folder is read first, and the
download is refused when any part of the country is missing: each ``expect`` pattern must match a file, and a
product published one file per state must list all fifty states and the District of Columbia.
Files are kept unchanged through the shared resumable downloader. Loading them is a separate step.
"""

from __future__ import annotations

import re
import shutil
import tarfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import unquote, urlparse

import yaml

from ..capacity import RemoteObject, storage_preview
from ..config import PROJECT_ROOT
from ..files import verify
from ..providers.census import (
    DirectoryEntry,
    catalog_entries,
    list_directory,
    list_folders,
    remote_entry,
)
from .bulk import ArtifactSpec, download_retrying, refused, register_local
from .connector import BaseConnector, ConnectorContext

PRODUCTS_FILE = PROJECT_ROOT / "inventory" / "census_files.yaml"
STATE_FIPS = frozenset(f"{n:02d}" for n in range(1, 57) if n not in (3, 7, 14, 43, 52))
STATE_POSTAL = frozenset({
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "dc", "fl", "ga", "hi", "id", "il", "in", "ia", "ks",
    "ky", "la", "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc",
    "nd", "oh", "ok", "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy",
})


#: After this many refused files, one after another, the site is refusing us and not a file.
REFUSED_IN_A_ROW = 5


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
    pause: float = 0  # seconds to wait after each downloaded file

    @staticmethod
    def _fill(pattern: Any, year: int) -> Any:
        """Put the year into a pattern without touching regular-expression counts such as ``{2}``."""
        return pattern and pattern.replace("{year}", str(year)).replace("{yy}", f"{year % 100:02d}")

    def folders_for(self, year: int) -> list[dict[str, Any]]:
        """Folder rules that apply to ``year``, with the year filled in."""
        chosen = [f for f in self.folders if f.get("from", 0) <= year <= f.get("to", 9999) and year not in f.get("except", [])]
        fill = {"year": year, "yy": f"{year % 100:02d}", "before": year - 1, "bb": f"{(year - 1) % 100:02d}"}
        return [{**f, **{k: [self._fill(p, year) for p in f.get(k, [])] for k in ("include", "expect")}, "path": f.get("path", "").format(**fill), "state_pattern": self._fill(f.get("state_pattern"), year), "files": [_named(u, fill) for u in f.get("files", [])]} for f in chosen]


def _named(file: str | dict[str, str], fill: dict[str, Any]) -> str | dict[str, str]:
    """A listed file with the year filled in: its path, or a path that names no file with the name to keep it under."""
    return file.format(**fill) if isinstance(file, str) else {key: value.format(**fill) for key, value in file.items()}


def _file_name(file: str | dict[str, str]) -> str:
    return unquote(file.rsplit("/", 1)[-1]) if isinstance(file, str) else file["name"]


def _years(value: Any) -> tuple[int, ...]:
    if isinstance(value, dict):
        skipped = set(value.get("except", []))
        return tuple(y for y in range(value["from"], value["to"] + 1, value.get("step", 1)) if y not in skipped)
    return tuple(value)


def products(path: Path = PRODUCTS_FILE) -> dict[str, Product]:
    """Every product in the catalog by name."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["products"]
    return {
        name: Product(name, item["dataset"], item["title"], _years(item["years"]), tuple(item["folders"]), item.get("host", Product.host), item.get("pause", 0))
        for name, item in raw.items()
    }


def require_whole_country(names: list[str], folder: dict[str, Any], label: str) -> None:
    """Stop unless ``names`` cover everything the folder rule promises."""
    if absent := [name for name in map(_file_name, folder.get("files", [])) if name not in names]:
        raise IncompleteCoverageError(f"{label}: files missing: {', '.join(absent)}")
    missing = [p for p in folder["expect"] if not any(re.fullmatch(p, n) for n in names)]
    if missing:
        raise IncompleteCoverageError(f"{label}: no file matches {missing}")
    if pattern := folder.get("state_pattern"):
        found = {m.group(1).lower() for n in names if (m := re.search(pattern, n))}
        wanted = STATE_POSTAL if any(code.isalpha() for code in found) else STATE_FIPS
        if absent := sorted(wanted - found):
            raise IncompleteCoverageError(f"{label}: {len(absent)} states missing: {', '.join(absent)}")


def _entries_in(
    folder: dict[str, Any],
    host: str,
    listing: Callable[[str], list[DirectoryEntry]],
    folders: Callable[[str], list[str]],
    *,
    pause: float = 0,
    sleep: Callable[[float], None] = time.sleep,
) -> list[DirectoryEntry]:
    """Everything one folder rule points at: named files, entries of a data catalog, a folder, or one folder per state."""
    if folder["files"]:
        named: list[DirectoryEntry] = []
        for index, file in enumerate(folder["files"]):
            if index > 0 and pause > 0:
                sleep(pause)
            named.append(remote_entry(host + file) if isinstance(file, str) else remote_entry(host + file["path"], file["name"]))
        return named
    if folder.get("catalog"):
        return catalog_entries(host + folder["path"], folder["catalog"])
    if not folder.get("each_subfolder"):
        return listing(host + folder["path"])
    places = folders(host + folder["path"])
    entries: list[DirectoryEntry] = []
    for index, place in enumerate(places):
        if index > 0 and pause > 0:
            sleep(pause)
        entries.extend(listing(place))
    return entries


def select_files(
    product: Product, year: int, listing: Callable[[str], list[DirectoryEntry]] = list_directory,
    folders_in: Callable[[str], list[str]] = list_folders,
    *,
    sleep: Callable[[float], None] = time.sleep,
) -> list[DirectoryEntry]:
    """All files of ``product`` for ``year``, after the whole-country test."""
    chosen: dict[str, DirectoryEntry] = {}
    folders = product.folders_for(year)
    if year not in product.years or not folders:
        raise ValueError(f"{product.name} has no {year} release; published: {product.years[0]}-{product.years[-1]}")
    for folder in folders:
        found = _entries_in(folder, product.host, listing, folders_in, pause=product.pause, sleep=sleep)
        if folder["include"]:
            found = [e for e in found if any(re.fullmatch(p, unquote(e.name)) for p in folder["include"])]
        require_whole_country([unquote(e.name) for e in found], folder, f"{product.name} {year}")
        chosen.update({e.url: e for e in found})
    return sorted(chosen.values(), key=lambda e: e.url)


class CensusFilesConnector(BaseConnector):
    """Retain every file of one product and year; a rerun keeps finished files and resumes partial ones.

    With ``refresh`` every file is fetched again, because a publisher can correct a file under the same address. The older file stays.
    """

    def __init__(
        self, product: Product, year: int, *, listing: Callable[[str], list[DirectoryEntry]] = list_directory,
        fetch: Callable[..., Path] = download_retrying, report: Callable[[str], None] | None = None, refresh: bool = False,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__()
        self.source_id = product.dataset
        self.product, self.year = product, year
        self._listing, self._fetch, self._sleep = listing, fetch, sleep
        self._again = {"overwrite": True} if refresh else {}
        self._report = report or (lambda text: None)
        self.files: list[DirectoryEntry] = []

    def run_parameters(self) -> dict[str, Any]:
        return {"product": self.product.name, "year": self.year}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self.files = select_files(self.product, self.year, self._listing, sleep=self._sleep)
        ctx.artifact_urls = tuple(e.url for e in self.files)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(e.url, e.bytes, "official-index") for e in self.files],
            stage_multiplier=0.0, database_multiplier=0.0,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def _spec(self, url: str, **metadata: Any) -> ArtifactSpec:
        path = unquote(urlparse(url).path)
        if urlparse(url).query:  # the address of a program, not of a file: the catalog gives the name
            path = f"{path}/{next(entry.name for entry in self.files if entry.url == url)}"
        elif given := next((unquote(entry.name) for entry in self.files if entry.url == url), None):
            path = f"{path.rsplit('/', 1)[0]}/{given}"  # the same, unless the catalog gives the file another name
        return ArtifactSpec(
            self.source_id, f"{self.product.name}:{self.year}:{path}", url, f"{self.product.name}/{self.year}/{path.rsplit('/', 1)[-1]}",
            metadata={"product": self.product.name, "year": self.year, **metadata},
        )

    def _get(self, url: str) -> Path:
        return self._fetch(self._spec(url), attempts=12, backoff_seconds=10, refused_attempts=3, **self._again)

    def _from_bundle(self, url: str) -> Path | None:
        """The same file out of the publisher's own bundle of that folder, where there is one; the record says so."""
        folder, name = url.rsplit("/", 1)
        for rule in self.product.folders_for(self.year):
            for address in (self.product.host + path for path in rule.get("bundles", [])):
                if address.rsplit("/", 1)[0] != folder:
                    continue
                with tarfile.open(self._get(address)) as bundle, TemporaryDirectory() as work:
                    member = next((m for m in bundle.getmembers() if m.isfile() and m.name.rsplit("/", 1)[-1] == unquote(name)), None)
                    if member is None:
                        continue
                    copy = Path(work) / unquote(name)
                    with bundle.extractfile(member) as source, copy.open("wb") as target:  # type: ignore[union-attr]
                        shutil.copyfileobj(source, target)
                    return register_local(self._spec(url, taken_from=address), copy)
        return None

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        total = 0
        untested: list[str] = []
        missing: list[str] = []
        bundled: list[str] = []
        in_a_row = 0
        for number, entry in enumerate(self.files, start=1):
            name = unquote(entry.name)
            self._report(f"{self.product.title} {self.year}: file {number} of {len(self.files)}, {name}")
            asked = time.time()
            try:
                path = self._get(entry.url)
                in_a_row = 0
            except ValueError as error:
                if not refused(error):
                    raise
                in_a_row += 1
                if in_a_row == REFUSED_IN_A_ROW:
                    raise  # the whole site refuses us, not one file
                found = self._from_bundle(entry.url)
                if found is None:
                    missing.append(name)
                    continue
                path = found
                bundled.append(name)
            untested += verify(path)
            total += path.stat().st_size
            if self.product.pause and path.stat().st_mtime >= asked - 1 and number < len(self.files):  # not after a file that was kept earlier
                self._sleep(self.product.pause)
        if missing:
            raise IncompleteCoverageError(f"{self.product.name} {self.year}: the site refused {len(missing)} files and kept the rest open; every other file is kept: {', '.join(missing)}")
        run.record_count = len(self.files)
        self.result = {"product": self.product.name, "year": self.year, "files": len(self.files), "bytes": total}
        if bundled:
            self.result["taken_from_a_bundle"] = bundled
        if untested:
            self.result["kept_but_not_tested"] = untested
        return ctx
