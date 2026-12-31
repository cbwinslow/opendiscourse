"""Load the lists of datasets that federal agencies publish, so that a search also finds what we do not hold.

An agency names its public datasets in one file, usually ``data.json``. The addresses and the reading rules are those of
``scripts/search_catalogs.py``. Each list is kept compressed under ``DATA_ROOT`` when its content is new. Every record of a list is
stored: entries that repeat an identifier share a row, which holds the newest one and keeps the others beside it.

A list that cannot be read, or that names far fewer datasets than before, never marks a dataset as removed.
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import sys
from collections import defaultdict
from collections.abc import Callable
from functools import cache
from hashlib import sha256
from typing import Any

import httpx
import psycopg

from ..artifact_storage import retain_downloaded_bytes, retained_path
from ..dataset_board import ROOT
from ..db import connect
from ..repositories import published_datasets as repo
from ..repositories.legislation import register_artifact
from ..spans import span
from ..telemetry import instrument
from .bulk import data_root
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "federal.published_datasets"
TARGET = "catalog.published_dataset"
#: A list with less than this share of the datasets it had is taken for cut off.
SHORT = 0.8


@cache
def rules() -> Any:
    """``scripts/search_catalogs.py``: which agencies, and how their records are read."""
    spec = importlib.util.spec_from_file_location("search_catalogs", ROOT / "scripts" / "search_catalogs.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("scripts/search_catalogs.py is missing; run this command from a checkout of the project")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("search_catalogs", module)
    spec.loader.exec_module(module)
    return module


def read_list(content: bytes, catalog: str, *, allow_empty: bool = False) -> tuple[list[dict[str, Any]], int]:
    """One row per identifier, and the number of records in the list. ``ValueError`` when it holds no list of datasets, or an empty one that is not allowed."""
    script = rules()
    payload = json.loads(content.decode("utf-8-sig"))
    empty = payload == [] or (isinstance(payload, dict) and [] in (payload.get("dataset"), payload.get("OpenFemaDataSets")))
    if allow_empty and empty:
        return [], 0
    records = script.records(payload)
    groups: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    listed: dict[str, int] = defaultdict(int)
    for record in records:
        printed = json.dumps(record, sort_keys=True, ensure_ascii=False)
        # FEMA calls it ``id``; a record without either is known by its own content
        key = str(record.get("identifier") or record.get("id") or "").strip() or f"sha256:{sha256(printed.encode()).hexdigest()}"
        groups[key][printed] = record
        listed[key] += 1
    rows = []
    for key, versions in groups.items():
        newest, *others = [versions[p] for p in sorted(versions, key=lambda p: (str(versions[p].get("modified") or ""), p), reverse=True)]
        entry = script.normalize(newest, catalog)
        rows.append({name: entry[name] or None for name in ("publisher", "description", "keywords", "modified", "years", "licence", "access")} | {
            "record_key": key, "title": entry["title"] or key, "page_url": entry["page"] or None, "file_urls": entry["files"], "formats": list(entry["formats"]),
            "join_keys": list(entry["keys"]), "record": newest, "other_records": others or None, "listed": listed[key]})
    return rows, len(records)


class PublishedDatasetsConnector(BaseConnector):
    """Fetch, keep and store each agency's list on its own, so that one refusal does not stop the others."""

    source_id = SOURCE_ID

    def __init__(self, catalogs: tuple[str, ...] = (), *, accept_short: bool = False, client: httpx.Client | None = None, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        known = rules().CATALOGS
        if unknown := sorted(set(catalogs) - set(known)):
            raise ValueError(f"unknown list {', '.join(unknown)}; known: {', '.join(sorted(known))}")
        self.catalogs = {name: known[name] for name in catalogs or known}
        self.accept_short = accept_short
        self._client = client or instrument(httpx.Client(headers=rules().HEADERS, timeout=90, follow_redirects=True, transport=httpx.HTTPTransport(retries=2)))
        self._report = report or (lambda text: None)

    def run_parameters(self) -> dict[str, Any]:
        return {"catalogs": sorted(self.catalogs), "accept_short": self.accept_short}

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        done: dict[str, Any] = {}
        problems: dict[str, str] = {}
        for name, url in self.catalogs.items():
            self._report(f"Dataset lists: {name}")
            try:
                with span("step", f"{SOURCE_ID}.{name}"):
                    done[name], short = self._one(name, url)
            except (httpx.HTTPError, OSError, ValueError, psycopg.DataError) as error:
                problems[name] = f"{type(error).__name__}: {error}"
                run.record_target(TARGET, name, status="failed")
                continue
            counts = done[name]
            run.record_target(TARGET, name, parsed=counts["records"], inserted=counts["new"], updated=counts["changed"] + counts["removed"], existing=counts["unchanged"])
            if short:
                problems[name] = short
        run.record_count = sum(c["records"] for c in done.values())
        if not done:
            raise RuntimeError("no list could be read: " + "; ".join(f"{k}: {v}" for k, v in problems.items()))
        if problems:
            run.mark_partial()
        self.result = {"lists": done, "records": run.record_count, "problems": problems}
        return ctx

    def _one(self, name: str, url: str) -> tuple[dict[str, int], str]:
        response = self._client.get(url)
        response.raise_for_status()
        rows, records = read_list(response.content, name, allow_empty=self.accept_short)  # before anything is kept: a refusal page is not a list
        packed = gzip.compress(response.content, mtime=0)
        checksum = sha256(packed).hexdigest()
        folder = data_root() / "federal" / "published_datasets"
        path = retained_path(folder / f"{name}.json.gz", checksum)
        retain_downloaded_bytes(packed, checksum, path)
        with connect() as conn:
            repo.lock_list(conn, SOURCE_ID, f"list:{name}")  # two loads at once must not judge by the same old count
            before = repo.held(conn, name)
            short = "" if self.accept_short or len(rows) >= before * SHORT else (
                f"the list names {len(rows):,} datasets and we knew {before:,}; none was marked as removed. If the agency really dropped them: "
                f"load-dataset-lists --catalog {name} --accept-short")
            artifact = register_artifact(SOURCE_ID, url, str(path), f"list:{name}", status="downloaded", checksum_sha256=checksum, bytes_downloaded=len(packed),
                                         content_type="application/gzip", metadata={"records": records, "datasets": len(rows)}, conn=conn)
            counts = repo.store_list(conn, name, rows, artifact["artifact_id"], complete=not short)
            conn.commit()
        return {"records": records, "datasets": len(rows), **counts}, short
