"""Index of federal court cases with published opinions, from GovInfo (``govinfo.uscourts``).

One ``core.document`` (``document_type = 'federal_court_case'``) per case: court, case number, kind,
title, date and link. The date is the one GovInfo gives the case, which can be its latest opinion.
Opinion text stays at the link. Names in titles are never matched to people or organizations.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers import govinfo_courts as provider
from ..repositories import court_case as repo
from ..repositories.artifacts import get_current_artifact
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "govinfo.uscourts"
_PACKAGE = re.compile(r"^USCOURTS-([A-Za-z0-9]+)-(.+)$")
_DISTRICT_NUMBER = re.compile(r"^(\d+)_(\d{2})-([a-z]+)-(.+)$")
_SPECIAL = {"cit": "trade", "cofc": "federal_claims", "jpml": "multidistrict_panel"}
_KINDS = {"cv": "civil", "cr": "criminal", "bk": "bankruptcy", "ap": "adversary", "mc": "miscellaneous", "md": "multidistrict", "mj": "magistrate"}


def court_type(code: str) -> str:
    """Kind of court from GovInfo's court code (``ca9``, ``njd``, ``deb``)."""
    if code in _SPECIAL:
        return _SPECIAL[code]
    if re.fullmatch(r"ca(\d+|DC)", code):
        return "appeals"
    return {"b": "bankruptcy", "d": "district"}.get(code[-1], "other")


def parse_case(package: dict[str, Any]) -> dict[str, Any]:
    """One listed case; the court and case number come from GovInfo's package id."""
    match = _PACKAGE.fullmatch(package["packageId"])
    if not match:
        raise ValueError(f"unexpected case id {package['packageId']!r}")
    court, number = match.groups()
    kind = court_type(court)
    parts = _DISTRICT_NUMBER.fullmatch(number)
    return {
        "package_id": package["packageId"], "title": (package.get("title") or "").strip() or None, "date": package.get("dateIssued"),
        "court_code": court, "court_type": kind,
        "court_state": None if kind not in ("district", "bankruptcy") else court[:2].upper(),
        "case_number": number.replace("_", ":", 1) if parts else number,
        "case_kind": _KINDS.get(parts.group(3), parts.group(3)) if parts else None,
        "publisher_modified": package.get("lastModified"),
    }


class CourtCasesConnector:
    """10-stage Connector for one year of the case listing."""

    source_id = SOURCE_ID

    def __init__(
        self, *, year: int, refresh: bool = False, retain_dir: Path | None = None,
        pages: Callable[[int, str], Any] | None = None, report: Callable[[str], None] | None = None,
    ) -> None:
        if pages is None and not settings.congress_api_key:
            raise ValueError("CONGRESS_API_KEY is not set in .env; a key is free at https://api.data.gov/signup/ and also works for GovInfo")
        self.year, self.refresh = year, refresh
        self.retain_dir = retain_dir or (Path(settings.data_root) / "govinfo" / "uscourts_index")
        self._pages = pages or provider.pages
        self._report = report or (lambda text: None)
        self._path: Path | None = None
        self._checksum = ""
        self._size = 0
        self._artifact_id = ""
        self._cases: dict[str, dict[str, Any]] = {}
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    @property
    def _key(self) -> str:
        return f"uscourts-index-{self.year}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (provider.list_url(self.year),)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(url=ctx.artifact_urls[0], bytes=60 * 1024 * 1024)],
            raw_path=self.retain_dir, stage_multiplier=0.0, database_multiplier=2.0, reserve_bytes=2 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        existing = None if self.refresh else get_current_artifact(self._key, dataset_id=SOURCE_ID)
        if existing is not None:
            self._path, self._checksum, self._size = Path(existing["local_path"]), existing["checksum_sha256"], int(existing["bytes_downloaded"])
        else:
            pages, seen = [], 0
            for page in self._pages(self.year, str(settings.congress_api_key)):
                # The answer's own paging links are dropped: they are not evidence and may repeat request details.
                pages.append({"count": page["count"], "packages": page["packages"]})
                seen += len(page["packages"])
                self._report(f"court cases {self.year}: {seen:,} of {page['count']:,}")
            body = gzip.compress(json.dumps(pages, separators=(",", ":")).encode(), mtime=0)
            self._checksum, self._size = hashlib.sha256(body).hexdigest(), len(body)
            self.retain_dir.mkdir(parents=True, exist_ok=True)
            self._path = retained_path(self.retain_dir / f"{self._key}.gz", self._checksum)
            if not self._path.exists():
                self._path.write_bytes(body)
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        reg = register_artifact(
            SOURCE_ID, provider.list_url(self.year), str(self._path), self._key, status="downloaded",
            checksum_sha256=self._checksum, bytes_downloaded=self._size, content_type="application/gzip", metadata={"year": self.year},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._path is not None
        pages = json.loads(gzip.decompress(self._path.read_bytes()))
        self._cases = {p["packageId"]: parse_case(p) for page in pages for p in page["packages"]}
        self._expected = max((page["count"] for page in pages), default=0)
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        """The listing can grow while it is read, so a few cases of difference are allowed and reported."""
        missing = self._expected - len(self._cases)
        if missing > max(5, self._expected // 1000):
            raise ValueError(f"court cases {self.year}: read {len(self._cases)} of {self._expected} listed")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"year": self.year})
        self._run.__enter__()
        with connect() as conn:
            saved = repo.save_cases(conn, list(self._cases.values()), self._artifact_id)
            conn.commit()
        self.result = {"year": self.year, "listed": self._expected, "cases": len(self._cases), "artifact_id": self._artifact_id, **saved}
        self._run.record_count = saved["inserted"]
        self._run.record_target(
            "core.document", f"federal_court_case year={self.year}",
            parsed=len(self._cases), inserted=saved["inserted"], existing=len(self._cases) - saved["inserted"],
        )
        return ctx

    def checkpoint(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._run is None:
            return ctx
        if ctx.error or not self.result:
            exc = RuntimeError(ctx.error or "interrupted before publish finished")
            self._run.__exit__(type(exc), exc, None)
        else:
            self._run.__exit__(None, None, None)
        self._run = None
        return ctx
