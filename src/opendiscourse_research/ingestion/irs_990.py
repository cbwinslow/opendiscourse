"""Portable IRS Form 990 Nonprofits / NGOs Connector (``irs.form_990_nonprofits``, Phase 7B).

Streams a bounded slice of the official IRS TEOS e-file index CSV
(``https://apps.irs.gov/pub/epostcard/990/xml/{year}/index_{year}.csv``) into
``DATA_ROOT``, retains the raw CSV bytes with SHA-256 checksum in
``ingest.artifact``, upserts canonical nonprofit organizations strictly by
9-digit **EIN** into ``core.organization`` + ``core.organization_identifier
(namespace='ein')``, and stores every filing record in ``core.document``
(``document_type = 'irs_form_990'``).
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.irs_990 import BASE_URL, Irs990Client
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "irs.form_990_nonprofits"
DOCUMENT_TYPE = "irs_form_990"
CAPACITY_RESERVE_BYTES = 1 * GiB
MAX_PILOT_LIMIT = 5000


@dataclass(frozen=True)
class Irs990IndexRow:
    """One parsed row from the IRS TEOS Form 990 CSV index."""

    ein: str
    taxpayer_name: str
    return_type: str
    tax_period: str
    sub_date: str | None
    object_id: str
    xml_batch_id: str | None
    dln: str | None
    canonical_url: str
    raw: dict[str, str]


def normalize_ein(raw: str | None) -> str:
    """Normalize an EIN to its canonical 9-digit string (digits only)."""
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if len(digits) != 9:
        raise ValueError(f"invalid 9-digit EIN: {raw!r}")
    return digits


def parse_irs_990_csv(content: bytes, *, year: int) -> list[Irs990IndexRow]:
    """Parse IRS Form 990 TEOS CSV bytes into typed ``Irs990IndexRow`` records."""
    reader = csv.DictReader(io.StringIO(content.decode("utf-8", errors="replace")))
    rows: list[Irs990IndexRow] = []
    for raw in reader:
        ein_raw = (raw.get("EIN") or "").strip()
        object_id = (raw.get("OBJECT_ID") or "").strip()
        if not ein_raw or not object_id:
            continue
        ein = normalize_ein(ein_raw)
        name = (raw.get("TAXPAYER_NAME") or "").strip() or f"EIN {ein}"
        rtype = (raw.get("RETURN_TYPE") or "").strip() or "990"
        tperiod = (raw.get("TAX_PERIOD") or "").strip()
        batch_id = (raw.get("XML_BATCH_ID") or "").strip() or None
        url = (
            f"{BASE_URL}/{year}/{batch_id}.zip"
            if batch_id
            else f"{BASE_URL}/{year}/index_{year}.csv"
        )
        rows.append(
            Irs990IndexRow(
                ein=ein,
                taxpayer_name=name,
                return_type=rtype,
                tax_period=tperiod,
                sub_date=(raw.get("SUB_DATE") or "").strip() or None,
                object_id=object_id,
                xml_batch_id=batch_id,
                dln=(raw.get("DLN") or "").strip() or None,
                canonical_url=url,
                raw=dict(raw),
            )
        )
    return rows


class Irs990Connector:
    """10-stage Connector for EIN-keyed IRS Form 990 nonprofits/NGOs."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        year: int = 2025,
        limit: int = 500,
        client: Irs990Client | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if year < 2015 or year > 2100:
            raise ValueError(f"IRS 990 year out of range: {year}")
        if limit < 1 or limit > MAX_PILOT_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_PILOT_LIMIT}, got {limit}")
        self.year = year
        self.limit = limit
        self._client = client or Irs990Client()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "nonprofits" / "irs_990")
        self._url = ""
        self._payload = b""
        self._checksum = ""
        self._artifact_id = ""
        self._records: list[Irs990IndexRow] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._url = self._client.index_url(self.year)
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (f"irs-990-{self.year}-limit-{self.limit}",)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        est = self._client.estimate_bytes(self.limit)
        preview = storage_preview(
            [RemoteObject(url=self._url, bytes=est)],
            raw_path=self.retain_dir,
            stage_multiplier=0.0,
            database_multiplier=1.0,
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
            self._url, self._payload = self._client.fetch_index_slice(
                year=self.year, limit=self.limit
            )
        finally:
            if self._owns_client:
                self._client.close()
        self._checksum = hashlib.sha256(self._payload).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        filename = f"index-{self.year}-limit-{self.limit}.csv"
        dest = retained_path(self.retain_dir / filename, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._payload)
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            f"irs-990/{self.year}-limit-{self.limit}",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._payload),
            content_type="text/csv",
            metadata={"year": self.year, "limit": self.limit},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._records = parse_irs_990_csv(self._payload, year=self.year)
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self._records:
            raise ValueError(f"IRS 990 {self.year} parsed zero rows")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={"year": self.year, "limit": self.limit},
        )
        self._run.__enter__()
        orgs_created = 0
        docs_inserted = 0
        docs_updated = 0

        with connect() as conn:
            with conn.cursor() as cur:
                for rec in self._records:
                    existing = cur.execute(
                        "SELECT organization_id FROM core.organization_identifier "
                        "WHERE namespace = 'ein' AND external_id = %s",
                        (rec.ein,),
                    ).fetchone()
                    if existing is not None:
                        org_id = str(existing["organization_id"])
                    else:
                        created = cur.execute(
                            "INSERT INTO core.organization "
                            "(organization_type, name, jurisdiction_geoid, metadata) "
                            "VALUES ('nonprofit', %s, 'US', %s) RETURNING organization_id",
                            (
                                rec.taxpayer_name,
                                Jsonb({"source": SOURCE_ID, "ein": rec.ein}),
                            ),
                        ).fetchone()
                        org_id = str(created["organization_id"])
                        cur.execute(
                            "INSERT INTO core.organization_identifier "
                            "(organization_id, namespace, external_id) "
                            "VALUES (%s, 'ein', %s) ON CONFLICT DO NOTHING",
                            (org_id, rec.ein),
                        )
                        orgs_created += 1

                    title = f"IRS Form {rec.return_type} — {rec.taxpayer_name} (EIN {rec.ein}, {rec.tax_period})"
                    row = cur.execute(
                        "INSERT INTO core.document "
                        "(document_type, source_key, title, canonical_url, artifact_id, "
                        "source_member, metadata) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (document_type, source_key) DO UPDATE SET "
                        "title = EXCLUDED.title, canonical_url = EXCLUDED.canonical_url, "
                        "artifact_id = EXCLUDED.artifact_id, metadata = EXCLUDED.metadata "
                        "RETURNING (xmax = 0) AS inserted",
                        (
                            DOCUMENT_TYPE,
                            rec.object_id,
                            title,
                            rec.canonical_url,
                            self._artifact_id,
                            f"index_{self.year}.csv",
                            Jsonb(
                                {
                                    "source": SOURCE_ID,
                                    "index_year": self.year,
                                    "ein": rec.ein,
                                    "organization_id": org_id,
                                    "taxpayer_name": rec.taxpayer_name,
                                    "return_type": rec.return_type,
                                    "tax_period": rec.tax_period,
                                    "sub_date": rec.sub_date,
                                    "object_id": rec.object_id,
                                    "xml_batch_id": rec.xml_batch_id,
                                    "dln": rec.dln,
                                    "raw": rec.raw,
                                }
                            ),
                        ),
                    ).fetchone()
                    if row["inserted"]:
                        docs_inserted += 1
                    else:
                        docs_updated += 1
                filename = f"index-{self.year}-limit-{self.limit}.csv"
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(retained_path(self.retain_dir / filename, self._checksum)),
                    f"irs-990/{self.year}-limit-{self.limit}",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._payload),
                    content_type="text/csv",
                    metadata={"year": self.year, "limit": self.limit},
                    conn=conn,
                )
            conn.commit()

        self.result = {
            "year": self.year,
            "rows_parsed": len(self._records),
            "organizations_created": orgs_created,
            "documents_inserted": docs_inserted,
            "documents_updated": docs_updated,
            "artifact_id": self._artifact_id,
        }
        self._run.record_count = len(self._records)
        self._run.record_target(
            "core.document",
            f"irs-990:{self.year}",
            inserted=docs_inserted,
            updated=docs_updated,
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
