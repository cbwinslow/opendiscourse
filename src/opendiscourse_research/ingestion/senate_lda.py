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
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.senate_lda import PAGE_SIZE, LdaPages, SenateLdaClient
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext, run_connector

SOURCE_ID = "senate.lda_lobbying"
DOCUMENT_TYPE = "senate_lda_filing"
CAPACITY_RESERVE_BYTES = 1 * GiB
MAX_PILOT_LIMIT = 25_000
CHUNK_PAGES = 40  # 1,000 filings per retained file and transaction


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


def chunk_name(year: int, first_page: int) -> str:
    """Stable name of one block of pages, used for its file and artifact key."""
    return f"{year}-pages-{first_page:05d}-{first_page + CHUNK_PAGES - 1:05d}"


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
        first_page: int | None = None,
        day: date | None = None,
    ) -> None:
        if year < 1999 or year > 2100:
            raise ValueError(f"Senate LDA year out of range: {year}")
        if limit < 1 or limit > MAX_PILOT_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_PILOT_LIMIT}, got {limit}")
        self.year = year
        self.limit = limit
        self.first_page = first_page  # set by backfill_year: load one block of pages, not the newest `limit`
        self.day = day  # set by fill_year: load every filing of the year that was posted on this day
        self.pages: LdaPages | None = None
        self._name = f"{year}-posted-{day}" if day else f"{year}-limit-{limit}" if first_page is None else chunk_name(year, first_page)
        self._metadata: dict[str, Any] = {"year": year, "limit": limit}
        self._client = client or SenateLdaClient(api_key=settings.lda_api_key)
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
        ctx.selected_ids = (f"senate-lda-{self._name}",)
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
            if self.day is not None:
                self.pages = self._client.fetch_day(year=self.year, day=self.day)
                self._url, self._payload = self.pages.url, self.pages.payload
                self._metadata = {"year": self.year, "posted": str(self.day), "publisher_count": self.pages.total, "complete": self.pages.complete}
            elif self.first_page is None:
                self._url, self._payload = self._client.fetch_filings(year=self.year, limit=self.limit)
            else:
                self.pages = self._client.fetch_pages(year=self.year, first_page=self.first_page, pages=CHUNK_PAGES)
                self._url, self._payload = self.pages.url, self.pages.payload
                self._metadata = {"year": self.year, "first_page": self.first_page, "last_page": self.pages.last_page, "complete": self.pages.complete}
        finally:
            if self._owns_client:
                self._client.close()
        self._checksum = hashlib.sha256(self._payload).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        filename = f"lda-{self._name}.json"
        dest = retained_path(self.retain_dir / filename, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._payload)
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            f"senate-lda/{self._name}",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._payload),
            content_type="application/json",
            metadata=self._metadata,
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
            parameters=self._metadata,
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
                            f"lda-{self._name}.json",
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
                filename = f"lda-{self._name}.json"
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(retained_path(self.retain_dir / filename, self._checksum)),
                    f"senate-lda/{self._name}",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._payload),
                    content_type="application/json",
                    metadata=self._metadata,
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


def backfill_year(
    year: int,
    *,
    client: SenateLdaClient | None = None,
    retain_dir: Path | None = None,
    report: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Load every filing of one year in resumable blocks, then compare with the publisher's count.

    Filings are read oldest posting first, so a full block never changes and a rerun skips it; the
    last, partly filled block is always read again. Each block is its own file and transaction, so an
    interruption loses at most one block. Days on which pages overlapped are then read again (``fill_year``).
    """
    owned = client is None
    client = client or SenateLdaClient(api_key=settings.lda_api_key)
    done = {
        key
        for key, row in current_artifacts(SOURCE_ID).items()
        if row["status"] == "loaded" and (row["metadata"] or {}).get("complete")
    }
    loaded = skipped = 0
    total: int | None = None
    first_page = 1
    try:
        while total is None or (first_page - 1) * PAGE_SIZE < total:
            if f"senate-lda/{chunk_name(year, first_page)}" in done:
                skipped += 1
                first_page += CHUNK_PAGES
                if total is None:
                    total = client.fetch_pages(year=year, first_page=1, pages=1).total
                continue
            connector = SenateLdaConnector(year=year, client=client, retain_dir=retain_dir, first_page=first_page)
            run_connector(connector)
            assert connector.pages is not None
            total = connector.pages.total
            loaded += connector.result["filings_parsed"]
            first_page += CHUNK_PAGES
            if report:
                report(f"{year}: {min((first_page - 1) * PAGE_SIZE, total):,} of {total:,} filings")
        filled = fill_year(year, client=client, retain_dir=retain_dir, report=report)
    finally:
        if owned:
            client.close()
    return {"year": year, "publisher_count": filled["publisher_count"], "held": filled["held"], "missing": filled["missing"], "fetched": loaded, "blocks_skipped": skipped, "days_read_again": filled["days_read_again"]}


def held_by_day(year: int) -> dict[str, date]:
    """The posting day (as the publisher's clock shows it) of every loaded filing of ``year``, from the kept files."""
    held: dict[str, date] = {}
    for key, row in current_artifacts(SOURCE_ID).items():
        if key.startswith(f"senate-lda/{year}-") and row["status"] == "loaded":
            for filing in json.loads(Path(row["local_path"]).read_bytes()):
                held[filing["filing_uuid"]] = date.fromisoformat(filing["dt_posted"][:10]) if filing.get("dt_posted") else date.min
    return held


def short_days(count: Callable[[date, date], int], held: Counter[date], first: date, last: date) -> list[date]:
    """The days on which fewer filings are held than the publisher counts, found by halving the period."""
    published = count(first, last)
    if published <= sum(n for day, n in held.items() if first <= day <= last):
        return []
    if first == last:
        return [first]
    middle = first + (last - first) // 2
    return short_days(count, held, first, middle) + short_days(count, held, middle + timedelta(days=1), last)


def fill_year(
    year: int,
    *,
    client: SenateLdaClient | None = None,
    retain_dir: Path | None = None,
    report: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Find the posting days of ``year`` that are short of the publisher's count and read those days again, whole.

    The pages of a year overlap where thousands of filings share one posting time, as they do through 2008, so reading
    every page still leaves filings out. ``missing`` is what the publisher counts and we do not hold afterwards.
    """
    owned = client is None
    client = client or SenateLdaClient(api_key=settings.lda_api_key)
    first, last = date(1900, 1, 1), datetime.now(UTC).date()
    try:
        def published(start: date, end: date) -> int:
            return client.count_posted(year=year, first=start, last=end)

        days = short_days(published, Counter(held_by_day(year).values()), first, last)
        for number, day in enumerate(days, start=1):
            connector = SenateLdaConnector(year=year, client=client, retain_dir=retain_dir, day=day)
            run_connector(connector)
            if report:
                report(f"{year}: day {number} of {len(days)}, {day}: {connector.result['documents_inserted']:,} filings added")
        total = client.fetch_pages(year=year, first_page=1, pages=1).total
    finally:
        if owned:
            client.close()
    held = len(held_by_day(year))
    return {"year": year, "publisher_count": total, "held": held, "missing": max(0, total - held), "days_read_again": len(days)}
