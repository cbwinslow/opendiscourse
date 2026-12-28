"""Senate members' stock trades from efdsearch.senate.gov (``disclosures.senate_trades``).

Adapts the MIT-licensed ``DMulajkar/Quantgress`` pure-HTTP approach behind OpenDiscourse's
10-stage Connector: retains every fetched HTML report in ``DATA_ROOT`` with SHA-256 checksum,
preserves every published column (including ``#`` and ``Comment`` plus ``raw_record`` JSONB),
and supports safe resume across interrupted runs.

Because ``efdsearch.senate.gov`` publishes filer names and office labels without BioGuide or
LIS identifiers, ``person_id`` remains ``NULL`` (``link_status = 'no_official_id'``) until a
reviewed non-name-matching rule is approved.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import MiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.senate_efd import SenateEfdClient
from ..repositories import senate_trades as repo
from ..repositories.artifacts import current_artifacts, mark_artifacts_loaded
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext
from .senate_trades_html import parse_mdy_date, parse_ptr_html

SOURCE_ID = "disclosures.senate_trades"
TYPICAL_BYTES = 25_000


class SenateTradesConnector(BaseConnector):
    """10-stage Connector for one filing year (or range) of Senate PTR reports."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        year: int,
        limit: int | None = None,
        rate_limit_seconds: float = 1.0,
        client: SenateEfdClient | None = None,
        retain_dir: Path | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.year = year
        self.limit = limit
        self.retain_dir = retain_dir or (Path(settings.data_root) / "disclosures" / "senate_trades" / str(year))
        self._client = client or SenateEfdClient(rate_limit_seconds=rate_limit_seconds)
        self._report = report or (lambda text: None)
        self._listed: list[dict[str, Any]] = []
        self._kept: dict[str, dict[str, Any]] = {}
        self._done: set[str] = set()
        self._rows: list[dict[str, Any]] = []

    def run_parameters(self) -> dict[str, Any]:
        return {"year": self.year, "product": "senate_trades", "limit": self.limit}

    def _key(self, report_id: str) -> str:
        return f"senate-trades-{self.year}-{report_id}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        start_date = f"01/01/{self.year} 00:00:00"
        end_date = f"12/31/{self.year} 23:59:59"
        self._report(f"Listing Senate PTRs for {self.year}")
        with connect() as conn:
            self._done = repo.completed_report_ids(conn, self.year)
        found: list[dict[str, Any]] = []
        for item in self._client.iter_ptrs(start_date=start_date, end_date=end_date):
            found.append(item)
            if self.limit is not None and len(found) >= self.limit:
                break
        self._listed = found
        ctx.selected_ids = tuple(item["report_id"] for item in self._listed)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        known = current_artifacts(SOURCE_ID)
        self._kept = {
            item["report_id"]: known[self._key(item["report_id"])]
            for item in self._listed
            if self._key(item["report_id"]) in known
        }
        wanted = [
            RemoteObject(url=item["report_url"], bytes=TYPICAL_BYTES)
            for item in self._listed
            if item["report_kind"] == "electronic"
            and item["report_id"] not in self._kept
            and item["report_id"] not in self._done
        ]
        if wanted:
            preview = storage_preview(
                wanted,
                raw_path=self.retain_dir,
                stage_multiplier=0.0,
                database_multiplier=1.5,
                reserve_bytes=512 * MiB,
            )
            if not preview["approved"]:
                raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        self.retain_dir.mkdir(parents=True, exist_ok=True)
        pending = [
            item
            for item in self._listed
            if item["report_kind"] == "electronic"
            and item["report_id"] not in self._kept
            and item["report_id"] not in self._done
        ]
        for idx, item in enumerate(pending, start=1):
            self._report(f"Senate trades {self.year}: report {idx:,} of {len(pending):,}")
            body = self._client.fetch_ptr_html(item["report_url"])
            if body is None:
                continue
            checksum = hashlib.sha256(body).hexdigest()
            path = retained_path(self.retain_dir / f"{item['report_id']}.html", checksum)
            if not path.exists():
                path.write_bytes(body)
            saved = register_artifact(
                SOURCE_ID,
                item["report_url"],
                str(path),
                self._key(item["report_id"]),
                status="downloaded",
                checksum_sha256=checksum,
                bytes_downloaded=len(body),
                content_type="text/html",
                metadata={"year": self.year, "report_id": item["report_id"]},
            )
            self._kept[item["report_id"]] = {"artifact_id": saved["artifact_id"], "local_path": str(path)}
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        rows: list[dict[str, Any]] = []
        for item in self._listed:
            rid = item["report_id"]
            if rid in self._done:
                continue
            filed_on = parse_mdy_date(item.get("filed_on_text"))
            base = {
                "report_id": rid,
                "report_kind": item["report_kind"],
                "filing_year": filed_on.year if filed_on else self.year,
                "filed_on": filed_on,
                "filed_on_text": item.get("filed_on_text"),
                "report_title": item.get("report_title"),
                "report_url": item["report_url"],
                "is_amendment": bool(item.get("is_amendment")),
                "first_name": item.get("first_name"),
                "last_name": item.get("last_name"),
                "office": item.get("office"),
                "person_id": None,
                "link_status": "no_official_id",
                "raw_record": item,
            }
            if item["report_kind"] == "paper":
                rows.append({**base, "heading_name": None, "read_status": "paper", "trades_expected": 0, "source_artifact_id": None, "trades": []})
                continue
            kept = self._kept.get(rid)
            if kept is None:
                rows.append({**base, "heading_name": None, "read_status": "not_published", "trades_expected": 0, "source_artifact_id": None, "trades": []})
                continue
            parsed = parse_ptr_html(Path(kept["local_path"]).read_bytes())
            rows.append(
                {
                    **base,
                    "heading_name": parsed.heading_name,
                    "read_status": parsed.read_status,
                    "trades_expected": parsed.expected,
                    "source_artifact_id": kept["artifact_id"],
                    "trades": parsed.trades,
                }
            )
        self._rows = rows
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        electronic = [r for r in self._rows if r["report_kind"] == "electronic" and r["read_status"] != "not_published"]
        no_table = [r["report_id"] for r in electronic if r["read_status"] == "no_table"]
        if electronic and len(no_table) > max(2, len(electronic) // 5):
            raise ValueError(
                f"Senate trades {self.year}: {len(no_table)} of {len(electronic)} electronic reports had no table, e.g. {no_table[:5]}"
            )
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        if self._rows:
            loaded_ids = [r["source_artifact_id"] for r in self._rows if r.get("source_artifact_id")]
            with connect() as conn:
                saved = repo.save_reports(conn, self._rows, run_id=run.run_id)
                mark_artifacts_loaded(loaded_ids, conn=conn)
                conn.commit()
        else:
            saved = {"reports": 0, "trades": 0}
        statuses = Counter(r["read_status"] for r in self._rows)
        self.result = {
            "year": self.year,
            "listed": len(self._listed),
            "skipped_done": len(self._listed) - len(self._rows),
            **saved,
            "read_status": dict(statuses),
        }
        run.record_count = saved["trades"]
        run.record_target("fact.senate_trade", f"year={self.year}", parsed=saved["trades"], inserted=saved["trades"])
        return ctx
