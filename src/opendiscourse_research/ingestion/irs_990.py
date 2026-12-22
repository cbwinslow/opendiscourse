"""Portable IRS Form 990 Nonprofits / NGOs Connector (``irs.form_990_nonprofits``, Phase 7B/8C).

Streams either a bounded slice or a full year (``--all-rows``) of the official
IRS TEOS e-file index CSV
(``https://apps.irs.gov/pub/epostcard/990/xml/{year}/index_{year}.csv``) into
``DATA_ROOT``, retains the raw CSV bytes with SHA-256 checksum in
``ingest.artifact``, upserts canonical nonprofit organizations strictly by
9-digit **EIN** into ``core.organization`` + ``core.organization_identifier
(namespace='ein')``, and bulk-upserts every filing record into ``core.document``
(``document_type = 'irs_form_990'``) via a PostgreSQL ``COPY`` temporary table.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
    text = content.decode("utf-8", errors="replace").replace("\x00", "")
    reader = csv.DictReader(io.StringIO(text))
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
                raw={str(k): str(v) if v is not None else "" for k, v in raw.items() if k is not None},
            )
        )
    return rows


class Irs990Connector:
    """10-stage Connector for EIN-keyed IRS Form 990 nonprofits/NGOs (bounded or ``--all-rows``)."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        year: int = 2025,
        limit: int = 500,
        all_rows: bool = False,
        client: Irs990Client | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if year < 2015 or year > 2100:
            raise ValueError(f"IRS 990 year out of range: {year}")
        if not all_rows and (limit < 1 or limit > MAX_PILOT_LIMIT):
            raise ValueError(f"limit must be between 1 and {MAX_PILOT_LIMIT}, got {limit}")
        self.year = year
        self.limit = limit
        self.all_rows = all_rows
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

    def _artifact_tag(self) -> str:
        return f"{self.year}-all" if self.all_rows else f"{self.year}-limit-{self.limit}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._url = self._client.index_url(self.year)
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (f"irs-990-{self._artifact_tag()}",)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        if self.all_rows:
            remote_sz = getattr(self._client, "remote_size", None)
            est = remote_sz(self.year) if callable(remote_sz) else None
            if est is None:
                est = self._client.estimate_bytes(None)
        else:
            est = self._client.estimate_bytes(self.limit)
        preview = storage_preview(
            [RemoteObject(url=self._url, bytes=est)],
            raw_path=self.retain_dir,
            stage_multiplier=0.5 if self.all_rows else 0.0,
            database_multiplier=2.0 if self.all_rows else 1.0,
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
            if self.all_rows:
                self._url, self._payload = self._client.fetch_index_full(year=self.year)
            else:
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
        tag = self._artifact_tag()
        filename = f"index-{tag}.csv"
        dest = retained_path(self.retain_dir / filename, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._payload)
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            f"irs-990/{tag}",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._payload),
            content_type="text/csv",
            metadata={"year": self.year, "limit": None if self.all_rows else self.limit, "all_rows": self.all_rows},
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
            parameters={
                "year": self.year,
                "limit": None if self.all_rows else self.limit,
                "all_rows": self.all_rows,
            },
        )
        self._run.__enter__()
        orgs_created = 0
        docs_inserted = 0
        docs_updated = 0

        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "CREATE TEMP TABLE _irs990_stage ("
                    "ein text NOT NULL, "
                    "taxpayer_name text NOT NULL, "
                    "return_type text NOT NULL, "
                    "tax_period text NOT NULL, "
                    "sub_date text, "
                    "object_id text NOT NULL, "
                    "xml_batch_id text, "
                    "dln text, "
                    "canonical_url text NOT NULL, "
                    "raw_json jsonb NOT NULL"
                    ") ON COMMIT DROP"
                )
                with cur.copy(
                    "COPY _irs990_stage ("
                    "ein, taxpayer_name, return_type, tax_period, sub_date, "
                    "object_id, xml_batch_id, dln, canonical_url, raw_json"
                    ") FROM STDIN"
                ) as copy:
                    for rec in self._records:
                        copy.write_row(
                            (
                                rec.ein,
                                rec.taxpayer_name,
                                rec.return_type,
                                rec.tax_period,
                                rec.sub_date,
                                rec.object_id,
                                rec.xml_batch_id,
                                rec.dln,
                                rec.canonical_url,
                                json.dumps(rec.raw, ensure_ascii=False),
                            )
                        )

                orgs_row = cur.execute(
                    """
                    WITH missing_eins AS (
                        SELECT DISTINCT ON (s.ein) s.ein, s.taxpayer_name
                        FROM _irs990_stage s
                        LEFT JOIN core.organization_identifier oi
                          ON oi.namespace = 'ein' AND oi.external_id = s.ein
                        WHERE oi.organization_id IS NULL
                        ORDER BY s.ein, s.tax_period DESC
                    ),
                    created_orgs AS (
                        INSERT INTO core.organization
                            (organization_type, name, jurisdiction_geoid, metadata)
                        SELECT 'nonprofit', m.taxpayer_name, 'US',
                               jsonb_build_object('source', %s::text, 'ein', m.ein)
                        FROM missing_eins m
                        RETURNING organization_id, metadata->>'ein' AS ein
                    ),
                    inserted_ids AS (
                        INSERT INTO core.organization_identifier
                            (organization_id, namespace, external_id)
                        SELECT organization_id, 'ein', ein FROM created_orgs
                        ON CONFLICT DO NOTHING
                        RETURNING organization_id
                    )
                    SELECT count(*) AS n FROM created_orgs
                    """,
                    (SOURCE_ID,),
                ).fetchone()
                orgs_created = int(orgs_row["n"]) if orgs_row else 0

                docs_row = cur.execute(
                    """
                    WITH dedup AS (
                        SELECT DISTINCT ON (s.object_id) s.*, oi.organization_id
                        FROM _irs990_stage s
                        JOIN core.organization_identifier oi
                          ON oi.namespace = 'ein' AND oi.external_id = s.ein
                        ORDER BY s.object_id, s.tax_period DESC
                    ),
                    upserted AS (
                        INSERT INTO core.document
                            (document_type, source_key, title, canonical_url, artifact_id,
                             source_member, metadata)
                        SELECT
                            %s::text,
                            d.object_id,
                            'IRS Form ' || d.return_type || ' — ' || d.taxpayer_name
                                || ' (EIN ' || d.ein || ', ' || d.tax_period || ')',
                            d.canonical_url,
                            %s::uuid,
                            %s::text,
                            jsonb_build_object(
                                'source', %s::text,
                                'index_year', %s::int,
                                'ein', d.ein,
                                'organization_id', d.organization_id::text,
                                'taxpayer_name', d.taxpayer_name,
                                'return_type', d.return_type,
                                'tax_period', d.tax_period,
                                'sub_date', d.sub_date,
                                'object_id', d.object_id,
                                'xml_batch_id', d.xml_batch_id,
                                'dln', d.dln,
                                'raw', d.raw_json
                            )
                        FROM dedup d
                        ON CONFLICT (document_type, source_key) DO UPDATE SET
                            title = EXCLUDED.title,
                            canonical_url = EXCLUDED.canonical_url,
                            artifact_id = EXCLUDED.artifact_id,
                            metadata = EXCLUDED.metadata
                        RETURNING (xmax = 0) AS inserted
                    )
                    SELECT
                        count(*) FILTER (WHERE inserted) AS docs_inserted,
                        count(*) FILTER (WHERE NOT inserted) AS docs_updated
                    FROM upserted
                    """,
                    (
                        DOCUMENT_TYPE,
                        self._artifact_id,
                        f"index_{self.year}.csv",
                        SOURCE_ID,
                        self.year,
                    ),
                ).fetchone()
                if docs_row:
                    docs_inserted = int(docs_row["docs_inserted"])
                    docs_updated = int(docs_row["docs_updated"])

                tag = self._artifact_tag()
                filename = f"index-{tag}.csv"
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(retained_path(self.retain_dir / filename, self._checksum)),
                    f"irs-990/{tag}",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._payload),
                    content_type="text/csv",
                    metadata={
                        "year": self.year,
                        "limit": None if self.all_rows else self.limit,
                        "all_rows": self.all_rows,
                    },
                    conn=conn,
                )
            conn.commit()

        self.result = {
            "year": self.year,
            "all_rows": self.all_rows,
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
