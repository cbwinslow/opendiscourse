"""Portable Senate LDA Federal Lobbying Connector (``senate.lda_lobbying``, Phase 7A).

Downloads official Lobbying Disclosure Act (LDA) quarterly filings from
``https://lda.gov/api/v1/filings/`` into ``DATA_ROOT``, retains the raw JSON
with SHA-256 checksum in ``ingest.artifact``, upserts canonical registrant and
client organizations into ``core.organization`` + ``core.organization_identifier``
strictly by official LDA IDs, and stores every filing losslessly in
``core.document`` (``document_type = 'senate_lda_filing'``).

Never name-matches lobbyists to ``core.person``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.senate_lda import SenateLdaClient
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "senate.lda_lobbying"
DOCUMENT_TYPE = "senate_lda_filing"
CAPACITY_RESERVE_BYTES = 1 * GiB
MAX_PILOT_LIMIT = 25_000


@dataclass(frozen=True)
class LdaFilingRecord:
    """One parsed Senate LDA lobbying filing."""

    filing_uuid: str
    filing_year: int
    filing_period: str
    filing_type: str
    dt_posted: datetime | None
    canonical_url: str | None
    income: float | None
    expenses: float | None
    registrant_id: str | None
    registrant_name: str | None
    registrant_state: str | None
    client_id: str | None
    client_name: str | None
    client_state: str | None
    issue_codes: tuple[str, ...]
    raw: dict[str, Any]


def _parse_float(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _parse_dt(raw: Any) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def parse_lda_filings(content: bytes) -> list[LdaFilingRecord]:
    """Parse raw Senate LDA JSON array into typed ``LdaFilingRecord`` rows."""
    rows = json.loads(content)
    if not isinstance(rows, list):
        raise ValueError("Senate LDA payload must be a JSON array")
    parsed: list[LdaFilingRecord] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Senate LDA row #{idx} is not a JSON object")
        uuid_val = str(row.get("filing_uuid") or "").strip()
        if not uuid_val:
            raise ValueError(f"Senate LDA row #{idx} is missing filing_uuid")
        reg = row.get("registrant") or {}
        cli = row.get("client") or {}
        reg_id = str(reg.get("id")).strip() if reg.get("id") is not None else None
        cli_id = str(cli.get("id")).strip() if cli.get("id") is not None else None
        activities = row.get("lobbying_activities") or []
        codes = tuple(
            sorted(
                {
                    str(a.get("general_issue_code") or "").strip()
                    for a in activities
                    if isinstance(a, dict) and a.get("general_issue_code")
                }
            )
        )
        parsed.append(
            LdaFilingRecord(
                filing_uuid=uuid_val,
                filing_year=int(row.get("filing_year") or 0),
                filing_period=str(row.get("filing_period") or "").strip(),
                filing_type=str(row.get("filing_type") or "").strip(),
                dt_posted=_parse_dt(row.get("dt_posted")),
                canonical_url=str(row.get("filing_document_url") or row.get("url") or "").strip()
                or None,
                income=_parse_float(row.get("income")),
                expenses=_parse_float(row.get("expenses")),
                registrant_id=reg_id,
                registrant_name=str(reg.get("name") or "").strip() or None,
                registrant_state=str(reg.get("state") or "").strip() or None,
                client_id=cli_id,
                client_name=str(cli.get("name") or "").strip() or None,
                client_state=str(cli.get("state") or "").strip() or None,
                issue_codes=codes,
                raw=row,
            )
        )
    return parsed


def _upsert_lda_org(
    cur: Any,
    *,
    namespace: str,
    external_id: str,
    name: str,
    org_type: str,
    state: str | None,
    meta: dict[str, Any],
) -> tuple[str, bool]:
    existing = cur.execute(
        "SELECT organization_id FROM core.organization_identifier "
        "WHERE namespace = %s AND external_id = %s",
        (namespace, external_id),
    ).fetchone()
    if existing is not None:
        return str(existing["organization_id"]), False
    created = cur.execute(
        "INSERT INTO core.organization (organization_type, name, jurisdiction_geoid, metadata) "
        "VALUES (%s, %s, %s, %s) RETURNING organization_id",
        (org_type, name, state or "US", Jsonb({"source": SOURCE_ID, **meta})),
    ).fetchone()
    org_id = str(created["organization_id"])
    cur.execute(
        "INSERT INTO core.organization_identifier (organization_id, namespace, external_id) "
        "VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
        (org_id, namespace, external_id),
    )
    return org_id, True


class SenateLdaConnector:
    """10-stage Connector for U.S. Senate LDA federal lobbying filings."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        year: int = 2025,
        limit: int = 100,
        client: SenateLdaClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if year < 1999 or year > 2100:
            raise ValueError(f"Senate LDA year out of range: {year}")
        if limit < 1 or limit > MAX_PILOT_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_PILOT_LIMIT}, got {limit}")
        self.year = year
        self.limit = limit
        self._client = client or SenateLdaClient()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "lobbying" / "senate_lda")
        self._url = ""
        self._payload = b""
        self._checksum = ""
        self._artifact_id = ""
        self._records: list[LdaFilingRecord] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._url = self._client.build_url(year=self.year, page=1, page_size=min(25, self.limit))
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (f"senate-lda-{self.year}-limit-{self.limit}",)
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
            self._url, self._payload = self._client.fetch_filings(year=self.year, limit=self.limit)
        finally:
            if self._owns_client:
                self._client.close()
        self._checksum = hashlib.sha256(self._payload).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        filename = f"lda-{self.year}-limit-{self.limit}.json"
        dest = retained_path(self.retain_dir / filename, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._payload)
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            f"senate-lda/{self.year}-limit-{self.limit}",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._payload),
            content_type="application/json",
            metadata={"year": self.year, "limit": self.limit},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._records = parse_lda_filings(self._payload)
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self._records:
            raise ValueError(f"Senate LDA returned zero filings for {self.year}")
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
                    reg_org_id: str | None = None
                    cli_org_id: str | None = None
                    if rec.registrant_id and rec.registrant_name:
                        reg_org_id, created = _upsert_lda_org(
                            cur,
                            namespace="senate_lda_registrant",
                            external_id=rec.registrant_id,
                            name=rec.registrant_name,
                            org_type="lobbying_registrant",
                            state=rec.registrant_state,
                            meta={"lda_registrant_id": rec.registrant_id},
                        )
                        if created:
                            orgs_created += 1
                    if rec.client_id and rec.client_name:
                        cli_org_id, created = _upsert_lda_org(
                            cur,
                            namespace="senate_lda_client",
                            external_id=rec.client_id,
                            name=rec.client_name,
                            org_type="lobbying_client",
                            state=rec.client_state,
                            meta={"lda_client_id": rec.client_id},
                        )
                        if created:
                            orgs_created += 1
                    title = (
                        f"LDA {rec.filing_type or 'Filing'} ({rec.filing_year} {rec.filing_period}): "
                        f"{rec.registrant_name or 'Unknown'} for {rec.client_name or 'Unknown'}"
                    )
                    row = cur.execute(
                        "INSERT INTO core.document "
                        "(document_type, source_key, title, published_at, canonical_url, "
                        "artifact_id, source_member, metadata) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (document_type, source_key) DO UPDATE SET "
                        "title = EXCLUDED.title, published_at = EXCLUDED.published_at, "
                        "canonical_url = EXCLUDED.canonical_url, "
                        "artifact_id = EXCLUDED.artifact_id, metadata = EXCLUDED.metadata "
                        "RETURNING (xmax = 0) AS inserted",
                        (
                            DOCUMENT_TYPE,
                            rec.filing_uuid,
                            title,
                            rec.dt_posted,
                            rec.canonical_url,
                            self._artifact_id,
                            f"lda-{self.year}.json",
                            Jsonb(
                                {
                                    "source": SOURCE_ID,
                                    "filing_uuid": rec.filing_uuid,
                                    "filing_year": rec.filing_year,
                                    "filing_period": rec.filing_period,
                                    "filing_type": rec.filing_type,
                                    "income": rec.income,
                                    "expenses": rec.expenses,
                                    "registrant_id": rec.registrant_id,
                                    "registrant_name": rec.registrant_name,
                                    "registrant_organization_id": reg_org_id,
                                    "client_id": rec.client_id,
                                    "client_name": rec.client_name,
                                    "client_organization_id": cli_org_id,
                                    "issue_codes": list(rec.issue_codes),
                                    "raw": rec.raw,
                                }
                            ),
                        ),
                    ).fetchone()
                    if row["inserted"]:
                        docs_inserted += 1
                    else:
                        docs_updated += 1
                filename = f"lda-{self.year}-limit-{self.limit}.json"
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(retained_path(self.retain_dir / filename, self._checksum)),
                    f"senate-lda/{self.year}-limit-{self.limit}",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._payload),
                    content_type="application/json",
                    metadata={"year": self.year, "limit": self.limit},
                    conn=conn,
                )
            conn.commit()

        self.result = {
            "year": self.year,
            "filings_parsed": len(self._records),
            "organizations_created": orgs_created,
            "documents_inserted": docs_inserted,
            "documents_updated": docs_updated,
            "artifact_id": self._artifact_id,
        }
        self._run.record_count = len(self._records)
        self._run.record_target(
            "core.document",
            f"senate-lda:{self.year}",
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
