"""Portable NYC City Council Legislation Connector (``local.nyc_council``, Phase 4B).

Acquires municipal bills and enacted local laws from NYC Open Data's public,
zero-authentication Socrata endpoint (``6ctv-n46c``) over HTTPS into
``DATA_ROOT``, retains the raw JSON with SHA-256 checksum in
``ingest.artifact``, and upserts ``core.jurisdiction``,
``core.legislative_session``, and ``core.bill`` with zero dropped fields.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.nyc_open_data import NycOpenDataClient
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "local.nyc_council"
NYC_JURISDICTION_OCD = "ocd-jurisdiction/country:us/state:ny/place:new_york/government"
NYC_JURISDICTION_CODE = "ny_nyc"
CAPACITY_RESERVE_BYTES = 1 * GiB
MAX_LIMIT = 50_000  # the most rows the publisher returns at once
_FILE_NUM_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9.\- ]*?)\s+([0-9][A-Za-z0-9\-]*)\s*$")
_YEAR_RE = re.compile(r"(19|20)\d{2}")


@dataclass(frozen=True)
class NycBillRecord:
    """One parsed NYC City Council bill or local law."""

    matter_id: str
    legislative_session: str
    bill_type: str
    bill_number: str
    title: str
    status: str | None
    introduced_date: date | None
    modified_date: date | None
    law_number: str | None
    raw: dict[str, Any]


def _parse_iso_date(raw: Any) -> date | None:
    text = str(raw or "").strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _clean_optional(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if not text or text.upper() == "NA":
        return None
    return text


def parse_nyc_file_number(file_num: str | None, matter_id: str) -> tuple[str, str]:
    """Split a NYC Council file number like ``'Int 1202-2025'`` into ``('int', '1202-2025')``."""
    raw = (file_num or "").strip()
    if match := _FILE_NUM_RE.match(raw):
        bill_type = re.sub(r"[^a-z0-9]+", "", match[1].lower())
        bill_number = match[2].lower()
        if bill_type and bill_number:
            return bill_type, bill_number
    return "matter", matter_id.strip().lower()


def parse_nyc_legislation(content: bytes) -> list[NycBillRecord]:
    """Parse raw NYC Open Data JSON bytes into typed ``NycBillRecord`` rows."""
    rows = json.loads(content)
    if not isinstance(rows, list):
        raise ValueError("NYC Open Data legislation payload must be a JSON array")
    parsed: list[NycBillRecord] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"NYC legislation row #{idx} is not a JSON object")
        matter_id = str(row.get("matter_id") or "").strip()
        if not matter_id:
            raise ValueError(f"NYC legislation row #{idx} is missing matter_id")
        file_num = _clean_optional(row.get("file_num"))
        bill_type, bill_number = parse_nyc_file_number(file_num, matter_id)
        intro_date = _parse_iso_date(row.get("intro_date"))
        modified_date = _parse_iso_date(row.get("modified_date"))
        session_year = str(intro_date.year) if intro_date else None
        if session_year is None and file_num and (m := _YEAR_RE.search(file_num)):
            session_year = m.group(0)
        legislative_session = session_year or "nyc-council"
        title = (
            _clean_optional(row.get("title"))
            or _clean_optional(row.get("name"))
            or file_num
            or f"Matter {matter_id}"
        )
        parsed.append(
            NycBillRecord(
                matter_id=matter_id,
                legislative_session=legislative_session,
                bill_type=bill_type,
                bill_number=bill_number,
                title=title,
                status=_clean_optional(row.get("status")),
                introduced_date=intro_date,
                modified_date=modified_date,
                law_number=_clean_optional(row.get("law_number")),
                raw=row,
            )
        )
    return parsed


class NycCouncilConnector:
    """10-stage Connector for NYC City Council bills and local laws (``local.nyc_council``)."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        limit: int | None = None,
        offset: int = 0,
        client: NycOpenDataClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        """Load every bill; ``limit`` is only for trying the loader on a few."""
        if limit is not None and not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_LIMIT}, got {limit}")
        if offset < 0:
            raise ValueError(f"offset must be >= 0, got {offset}")
        self.everything = limit is None
        self.limit = limit or MAX_LIMIT
        self.offset = offset
        self._client = client or NycOpenDataClient()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "local" / "nyc_council")
        self._url = ""
        self._content = b""
        self._checksum = ""
        self._artifact_id = ""
        self._records: list[NycBillRecord] = []
        self._published: int | None = None
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._url = self._client.build_url(limit=self.limit, offset=self.offset)
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (f"6ctv-n46c:limit={self.limit}:offset={self.offset}",)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        est = self._client.estimate_bytes(self.limit)
        preview = storage_preview(
            [RemoteObject(url=self._url, bytes=est)],
            raw_path=self.retain_dir,
            stage_multiplier=0.0,
            database_multiplier=0.0,
            reserve_bytes=CAPACITY_RESERVE_BYTES,
        )
        if not preview["approved"]:
            raise RuntimeError(
                f"capacity gate: {preview['reason']} for {preview['path']} "
                f"(need {preview['peak_required_bytes']} bytes, "
                f"{preview['filesystem_free_bytes']} free)"
            )
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        try:
            if self.everything:
                self._published = self._client.count()
            self._url, self._content = self._client.fetch_legislation_json(
                limit=self.limit, offset=self.offset
            )
        finally:
            if self._owns_client:
                self._client.close()
        self._checksum = hashlib.sha256(self._content).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        filename = f"legislation-limit-{self.limit}-offset-{self.offset}.json"
        dest = retained_path(self.retain_dir / filename, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._content)
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            f"nyc_council/limit-{self.limit}-offset-{self.offset}",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._content),
            content_type="application/json",
            metadata={"limit": self.limit, "offset": self.offset, "resource_id": "6ctv-n46c"},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._records = parse_nyc_legislation(self._content)
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self._records:
            raise ValueError("NYC Open Data returned zero legislation records")
        if self._published is not None and len(self._records) < self._published:
            raise ValueError(f"received {len(self._records)} of the {self._published} bills the city publishes")
        keys = {(record.legislative_session, record.bill_type, record.bill_number) for record in self._records}
        if len(keys) != len(self._records):  # one would overwrite the other
            raise ValueError(f"{len(self._records) - len(keys)} bills share a year and file number with another")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={"limit": self.limit, "offset": self.offset, "resource_id": "6ctv-n46c"},
        )
        self._run.__enter__()
        bills_inserted = 0
        bills_updated = 0
        enacted_laws = 0
        sessions_seen: dict[str, str] = {}

        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO core.jurisdiction (jurisdiction_id, name, classification, metadata) "
                    "VALUES (%s, 'New York City', 'municipality', %s) "
                    "ON CONFLICT (jurisdiction_id) DO UPDATE SET "
                    "name = EXCLUDED.name, classification = EXCLUDED.classification, "
                    "metadata = EXCLUDED.metadata",
                    (
                        NYC_JURISDICTION_OCD,
                        Jsonb(
                            {
                                "source": SOURCE_ID,
                                "state": "NY",
                                "portal": "https://data.cityofnewyork.us/resource/6ctv-n46c.json",
                            }
                        ),
                    ),
                )
                for rec in self._records:
                    if rec.legislative_session not in sessions_seen:
                        srow = cur.execute(
                            "INSERT INTO core.legislative_session "
                            "(jurisdiction_id, identifier, name, classification, source_artifact_id, metadata) "
                            "VALUES (%s, %s, %s, 'municipal', %s, %s) "
                            "ON CONFLICT (jurisdiction_id, identifier) DO UPDATE SET "
                            "source_artifact_id = EXCLUDED.source_artifact_id "
                            "RETURNING legislative_session_id",
                            (
                                NYC_JURISDICTION_OCD,
                                rec.legislative_session,
                                f"NYC Council {rec.legislative_session}",
                                self._artifact_id,
                                Jsonb({"source": SOURCE_ID}),
                            ),
                        ).fetchone()
                        sessions_seen[rec.legislative_session] = str(
                            srow["legislative_session_id"]
                        )
                    core_sess_id = sessions_seen[rec.legislative_session]
                    if rec.law_number is not None:
                        enacted_laws += 1
                    row = cur.execute(
                        "INSERT INTO core.bill "
                        "(jurisdiction, legislative_session, bill_type, bill_number, title, "
                        "introduced_date, latest_action_date, latest_action, legislative_session_id, "
                        "metadata) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (jurisdiction, legislative_session, bill_type, bill_number) DO UPDATE SET "
                        "title = EXCLUDED.title, introduced_date = EXCLUDED.introduced_date, "
                        "latest_action_date = EXCLUDED.latest_action_date, "
                        "latest_action = EXCLUDED.latest_action, "
                        "legislative_session_id = EXCLUDED.legislative_session_id, "
                        "metadata = EXCLUDED.metadata "
                        "RETURNING (xmax = 0) AS inserted",
                        (
                            NYC_JURISDICTION_CODE,
                            rec.legislative_session,
                            rec.bill_type,
                            rec.bill_number,
                            rec.title,
                            rec.introduced_date,
                            rec.modified_date,
                            rec.status,
                            core_sess_id,
                            Jsonb(
                                {
                                    "source": SOURCE_ID,
                                    "source_artifact_id": self._artifact_id,
                                    "matter_id": rec.matter_id,
                                    "law_number": rec.law_number,
                                    "primary_sponsor": _clean_optional(
                                        rec.raw.get("primary_sponsor")
                                    ),
                                    "committee": _clean_optional(rec.raw.get("committee")),
                                    "name": _clean_optional(rec.raw.get("name")),
                                    "summary": _clean_optional(rec.raw.get("summary")),
                                    "raw": rec.raw,
                                }
                            ),
                        ),
                    ).fetchone()
                    if row["inserted"]:
                        bills_inserted += 1
                    else:
                        bills_updated += 1
                filename = f"legislation-limit-{self.limit}-offset-{self.offset}.json"
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(retained_path(self.retain_dir / filename, self._checksum)),
                    f"nyc_council/limit-{self.limit}-offset-{self.offset}",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._content),
                    content_type="application/json",
                    metadata={"limit": self.limit, "offset": self.offset, "resource_id": "6ctv-n46c"},
                    conn=conn,
                )
            conn.commit()

        self.result = {
            "jurisdiction_id": NYC_JURISDICTION_OCD,
            "jurisdiction_code": NYC_JURISDICTION_CODE,
            "records_fetched": len(self._records),
            "sessions": len(sessions_seen),
            "bills_inserted": bills_inserted,
            "bills_updated": bills_updated,
            "enacted_local_laws": enacted_laws,
            "artifact_id": self._artifact_id,
        }
        self._run.record_count = len(self._records)
        self._run.record_target(
            "core.bill",
            NYC_JURISDICTION_OCD,
            inserted=bills_inserted,
            updated=bills_updated,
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
