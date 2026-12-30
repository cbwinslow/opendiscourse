"""Portable GovInfo Congressional Record Connector (``govinfo.congressional_record``, Phase 8C).

Downloads whole daily issue zips (no API key) from GovInfo into ``DATA_ROOT`` byte for
byte, registers each as an artifact with SHA-256, and stores one ``core.document``
(``document_type = 'govinfo_crec_granule'``) per granule (a speech, a section of
proceedings, an extension of remarks, a Daily Digest part) from the issue's MODS.

Speakers are kept as official BioGuide ids (``congMember@bioGuideId``) and resolved to
``core.person`` only through ``core.person_identifier`` in the marts; names are never
matched. Bill references carry congress, type and number as printed by GPO.
"""

from __future__ import annotations

import hashlib
import html
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO
from xml.etree import ElementTree

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.govinfo_record import UNLISTED, GovInfoRecordClient, issues_in
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .bill_chunks import _split_text, estimate_tokens
from .connector import ConnectorContext

SOURCE_ID = "govinfo.congressional_record"
DOCUMENT_TYPE = "govinfo_crec_granule"
CAPACITY_RESERVE_BYTES = 2 * GiB
MAX_PILOT_ISSUES = 5
NS = "{http://www.loc.gov/mods/v3}"
_WS = re.compile(r"\s+")
_NUMBER = re.compile(rb"Volume (\d+),? (?:Number|Issue) (\d+)")
_ACCESS_ID = re.compile(r"^CREC-\d{4}-\d{2}-\d{2}-")


@dataclass(frozen=True)
class Granule:
    """One Congressional Record granule parsed from the issue MODS."""

    issue: str
    access_id: str
    title: str
    granule_class: str | None
    sub_class: str | None
    chamber: str | None
    granule_date: str | None
    citation: str | None
    page_start: str | None
    page_end: str | None
    detail_url: str | None
    html_url: str | None
    pdf_url: str | None
    speakers: tuple[dict[str, str], ...]
    bills: tuple[dict[str, str], ...]
    congress: int | None
    html_member: str | None
    html_sha256: str | None
    html_bytes: int
    text: str = ""


def _t(text: str | None) -> str:
    return _WS.sub(" ", text or "").strip()


_TAGS = re.compile(r"<[^>]+>")


def html_to_text(raw: bytes) -> str:
    """Plain text of a GovInfo granule page (a ``<pre>`` block); keeps line breaks and page markers."""
    text = html.unescape(_TAGS.sub("", raw.decode("utf-8", errors="replace"))).replace("\x00", "")
    return "\n".join(line.rstrip() for line in text.splitlines()).strip()


def printed_number(package: Path | BinaryIO) -> dict[str, int]:
    """Volume and number that GPO prints above each text of an issue; empty when no text has them."""
    with zipfile.ZipFile(package) as z:
        for name in z.namelist():
            if name.endswith(".htm") and (match := _NUMBER.search(z.open(name).read(3000))):
                return {"volume": int(match[1]), "number": int(match[2])}
    return {}


def slim_zip(content: bytes) -> bytes:
    """Rebuild an issue zip without the PDF renditions (about 99% of its bytes); text and metadata stay."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            if not info.filename.lower().endswith(".pdf"):
                dst.writestr(info, src.read(info), zipfile.ZIP_DEFLATED)
    return out.getvalue()


def parse_issue(issue: str, content: bytes, *, with_text: bool = False) -> list[Granule]:
    """Parse one issue zip into granules; raises ValueError if it is not a CREC issue."""
    try:
        bundle = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ValueError(f"{issue}: not a zip archive") from exc
    names = bundle.namelist()
    mods_name = next((n for n in names if PurePosixPath(n).name == "mods.xml"), None)
    if mods_name is None:
        raise ValueError(f"{issue}: issue zip has no mods.xml")
    try:
        root = ElementTree.fromstring(bundle.read(mods_name))
    except ElementTree.ParseError as exc:
        raise ValueError(f"{issue}: unparseable mods.xml: {exc}") from exc
    html_members = {PurePosixPath(n).stem: n for n in names if n.endswith(".htm")}
    out: list[Granule] = []
    for item in root.iterfind(f"{NS}relatedItem"):
        access_id = _t(item.findtext(f".//{NS}extension/{NS}accessId"))
        if not access_id:
            continue
        urls = {
            _t(u.get("displayLabel")): _t(u.text) for u in item.iterfind(f"{NS}location/{NS}url")
        }
        speakers = tuple(
            {
                "bioguide_id": m.get("bioGuideId", ""),
                "role": m.get("role", ""),
                "party": m.get("party", ""),
                "state": m.get("state", ""),
                "chamber": m.get("chamber", ""),
            }
            for m in item.iter(f"{NS}congMember")
            if m.get("bioGuideId")
        )
        bills = tuple(
            {
                "congress": b.get("congress", ""),
                "type": b.get("type", ""),
                "number": b.get("number", ""),
                "context": b.get("context", ""),
            }
            for b in item.iter(f"{NS}bill")
            if b.get("type") and b.get("number")
        )
        member = html_members.get(access_id)
        html_raw = bundle.read(member) if member else None
        congress = next(
            (int(m.get("congress")) for m in item.iter(f"{NS}congMember") if m.get("congress")),
            None,
        )
        out.append(
            Granule(
                issue=issue,
                access_id=access_id,
                title=_t(item.findtext(f"{NS}titleInfo/{NS}title")),
                granule_class=_t(item.findtext(f".//{NS}granuleClass")) or None,
                sub_class=_t(item.findtext(f".//{NS}subGranuleClass")) or None,
                chamber=_t(item.findtext(f".//{NS}extension/{NS}chamber")) or None,
                granule_date=_t(item.findtext(f".//{NS}granuleDate")) or None,
                citation=_t(item.findtext(f"{NS}identifier[@type='preferred citation']")) or None,
                page_start=_t(item.findtext(f".//{NS}part/{NS}extent/{NS}start")) or None,
                page_end=_t(item.findtext(f".//{NS}part/{NS}extent/{NS}end")) or None,
                detail_url=urls.get("Content Detail") or None,
                html_url=urls.get("HTML rendition") or None,
                pdf_url=urls.get("PDF rendition") or None,
                speakers=speakers,
                bills=bills,
                congress=congress,
                html_member=member,
                html_sha256=hashlib.sha256(html_raw).hexdigest() if html_raw else None,
                html_bytes=len(html_raw) if html_raw else 0,
                text=html_to_text(html_raw) if (with_text and html_raw) else "",
            )
        )
    return out


class GovInfoRecordConnector:
    """10-stage Connector for GovInfo Congressional Record daily issues (bounded pilot)."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        year: int = 2024,
        limit: int = 1,
        client: GovInfoRecordClient | None = None,
        retain_dir: Path | None = None,
        issues: list[str] | None = None,
        slim: bool = False,
        with_text: bool = False,
        max_issues: int = MAX_PILOT_ISSUES,
    ) -> None:
        if year < 1994 or year > 2100:
            raise ValueError(f"Congressional Record year out of range: {year}")
        if limit < 1 or limit > max_issues:
            raise ValueError(f"limit must be between 1 and {max_issues}, got {limit}")
        self.year = year
        self.limit = limit
        self._explicit = issues
        self.slim, self.with_text = slim, with_text
        self._retained: dict[str, bytes] = {}
        self._original: dict[str, tuple[str, int]] = {}
        self._client = client or GovInfoRecordClient()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (
            Path(settings.data_root) / "congressional_record" / "govinfo"
        )
        self._issues: list[str] = []
        self._content: dict[str, bytes] = {}
        self._checksums: dict[str, str] = {}
        self._artifact_ids: dict[str, str] = {}
        self._granules: list[Granule] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def _path(self, issue: str) -> Path:
        return self.retain_dir / str(self.year) / f"{issue}.zip"

    def _artifact_meta(self, issue: str) -> dict[str, Any]:
        meta: dict[str, Any] = {"issue": issue, "year": self.year, **printed_number(io.BytesIO(self._retained[issue]))}
        if self.slim:  # PDFs omitted; the publisher's original bytes are identified, not kept
            meta.update(retention="text_only_no_pdf", original_sha256=self._original[issue][0], original_bytes=self._original[issue][1])
        return meta

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (self._client.sitemap_url(self.year),)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        self._issues = list(self._explicit) if self._explicit else self._client.list_issues(self.year)[: self.limit]
        if not self._issues:
            raise ValueError(f"GovInfo sitemap lists no Congressional Record issues for {self.year}")
        ctx.selected_ids = tuple(self._issues)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [
                RemoteObject(url=self._client.issue_url(i), bytes=self._client.estimate_bytes(1))
                for i in self._issues
            ],
            raw_path=self.retain_dir,
            stage_multiplier=0.0,
            database_multiplier=0.5,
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
            for issue in self._issues:
                self._content[issue] = self._client.fetch_issue(issue)
                original = hashlib.sha256(self._content[issue]).hexdigest()
                self._original[issue] = (original, len(self._content[issue]))
                self._retained[issue] = slim_zip(self._content[issue]) if self.slim else self._content[issue]
                self._checksums[issue] = hashlib.sha256(self._retained[issue]).hexdigest()
        finally:
            if self._owns_client:
                self._client.close()
        ctx.checksums = tuple(self._checksums[i] for i in self._issues)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        for issue in self._issues:
            dest = retained_path(self._path(issue), self._checksums[issue])
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                dest.write_bytes(self._retained[issue])
            reg = register_artifact(
                SOURCE_ID,
                self._client.issue_url(issue),
                str(dest),
                f"govinfo-crec/{issue}",
                status="downloaded",
                checksum_sha256=self._checksums[issue],
                bytes_downloaded=len(self._retained[issue]),
                content_type="application/zip",
                metadata=self._artifact_meta(issue),
            )
            self._artifact_ids[issue] = (
                str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
            )
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        for issue in self._issues:
            self._granules.extend(parse_issue(issue, self._content[issue], with_text=self.with_text))
            if self.slim:  # keep memory flat across a batch: the issue bytes are no longer needed
                self._content[issue] = b""
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self._granules:
            raise ValueError("no Congressional Record granules were parsed")
        for g in self._granules:
            # Publisher fact (verified 2026-12-20): a package can carry granules dated a few
            # days later (CREC-1995-12-30 holds CREC-1996-01-03-pt2-* items). The granule's
            # identity is its own access id, so require only the CREC-YYYY-MM-DD- shape.
            if not _ACCESS_ID.match(g.access_id):
                raise ValueError(f"granule {g.access_id} does not look like a CREC id (issue {g.issue})")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID, mode="backfill", parameters={"year": self.year, "limit": self.limit}
        )
        self._run.__enter__()
        inserted = updated = repeated = chunks_written = 0
        with connect() as conn:
            with conn.cursor() as cur:
                for g in self._granules:
                    published = None
                    if g.granule_date:
                        try:
                            published = datetime.fromisoformat(g.granule_date).replace(tzinfo=UTC)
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
                        "artifact_id = EXCLUDED.artifact_id, congress = EXCLUDED.congress, "
                        "source_member = EXCLUDED.source_member, metadata = EXCLUDED.metadata "
                        # Two issues of one day can print the same page, apart from the issue number above it; the fuller one stays.
                        "WHERE core.document.metadata->>'issue' IS NOT DISTINCT FROM EXCLUDED.metadata->>'issue' "
                        # Without its text it must not stand above the stored text of the other issue.
                        "OR ((EXCLUDED.metadata->>'html_bytes')::int > coalesce((core.document.metadata->>'html_bytes')::int, 0) "
                        "AND (%s OR NOT EXISTS (SELECT 1 FROM core.document_chunk c WHERE c.document_id = core.document.document_id))) "
                        "RETURNING (xmax = 0) AS inserted, document_id",
                        (
                            DOCUMENT_TYPE,
                            g.access_id,
                            g.title or g.access_id,
                            published,
                            g.detail_url or g.html_url,
                            g.html_sha256,
                            self._artifact_ids[g.issue],
                            g.congress,
                            g.html_member,
                            Jsonb(
                                {
                                    "source": SOURCE_ID,
                                    "issue": g.issue,
                                    "granule_class": g.granule_class,
                                    "sub_class": g.sub_class,
                                    "chamber": g.chamber,
                                    "granule_date": g.granule_date,
                                    "citation": g.citation,
                                    "page_start": g.page_start,
                                    "page_end": g.page_end,
                                    "speakers": list(g.speakers),
                                    "bill_references": list(g.bills),
                                    "html_url": g.html_url,
                                    "pdf_url": g.pdf_url,
                                    "html_bytes": g.html_bytes,
                                }
                            ),
                            bool(g.text),
                        ),
                    ).fetchone()
                    if row is None:
                        repeated += 1
                        continue
                    if row["inserted"]:
                        inserted += 1
                    else:
                        updated += 1
                    if g.text:
                        chunks_written += self._write_chunks(cur, row["document_id"], g.text)
                for issue in self._issues:
                    register_artifact(
                        SOURCE_ID,
                        self._client.issue_url(issue),
                        str(retained_path(self._path(issue), self._checksums[issue])),
                        f"govinfo-crec/{issue}",
                        status="loaded",
                        checksum_sha256=self._checksums[issue],
                        bytes_downloaded=len(self._retained[issue]),
                        content_type="application/zip",
                        metadata=self._artifact_meta(issue),
                        conn=conn,
                    )
            conn.commit()
        self.result = {
            "year": self.year,
            "issues": list(self._issues),
            "granules_parsed": len(self._granules),
            "granules_with_speakers": sum(1 for g in self._granules if g.speakers),
            "bill_references": sum(len(g.bills) for g in self._granules),
            "documents_inserted": inserted,
            "documents_updated": updated,
            "pages_of_the_other_issue_kept": repeated,
            "chunks_written": chunks_written,
            "artifact_ids": dict(self._artifact_ids),
        }
        self._run.record_count = len(self._granules)
        self._run.record_target(
            "core.document", f"govinfo-crec:{self.year}", inserted=inserted, updated=updated
        )
        return ctx

    @staticmethod
    def _write_chunks(cur: Any, document_id: Any, text: str) -> int:
        """Replace one granule's derived chunks (about 350 words, 40 overlap); the text is the retained HTML."""
        cur.execute("DELETE FROM core.document_chunk WHERE document_id = %s", (document_id,))
        rows = []
        for ordinal, (piece, start, end) in enumerate(_split_text(text, 350, 40)):
            rows.append((document_id, ordinal, piece, estimate_tokens(piece), hashlib.sha256(piece.encode()).hexdigest(), Jsonb({"char_start": start, "char_end": end})))
        cur.executemany(
            "INSERT INTO core.document_chunk (document_id, ordinal, text, token_count, checksum_sha256, metadata) "
            "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            rows,
        )
        return len(rows)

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


def _retain_list(client: GovInfoRecordClient, year: int, retain_dir: Path) -> list[str]:
    """Keep the publisher's list of the year, so that a check can compare it with what is loaded, and return its issues."""
    listing = client.sitemap(year)
    issues, checksum = issues_in(listing), hashlib.sha256(listing).hexdigest()
    path = retained_path(retain_dir / str(year) / f"CREC_{year}_sitemap.xml", checksum)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(listing)
    register_artifact(
        SOURCE_ID, client.sitemap_url(year), str(path), f"govinfo-crec-list/{year}", status="loaded", checksum_sha256=checksum,
        bytes_downloaded=len(listing), content_type="application/xml", metadata={"year": year, "issues": issues})
    return issues


def _number_held_issues(year: int) -> None:
    """Note the printed volume and number of the year's issues that were loaded before these were kept. Reads our own files only."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT artifact_id, local_path FROM ingest.current_artifact WHERE dataset_id = %s AND status = 'loaded' "
            "AND artifact_key LIKE 'govinfo-crec/%%' AND metadata->>'year' = %s AND NOT metadata ? 'number'", (SOURCE_ID, str(year))).fetchall()
        for row in rows:
            if found := printed_number(Path(row["local_path"])):
                conn.execute("UPDATE ingest.artifact SET metadata = metadata || %s WHERE artifact_id = %s", (Jsonb(found), row["artifact_id"]))
        conn.commit()


def backfill(
    from_year: int,
    to_year: int,
    *,
    batch: int = 6,
    client: GovInfoRecordClient | None = None,
    retain_dir: Path | None = None,
) -> dict[str, Any]:
    """Load every Congressional Record issue for ``from_year``..``to_year``; resumable, text-only retention.

    Issues already loaded (artifact status ``loaded``) are skipped, so a rerun picks up where it stopped.
    PDFs are not kept (the publisher's checksum and size are recorded); text and metadata are.
    """
    from ..repositories.artifacts import get_current_artifact
    from .connector import run_connector

    shared = client or GovInfoRecordClient()
    totals = {"issues_loaded": 0, "issues_skipped": 0, "granules": 0, "chunks": 0, "years": {}}
    try:
        for year in range(from_year, to_year + 1):
            todo = []
            listed = _retain_list(shared, year, retain_dir or Path(settings.data_root) / "congressional_record" / "govinfo")
            for issue in sorted({*listed, *(name for name in UNLISTED if name.startswith(f"CREC-{year}-"))}):
                art = get_current_artifact(f"govinfo-crec/{issue}", dataset_id=SOURCE_ID)
                if art and art.get("status") == "loaded":
                    totals["issues_skipped"] += 1
                else:
                    todo.append(issue)
            done = 0
            for i in range(0, len(todo), batch):
                part = todo[i : i + batch]
                connector = GovInfoRecordConnector(
                    year=year, limit=len(part), client=shared, retain_dir=retain_dir,
                    issues=part, slim=True, with_text=True, max_issues=max(batch, len(part)),
                )
                run_connector(connector)
                done += len(part)
                totals["granules"] += connector.result["granules_parsed"]
                totals["chunks"] += connector.result["chunks_written"]
            _number_held_issues(year)
            totals["issues_loaded"] += done
            totals["years"][year] = done
    finally:
        if client is None:
            shared.close()
    return totals
