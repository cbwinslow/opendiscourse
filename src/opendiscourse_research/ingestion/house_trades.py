"""House members' stock trades from periodic transaction reports (``disclosures.financial``).

One run covers one filing year of the House index: download each report file, keep it, read its trades
and link the report to a member. Scanned paper forms are recorded as ``scanned`` and never guessed at.

**Member link (approved 2026-12-22).** The House gives no member id, only the seat. A report is linked when
the form says the filer is a member and exactly one person held that seat during the 45 days before filing.
The filer's last name can then only *block* the link (``name_conflict``), for example when a former member
reports late under the old seat. A name never creates or chooses a link.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..identitygate import require_person_join
from ..providers.house_fd import HouseFdClient
from ..repositories import house_trades as repo
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext
from .house_trades_text import TradeReport, read_pdf

SOURCE_ID = "disclosures.financial"
TYPICAL_BYTES = 100_000


def _words(text: str | None) -> set[str]:
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return {word for word in re.split(r"[^a-z]+", plain.replace("'", "")) if len(word) > 1} - {"jr", "sr", "ii", "iii", "iv", "dr"}


def decide_link(report: dict[str, Any]) -> tuple[Any, str, Any]:
    """Apply the approved rule to one report: ``(person_id or None, status, document_id)``."""
    document, holders = report["document_id"], report["holders"]
    if (report["filer_status"] or "").strip().lower() != "member":
        return None, "not_a_member_filing", document
    if report["seat"] and report["seat"] != report["listed_seat"]:
        return None, "seat_differs", document
    if len(holders) != 1:
        return None, "several_members" if holders else "no_sitting_member", document
    known = _words(holders[0]["family_name"]) or _words(holders[0]["full_name"])
    if not _words(report["filed_last"]) & known:
        return None, "name_conflict", document
    return holders[0]["person_id"], "linked", document


def link_reports(conn: Any, year: int | None = None) -> dict[str, int]:
    """Decide every link again; run after member terms change. Returns how many reports got each status."""
    require_person_join(SOURCE_ID)
    links = [decide_link(row) for row in repo.link_candidates(conn, year)]
    repo.save_links(conn, links)
    return dict(Counter(status for _, status, _ in links))


def _read(path: str) -> TradeReport:
    return read_pdf(Path(path).read_bytes())


def _read_all(paths: list[str], workers: int) -> Iterable[TradeReport]:
    if workers <= 1 or len(paths) < 20:
        yield from map(_read, paths)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        yield from pool.map(_read, paths, chunksize=4)


class HouseTradesConnector(BaseConnector):
    """10-stage Connector for one filing year of House trade reports."""

    source_id = SOURCE_ID

    def __init__(
        self, *, year: int, client: HouseFdClient | None = None, retain_dir: Path | None = None,
        workers: int = 2, report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.year, self.workers = year, workers
        self.retain_dir = retain_dir or (Path(settings.data_root) / "disclosures" / "house_trades" / str(year))
        self._client = client or HouseFdClient()
        self._report = report or (lambda text: None)
        self._listed: list[dict[str, Any]] = []
        self._kept: dict[str, dict[str, Any]] = {}
        self._rows: list[dict[str, Any]] = []

    def run_parameters(self) -> dict[str, Any]:
        return {"year": self.year, "product": "house_trades"}

    def _key(self, doc_id: str) -> str:
        return f"house-trades-{self.year}-{doc_id}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        require_person_join(SOURCE_ID)
        with connect() as conn:
            self._listed = repo.listed_reports(conn, self.year)
        if not self._listed:
            raise ValueError(f"no House trade reports are listed for {self.year}; run load-house-fd --year {self.year} first")
        ctx.selected_ids = tuple(item["doc_id"] for item in self._listed)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        known = current_artifacts(SOURCE_ID)
        self._kept = {i["doc_id"]: known[self._key(i["doc_id"])] for i in self._listed if self._key(i["doc_id"]) in known}
        wanted = [RemoteObject(url=i["url"], bytes=TYPICAL_BYTES) for i in self._listed if i["doc_id"] not in self._kept]
        if wanted:
            preview = storage_preview(wanted, raw_path=self.retain_dir, stage_multiplier=0.0, database_multiplier=0.5, reserve_bytes=2 * GiB)
            if not preview["approved"]:
                raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        """Fetch what is not kept yet. Each file is registered as it lands, so a stopped run resumes."""
        self.retain_dir.mkdir(parents=True, exist_ok=True)
        for number, item in enumerate(self._listed, start=1):
            if item["doc_id"] in self._kept:
                continue
            self._report(f"House trades {self.year}: file {number:,} of {len(self._listed):,}")
            body = self._client.trade_report(self.year, item["doc_id"])
            if body is None:
                continue
            checksum = hashlib.sha256(body).hexdigest()
            path = retained_path(self.retain_dir / f"{item['doc_id']}.pdf", checksum)
            if not path.exists():
                path.write_bytes(body)
            saved = register_artifact(
                SOURCE_ID, item["url"], str(path), self._key(item["doc_id"]), status="downloaded", checksum_sha256=checksum,
                bytes_downloaded=len(body), content_type="application/pdf", metadata={"year": self.year, "doc_id": item["doc_id"]},
            )
            self._kept[item["doc_id"]] = {"artifact_id": saved["artifact_id"], "local_path": str(path)}
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        have = [item for item in self._listed if item["doc_id"] in self._kept]
        read = _read_all([self._kept[item["doc_id"]]["local_path"] for item in have], self.workers)
        for number, (item, result) in enumerate(zip(have, read, strict=True), start=1):
            self._report(f"House trades {self.year}: read {number:,} of {len(have):,}")
            self._rows.append({
                **item, "source_artifact_id": self._kept[item["doc_id"]]["artifact_id"], "read_status": result.read_status,
                "filer_status": result.filer_status, "seat": result.seat, "signed_on": result.signed_on,
                "trades_expected": result.expected, "report_text": result.text or None, "trades": result.trades,
            })
        empty = {"source_artifact_id": None, "read_status": "not_published", "filer_status": None, "seat": None, "signed_on": None,
                 "trades_expected": 0, "report_text": None, "trades": []}
        self._rows += [{**item, **empty} for item in self._listed if item["doc_id"] not in self._kept]
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        """A form the reader no longer understands shows up as many reports whose counts disagree."""
        read = [r for r in self._rows if r["read_status"] in ("read", "count_mismatch", "no_trades")]
        wrong = [r["doc_id"] for r in read if r["read_status"] != "read"]
        if len(wrong) > max(3, len(read) // 20):
            raise ValueError(f"House trades {self.year}: {len(wrong)} of {len(read)} readable reports do not match their own count, for example {wrong[:5]}")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        with connect() as conn:
            saved = repo.save_reports(conn, self._rows)
            links = link_reports(conn, self.year)
            conn.commit()
        statuses = Counter(r["read_status"] for r in self._rows)
        self.result = {"year": self.year, **saved, "read_status": dict(statuses), "link_status": links,
                       "check": sorted(r["doc_id"] for r in self._rows if r["read_status"] in ("count_mismatch", "no_trades"))}
        run.record_count = saved["trades"]
        run.record_target("fact.house_trade", f"year={self.year}", parsed=saved["trades"], inserted=saved["trades"])
        return ctx
