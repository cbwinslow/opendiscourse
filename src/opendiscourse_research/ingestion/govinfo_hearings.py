"""Portable GovInfo committee hearings Connector (``govinfo.hearings``, Phase 8C).

Lists hearing packages from GovInfo's public sitemap, fetches each package's MODS
metadata and plain-text rendition (no API key), retains both verbatim in a
deterministic zip bundle in ``DATA_ROOT`` with SHA-256, and stores one
``core.document`` (``document_type = 'govinfo_hearing'``) per hearing.

People are never name-matched. GovInfo's MODS lists committee roster members by
official BioGuide id; those ids are kept in metadata and joined to ``core.person``
only through ``core.person_identifier`` (namespace ``bioguide``) in the mart. A roster
entry means "listed on the hearing record", not proof of attendance. Witnesses are
free-text strings and stay as strings.
"""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.govinfo_hearings import (
    HEARINGS,
    GovInfoHearingsClient,
    PackageUnavailable,
)
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext
from .govinfo_collection import OUTAGE_THRESHOLD, missing, retain_list

SOURCE_ID = "govinfo.hearings"
DOCUMENT_TYPE = "govinfo_hearing"
CAPACITY_RESERVE_BYTES = 1 * GiB
MAX_PILOT_LIMIT = 200
MODS_NS = {"m": "http://www.loc.gov/mods/v3"}
_WS = re.compile(r"\s+")


@dataclass(frozen=True)
class HearingRecord:
    """One parsed hearing package."""

    package_id: str
    title: str
    date_issued: str | None
    held_date: str | None
    congress: int | None
    session: int | None
    chamber: str | None
    committees: tuple[dict[str, Any], ...]
    members: tuple[dict[str, str], ...]
    witnesses: tuple[str, ...]
    detail_url: str | None
    html_url: str | None
    pdf_url: str | None
    serial: str | None
    text_sha256: str | None
    text_bytes: int
    text_available: bool


def _clean(text: str | None) -> str:
    return _WS.sub(" ", text or "").strip()


def parse_mods(mods: bytes, html: bytes | None) -> HearingRecord:
    """Parse one MODS record (and note whether the text rendition exists)."""
    try:
        root = ElementTree.fromstring(mods)
    except ElementTree.ParseError as exc:
        raise ValueError(f"unparseable hearing MODS: {exc}") from exc
    package_id = _clean(root.findtext(".//m:recordIdentifier", namespaces=MODS_NS))
    if not package_id.startswith("CHRG-"):
        raise ValueError(f"MODS recordIdentifier is not a hearing package: {package_id!r}")
    title = _clean(root.findtext("m:titleInfo/m:title", namespaces=MODS_NS))

    def ext(tag: str) -> str | None:
        return _clean(root.findtext(f".//m:extension/m:{tag}", namespaces=MODS_NS)) or None

    committees = []
    for node in root.iterfind(".//m:congCommittee", MODS_NS):
        names = {
            n.get("type", ""): _clean("".join(n.itertext()))
            for n in node.iterfind("m:name", MODS_NS)
        }
        subs = [
            _clean("".join(n.itertext())) for n in node.iterfind("m:subCommittee/m:name", MODS_NS)
        ]
        committees.append(
            {
                "authority_id": node.get("authorityId"),
                "chamber": node.get("chamber"),
                "type": node.get("type"),
                "name": names.get("authority-standard"),
                "short_name": names.get("authority-short"),
                "subcommittees": subs,
            }
        )
    members = tuple(
        {
            "bioguide_id": n.get("bioGuideId", ""),
            "role": n.get("role", ""),
            "party": n.get("party", ""),
            "state": n.get("state", ""),
            "chamber": n.get("chamber", ""),
        }
        for n in root.iterfind(".//m:congMember", MODS_NS)
        if n.get("bioGuideId")
    )
    urls = {
        _clean(u.get("displayLabel")): _clean(u.text) for u in root.iterfind(".//m:url", MODS_NS)
    }

    def year(tag: str) -> int | None:
        value = ext(tag)
        return int(value) if value and value.isdigit() else None

    return HearingRecord(
        package_id=package_id,
        title=title,
        date_issued=_clean(root.findtext(".//m:originInfo/m:dateIssued", namespaces=MODS_NS))
        or None,
        held_date=ext("heldDate"),
        congress=year("congress"),
        session=year("session"),
        chamber=ext("chamber"),
        committees=tuple(committees),
        members=members,
        witnesses=tuple(
            _clean(w.text) for w in root.iterfind(".//m:witness", MODS_NS) if _clean(w.text)
        ),
        detail_url=urls.get("Content Detail"),
        html_url=urls.get("HTML rendition"),
        pdf_url=urls.get("PDF rendition"),
        serial=ext("preferredCitation"),
        text_sha256=hashlib.sha256(html).hexdigest() if html else None,
        text_bytes=len(html) if html else 0,
        text_available=html is not None,
    )


def build_bundle(items: dict[str, tuple[bytes, bytes | None]]) -> bytes:
    """Deterministic zip (sorted names, fixed timestamps) so a rerun has the same checksum."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as bundle:
        for package in sorted(items):
            mods, html = items[package]
            for name, data in ((f"{package}/mods.xml", mods), (f"{package}/{package}.htm", html)):
                if data is None:
                    continue
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                bundle.writestr(info, data)
    return buf.getvalue()


class GovInfoHearingsConnector:
    """10-stage Connector for GovInfo committee hearings (bounded pilot)."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        year: int = 2024,
        limit: int = 25,
        packages: list[str] | None = None,
        client: GovInfoHearingsClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if year < HEARINGS.first_year or year > 2100:
            raise ValueError(f"hearing year out of range: {year} (GovInfo starts {HEARINGS.first_year})")
        if packages is None and limit < 1 or packages is None and limit > MAX_PILOT_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_PILOT_LIMIT}, got {limit}")
        self.year = year
        self.limit = limit
        self._requested = packages
        self.unavailable: list[str] = []
        self._client = client or GovInfoHearingsClient()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "hearings" / "govinfo")
        self._packages: list[str] = []
        self._items: dict[str, tuple[bytes, bytes | None]] = {}
        self._bundle = b""
        self._checksum = ""
        self._artifact_id = ""
        self._records: list[HearingRecord] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    @property
    def _key(self) -> str:
        if self._requested is None:
            return f"govinfo-hearings/{self.year}-limit-{self.limit}"
        return f"govinfo-hearings/{self.year}/{self._packages[0]}..{self._packages[-1]}"

    @property
    def _path(self) -> Path:
        tag = f"limit-{self.limit}" if self._requested is None else f"{self._packages[0]}-{len(self._packages)}"
        return self.retain_dir / f"chrg-{self.year}-{tag}.zip"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (self._client.sitemap_url(self.year),)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        self._packages = sorted(self._requested) if self._requested is not None else self._client.list_packages(self.year)[: self.limit]
        if not self._packages:
            raise ValueError(f"GovInfo sitemap lists no hearings for {self.year}")
        ctx.selected_ids = tuple(self._packages)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        est = self._client.estimate_bytes(len(self._packages))
        preview = storage_preview(
            [RemoteObject(url=ctx.artifact_urls[0], bytes=est)],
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
            for package in self._packages:
                try:
                    self._items[package] = self._client.fetch_package(package)
                except PackageUnavailable:  # listed, but without a record; not stored, so the next run asks again
                    self.unavailable.append(package)
        finally:
            if self._owns_client:
                self._client.close()
        if not self._items:
            raise PackageUnavailable(f"GovInfo serves no MODS record for any of {self.unavailable[:5]}")
        self._bundle = build_bundle(self._items)
        self._checksum = hashlib.sha256(self._bundle).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        dest = retained_path(self._path, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._bundle)
        reg = register_artifact(
            SOURCE_ID,
            ctx.artifact_urls[0],
            str(dest),
            self._key,
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._bundle),
            content_type="application/zip",
            metadata={"year": self.year, "packages": len(self._items)},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._records = [parse_mods(m, h) for m, h in (self._items[p] for p in sorted(self._items))]
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        wrong = [r.package_id for r in self._records if r.package_id not in self._items]
        if wrong:
            raise ValueError(f"MODS identifier does not match requested package: {wrong[:3]}")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID, mode="backfill", parameters={"year": self.year, "packages": len(self._items), "unavailable": self.unavailable}
        )
        self._run.__enter__()
        inserted = updated = 0
        with connect() as conn:
            with conn.cursor() as cur:
                for rec in self._records:
                    published = None
                    if rec.date_issued:
                        try:
                            published = datetime.fromisoformat(rec.date_issued).replace(
                                tzinfo=UTC
                            )
                        except ValueError:
                            published = None
                    row = cur.execute(
                        "INSERT INTO core.document "
                        "(document_type, source_key, title, published_at, canonical_url, "
                        "checksum_sha256, artifact_id, congress, source_member, metadata) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (document_type, source_key) DO UPDATE SET "
                        "title = EXCLUDED.title, published_at = EXCLUDED.published_at, "
                        "canonical_url = EXCLUDED.canonical_url, "
                        "checksum_sha256 = EXCLUDED.checksum_sha256, "
                        "artifact_id = EXCLUDED.artifact_id, metadata = EXCLUDED.metadata "
                        "RETURNING (xmax = 0) AS inserted",
                        (
                            DOCUMENT_TYPE,
                            rec.package_id,
                            rec.title or rec.package_id,
                            published,
                            rec.detail_url or rec.html_url,
                            rec.text_sha256,
                            self._artifact_id,
                            rec.congress,
                            f"{rec.package_id}/mods.xml",
                            Jsonb(
                                {
                                    "source": SOURCE_ID,
                                    "package_id": rec.package_id,
                                    "chamber": rec.chamber,
                                    "session": rec.session,
                                    "date_issued": rec.date_issued,
                                    "held_date": rec.held_date,
                                    "serial": rec.serial,
                                    "committees": list(rec.committees),
                                    "roster_members": list(rec.members),
                                    "witnesses_raw": list(rec.witnesses),
                                    "html_url": rec.html_url,
                                    "pdf_url": rec.pdf_url,
                                    "text_available": rec.text_available,
                                    "text_bytes": rec.text_bytes,
                                    "bundle_member_text": f"{rec.package_id}/{rec.package_id}.htm",
                                }
                            ),
                        ),
                    ).fetchone()
                    if row["inserted"]:
                        inserted += 1
                    else:
                        updated += 1
                register_artifact(
                    SOURCE_ID,
                    ctx.artifact_urls[0],
                    str(retained_path(self._path, self._checksum)),
                    self._key,
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._bundle),
                    content_type="application/zip",
                    metadata={"year": self.year, "packages": len(self._items)},
                    conn=conn,
                )
            conn.commit()
        self.result = {
            "year": self.year,
            "hearings_parsed": len(self._records),
            "without_text": sum(1 for r in self._records if not r.text_available),
            "unavailable": self.unavailable,
            "roster_members": sum(len(r.members) for r in self._records),
            "documents_inserted": inserted,
            "documents_updated": updated,
            "artifact_id": self._artifact_id,
        }
        self._run.record_count = len(self._records)
        self._run.record_target(
            "core.document", f"govinfo-hearings:{self.year}", inserted=inserted, updated=updated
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


def backfill_year(year: int, *, batch: int = 100, client: GovInfoHearingsClient | None = None, retain_dir: Path | None = None) -> dict[str, Any]:
    """Load every hearing GovInfo lists for the year that is not held yet, a batch at a time; a stopped run carries on."""
    from .connector import run_connector

    shared = client or GovInfoHearingsClient()
    result: dict[str, Any] = {"year": year, "loaded": 0, "without_text": 0, "unavailable": []}
    try:
        listed = retain_list(shared, SOURCE_ID, year, retain_dir or Path(settings.data_root) / "hearings" / "govinfo")
        todo = missing(DOCUMENT_TYPE, listed)
        for at in range(0, len(todo), batch):
            part = todo[at:at + batch]
            connector = GovInfoHearingsConnector(year=year, packages=part, client=shared, retain_dir=retain_dir)
            try:
                run_connector(connector)
            except PackageUnavailable:
                if len(part) > OUTAGE_THRESHOLD:
                    raise  # a whole batch without a record is an outage
            result["unavailable"] += connector.unavailable
            result["loaded"] += connector.result.get("hearings_parsed", 0)
            result["without_text"] += connector.result.get("without_text", 0)
    finally:
        if client is None:
            shared.close()
    return result | {"listed": len(listed), "held_before": len(listed) - len(todo)}
