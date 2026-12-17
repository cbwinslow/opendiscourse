"""Portable U.S. House Clerk Financial Disclosure Trial Connector (Phase 5B).

Downloads the official annual House Clerk Financial Disclosure index zip
(``{year}FD.zip``, ~100 KB, zero authentication) from
``disclosures-clerk.house.gov`` into ``DATA_ROOT``, retains the raw zip with
SHA-256 checksum in ``ingest.artifact``, and upserts every filing index record
(Periodic Transaction Reports, Annual Disclosures, Amendments, etc.) into
``core.document`` (``document_type = 'house_financial_disclosure'``).

Invariants enforced:
- NEVER name-matches filers to ``core.person``: the House Clerk XML index
  identifies filers by name and ``StateDst`` without BioGuide IDs, so
  ``disclosures.financial`` stays ``person_join = blocked`` until a verified
  official identifier bridge exists.
- Zero dropped fields: all 9 XML fields are stored verbatim in
  ``core.document.metadata`` alongside the official Clerk PDF URL.
- 100% idempotent reruns via ``ON CONFLICT (document_type, source_key)``.
"""

from __future__ import annotations

import hashlib
import io
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.house_fd import BASE_URL, HouseFdClient
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "disclosures.financial"
DOCUMENT_TYPE = "house_financial_disclosure"
CAPACITY_RESERVE_BYTES = 1 * GiB

FILING_TYPE_LABELS: dict[str, str] = {
    "P": "Periodic Transaction Report",
    "O": "Annual Financial Disclosure",
    "C": "Candidate Financial Disclosure",
    "A": "Amendment",
    "D": "Duplicate or Extension",
    "T": "Termination Report",
    "W": "Withdrawal",
    "X": "Extension Request",
    "N": "New Filer Report",
    "B": "Blind Trust",
    "G": "Gift Travel Waiver",
}


@dataclass(frozen=True)
class HouseFdFiling:
    """One parsed filing row from ``{year}FD.xml``."""

    doc_id: str
    year: int
    filing_type: str
    filing_type_label: str
    filing_date: datetime | None
    filing_date_raw: str | None
    state_dst: str | None
    prefix: str | None
    first: str | None
    last: str | None
    suffix: str | None
    filer_name_raw: str
    canonical_url: str


def build_filing_pdf_url(year: int, doc_id: str, filing_type: str) -> str:
    """Return the official House Clerk PDF URL for a disclosure filing."""
    folder = "ptr-pdfs" if filing_type == "P" else "financial-pdfs"
    return f"{BASE_URL}/{folder}/{year}/{doc_id}.pdf"


def _parse_filing_date(raw: str | None) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def _clean_text(elem: ET.Element | None) -> str | None:
    if elem is None or elem.text is None:
        return None
    text = elem.text.strip()
    return text or None


def parse_house_fd_xml(xml_bytes: bytes, *, default_year: int) -> list[HouseFdFiling]:
    """Parse ``{year}FD.xml`` bytes into typed ``HouseFdFiling`` records."""
    root = ET.fromstring(xml_bytes)
    filings: list[HouseFdFiling] = []
    for elem in root:
        doc_id = _clean_text(elem.find("DocID"))
        if not doc_id:
            continue
        year_raw = _clean_text(elem.find("Year"))
        year = int(year_raw) if year_raw and year_raw.isdigit() else default_year
        ftype = (_clean_text(elem.find("FilingType")) or "U").upper()
        flabel = FILING_TYPE_LABELS.get(ftype, f"Other ({ftype})")
        fdate_raw = _clean_text(elem.find("FilingDate"))
        prefix = _clean_text(elem.find("Prefix"))
        first = _clean_text(elem.find("First"))
        last = _clean_text(elem.find("Last"))
        suffix = _clean_text(elem.find("Suffix"))
        state_dst = _clean_text(elem.find("StateDst"))
        name_parts = [p for p in (prefix, first, last, suffix) if p]
        filer_name = " ".join(name_parts) or f"DocID {doc_id}"
        filings.append(
            HouseFdFiling(
                doc_id=doc_id,
                year=year,
                filing_type=ftype,
                filing_type_label=flabel,
                filing_date=_parse_filing_date(fdate_raw),
                filing_date_raw=fdate_raw,
                state_dst=state_dst,
                prefix=prefix,
                first=first,
                last=last,
                suffix=suffix,
                filer_name_raw=filer_name,
                canonical_url=build_filing_pdf_url(year, doc_id, ftype),
            )
        )
    return filings


def parse_house_fd_zip(payload: bytes, *, year: int) -> tuple[str, list[HouseFdFiling]]:
    """Extract and parse the XML index member inside ``{year}FD.zip``."""
    with ZipFile(io.BytesIO(payload)) as archive:
        xml_members = [n for n in archive.namelist() if n.lower().endswith(".xml")]
        if not xml_members:
            raise ValueError(f"House FD archive for {year} contains no XML member")
        member = xml_members[0]
        return member, parse_house_fd_xml(archive.read(member), default_year=year)


class HouseFdConnector:
    """10-stage Connector for U.S. House Clerk Financial Disclosure XML indexes."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        year: int = 2025,
        limit: int | None = None,
        client: HouseFdClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if year < 2008 or year > 2100:
            raise ValueError(f"House FD year out of range: {year}")
        if limit is not None and limit < 1:
            raise ValueError(f"limit must be >= 1, got {limit}")
        self.year = year
        self.limit = limit
        self._client = client or HouseFdClient()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "disclosures" / "house_fd")
        self._url = ""
        self._size = 0
        self._payload = b""
        self._checksum = ""
        self._artifact_id = ""
        self._xml_member = ""
        self._filings: list[HouseFdFiling] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._url = self._client.archive_url(self.year)
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (f"{self.year}FD.zip",)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        self._size = self._client.size(self.year)
        preview = storage_preview(
            [RemoteObject(url=self._url, bytes=self._size)],
            raw_path=self.retain_dir,
            stage_multiplier=1.0,
            database_multiplier=1.5,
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
            self._url, self._payload = self._client.download(self.year)
        finally:
            if self._owns_client:
                self._client.close()
        self._checksum = hashlib.sha256(self._payload).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        filename = f"{self.year}FD.zip"
        dest = retained_path(self.retain_dir / filename, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._payload)
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            f"house-fd-{self.year}",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._payload),
            content_type="application/zip",
            metadata={"year": self.year, "chamber": "house"},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._xml_member, filings = parse_house_fd_zip(self._payload, year=self.year)
        if self.limit is not None:
            filings = filings[: self.limit]
        self._filings = filings
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self._filings:
            raise ValueError(f"House FD {self.year} parsed zero filings")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={"year": self.year, "limit": self.limit, "chamber": "house"},
        )
        self._run.__enter__()
        inserted = 0
        updated = 0
        ptr_count = 0

        with connect() as conn:
            with conn.cursor() as cur:
                for f in self._filings:
                    if f.filing_type == "P":
                        ptr_count += 1
                    source_key = f"{f.year}:{f.doc_id}"
                    loc = f" ({f.state_dst}, {f.year})" if f.state_dst else f" ({f.year})"
                    title = f"{f.filing_type_label} — {f.filer_name_raw}{loc}"
                    row = cur.execute(
                        "INSERT INTO core.document "
                        "(document_type, source_key, title, published_at, canonical_url, "
                        "artifact_id, source_member, metadata) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (document_type, source_key) DO UPDATE SET "
                        "title = EXCLUDED.title, published_at = EXCLUDED.published_at, "
                        "canonical_url = EXCLUDED.canonical_url, "
                        "artifact_id = EXCLUDED.artifact_id, "
                        "source_member = EXCLUDED.source_member, "
                        "metadata = EXCLUDED.metadata "
                        "RETURNING (xmax = 0) AS inserted",
                        (
                            DOCUMENT_TYPE,
                            source_key,
                            title,
                            f.filing_date,
                            f.canonical_url,
                            self._artifact_id,
                            self._xml_member,
                            Jsonb(
                                {
                                    "source": SOURCE_ID,
                                    "chamber": "house",
                                    "doc_id": f.doc_id,
                                    "year": f.year,
                                    "filing_type": f.filing_type,
                                    "filing_type_label": f.filing_type_label,
                                    "filing_date_raw": f.filing_date_raw,
                                    "state_dst": f.state_dst,
                                    "prefix": f.prefix,
                                    "first": f.first,
                                    "last": f.last,
                                    "suffix": f.suffix,
                                    "filer_name_raw": f.filer_name_raw,
                                }
                            ),
                        ),
                    ).fetchone()
                    if row["inserted"]:
                        inserted += 1
                    else:
                        updated += 1
                filename = f"{self.year}FD.zip"
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(retained_path(self.retain_dir / filename, self._checksum)),
                    f"house-fd-{self.year}",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._payload),
                    content_type="application/zip",
                    metadata={"year": self.year, "chamber": "house"},
                    conn=conn,
                )
            conn.commit()

        self.result = {
            "year": self.year,
            "filings_parsed": len(self._filings),
            "documents_inserted": inserted,
            "documents_updated": updated,
            "periodic_transaction_reports": ptr_count,
            "artifact_id": self._artifact_id,
        }
        self._run.record_count = len(self._filings)
        self._run.record_target(
            "core.document",
            f"house-fd:{self.year}",
            inserted=inserted,
            updated=updated,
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
