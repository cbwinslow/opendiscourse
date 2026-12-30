"""Portable GovInfo package-collection Connector (``govinfo.collection``).

Loads committee reports (CRPT), public laws (PLAW) and congressional documents (CDOC):
the records that show what Congress did with a bill; and bill text (BILLS) that GovInfo has not as bulk XML. Listing comes from GovInfo's public
per-year sitemap; each package contributes its MODS record and text rendition (no API key).
Both are retained verbatim in a deterministic zip bundle in ``DATA_ROOT`` with SHA-256, one
``core.document`` is stored per package (``document_type`` ``govinfo_crpt`` / ``govinfo_plaw``
/ ``govinfo_cdoc`` / ``govinfo_bill_html``), and the text is split into ``core.document_chunk`` rows for search.

Bills are linked only by the congress/type/number GovInfo writes in MODS ``<bill>``
elements; a bill text is linked in ``core.bill_document`` by the same three fields of its own record.
Nothing is matched by title or name. Committee rosters keep GovInfo's own
BioGuide ids; people are never name-matched.
"""

from __future__ import annotations

import hashlib
import html
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.govinfo_collection import (
    COLLECTIONS,
    GovInfoCollectionClient,
    PackageUnavailable,
    packages_in,
)
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .bill_chunks import _split_text, estimate_tokens
from .connector import ConnectorContext
from .govinfo_record import html_to_text

SOURCE_ID = "govinfo.collection"
CAPACITY_RESERVE_BYTES = 1 * GiB
OUTAGE_THRESHOLD = 10
XML_CONGRESS = 113  # GovInfo's bulk XML of bill texts starts here
MOST_WITHOUT_XML = 40  # texts a year may lack XML without a doubt that sync-bill-text has finished (at most 22 did, 0.2%, in 2013-2026)
XML_LAG = timedelta(days=14)  # a text younger than this may still get its XML
MAX_PACKAGES_PER_RUN = 400  # one batch; a whole year is loaded as several batches by backfill()
MODS_NS = {"m": "http://www.loc.gov/mods/v3"}
_WS = re.compile(r"\s+")
#: GovInfo names a bill text by congress, type, number, volume (only when printed in parts) and version.
_BILL_PACKAGE = re.compile(r"BILLS-(?P<congress>\d+)(?P<docClass>hr|s|hjres|sjres|hconres|sconres|hres|sres)(?P<billNumber>\d+)(?:v\d+)?(?P<billVersion>[a-z]+)")
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)


def _clean(text: str | None) -> str:
    return _WS.sub(" ", text or "").strip()


@dataclass(frozen=True)
class CollectionRecord:
    """One parsed GovInfo package."""

    package_id: str
    collection: str
    title: str
    date_issued: str | None
    congress: int | None
    session: int | None
    chamber: str | None
    doc_class: str | None
    number: str | None
    bills: tuple[dict[str, str], ...]
    associated_bills: tuple[str, ...]
    legislative_history: str | None
    statute_volume: str | None
    statute_pages: str | None
    is_conference_report: bool | None
    committees: tuple[dict[str, Any], ...]
    members: tuple[dict[str, str], ...]
    president: dict[str, str] | None
    detail_url: str | None
    text_sha256: str | None
    text_bytes: int
    bill_type: str | None = None
    bill_number: str | None = None
    version_code: str | None = None


def parse_mods(mods: bytes, text: bytes | None, collection: str) -> CollectionRecord:
    """Parse one MODS record; raises ValueError when it is not a package of ``collection``."""
    try:
        root = ElementTree.fromstring(mods)
    except ElementTree.ParseError as exc:
        raise ValueError(f"unparseable {collection} MODS: {exc}") from exc
    package_id = _clean(root.findtext(".//m:recordIdentifier", namespaces=MODS_NS)) or _clean(
        root.findtext(".//m:extension/m:accessId", namespaces=MODS_NS)
    )
    if not package_id.startswith(f"{collection}-"):
        raise ValueError(f"MODS recordIdentifier is not a {collection} package: {package_id!r}")

    named = _BILL_PACKAGE.fullmatch(package_id)
    from_name = named.groupdict() if named else {}

    def ext(tag: str) -> str | None:
        # A few records, such as BILLS-108hr10v1rh, leave these out; the package name states them.
        return _clean(root.findtext(f"m:extension/m:{tag}", namespaces=MODS_NS)) or from_name.get(tag)

    def num(value: str | None) -> int | None:
        return int(value) if value and value.isdigit() else None

    bills, seen = [], set()
    for node in root.iterfind(".//m:bill", MODS_NS):
        row = {k: node.get(k, "") for k in ("congress", "type", "number", "context", "priority")}
        key = (row["congress"], row["type"], row["number"], row["context"])
        if row["type"] and row["number"] and key not in seen:
            seen.add(key)
            bills.append(row)
    assoc = tuple(dict.fromkeys(_clean(n.text) for n in root.iterfind(".//m:associatedBills", MODS_NS) if _clean(n.text)))
    history = root.findtext(".//m:legislativeHistory", namespaces=MODS_NS)
    history = _clean(html.unescape(_BR.sub("\n", html.unescape(history)))) if history else None
    statute = root.find(".//m:statuteAtLarge", MODS_NS)
    pages = statute.find("m:pages", MODS_NS) if statute is not None else None
    committees = []
    for node in root.iterfind(".//m:congCommittee", MODS_NS):
        names = {n.get("type", ""): _clean("".join(n.itertext())) for n in node.iterfind("m:name", MODS_NS)}
        committees.append(
            {
                "authority_id": node.get("authorityId"),
                "chamber": node.get("chamber"),
                "name": names.get("authority-standard"),
                "short_name": names.get("authority-short"),
            }
        )
    members = tuple(
        {"bioguide_id": n.get("bioGuideId", ""), "role": n.get("role", ""), "party": n.get("party", ""), "state": n.get("state", "")}
        for n in root.iterfind(".//m:congMember", MODS_NS)
        if n.get("bioGuideId")
    )
    pres = root.find(".//m:president", MODS_NS)
    president = None
    if pres is not None:
        full = pres.find("m:name[@type='authority-fnf']", MODS_NS)
        president = {"id": pres.get("id", ""), "party": pres.get("party", ""), "name": _clean(full.text if full is not None else "")}
    conf = ext("isConferenceReport")
    urls = {_clean(u.get("displayLabel")): _clean(u.text) for u in root.iterfind(".//m:url", MODS_NS)}
    is_bill = collection == "BILLS"
    if is_bill and not (ext("congress") and ext("docClass") and ext("billNumber") and ext("billVersion")):
        raise ValueError(f"{package_id}: MODS lacks the congress, type, number or version of the bill")
    return CollectionRecord(
        package_id=package_id,
        collection=collection,
        title=_clean(root.findtext("m:titleInfo/m:title", namespaces=MODS_NS)),
        date_issued=_clean(root.findtext(".//m:originInfo/m:dateIssued", namespaces=MODS_NS)) or None,
        congress=num(ext("congress")),
        session=num(ext("session")),
        chamber=ext("chamber"),
        doc_class=ext("docClass"),
        number=_clean(root.findtext("m:extension/m:number", namespaces=MODS_NS))
        or _clean(root.findtext(".//m:partNumber", namespaces=MODS_NS))
        or None,
        bills=tuple(bills),
        associated_bills=assoc,
        legislative_history=history,
        statute_volume=statute.get("volume") if statute is not None else None,
        statute_pages=pages.get("pages") if pages is not None else None,
        is_conference_report=None if conf is None else conf.lower() == "true",
        committees=tuple(committees),
        members=members,
        president=president,
        detail_url=urls.get("Content Detail"),
        text_sha256=hashlib.sha256(text).hexdigest() if text else None,
        text_bytes=len(text) if text else 0,
        bill_type=(ext("docClass") or "").lower() if is_bill else None,
        bill_number=ext("billNumber") if is_bill else None,
        version_code=ext("billVersion") if is_bill else None,
    )


def build_bundle(items: dict[str, tuple[bytes, bytes | None]], text_name: str) -> bytes:
    """Deterministic zip (sorted names, fixed timestamps) so a rerun has the same checksum."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as bundle:
        for package in sorted(items):
            mods, text = items[package]
            for name, data in ((f"{package}/mods.xml", mods), (f"{package}/{text_name.format(package=package)}", text)):
                if data is None:
                    continue
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                bundle.writestr(info, data)
    return buf.getvalue()


class GovInfoCollectionConnector:
    """10-stage Connector for one batch of packages from a GovInfo collection."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        collection: str,
        year: int,
        packages: list[str] | None = None,
        limit: int = MAX_PACKAGES_PER_RUN,
        client: GovInfoCollectionClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if collection not in COLLECTIONS:
            raise ValueError(f"unsupported GovInfo collection {collection!r}; use one of {sorted(COLLECTIONS)}")
        self.spec = COLLECTIONS[collection]
        if year < self.spec.first_year or year > 2100:
            raise ValueError(f"{collection} year out of range: {year} (publisher starts {self.spec.first_year})")
        if limit < 1 or limit > MAX_PACKAGES_PER_RUN:
            raise ValueError(f"limit must be between 1 and {MAX_PACKAGES_PER_RUN}, got {limit}")
        self.collection = collection
        self.year = year
        self.limit = limit
        self._requested = packages
        self._client = client or GovInfoCollectionClient(collection)
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "govinfo" / collection.lower())
        self._packages: list[str] = []
        self._items: dict[str, tuple[bytes, bytes | None]] = {}
        self._bundle = b""
        self._checksum = ""
        self._artifact_id = ""
        self._records: list[CollectionRecord] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}
        self.unavailable: list[str] = []

    @property
    def _key(self) -> str:
        return f"govinfo-{self.collection.lower()}/{self.year}/{self._packages[0]}..{self._packages[-1]}"

    @property
    def _path(self) -> Path:
        return self.retain_dir / f"{self.collection.lower()}-{self.year}-{self._packages[0]}-{len(self._packages)}.zip"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (self._client.sitemap_url(self.year),)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        listed = self._requested if self._requested is not None else self._client.list_packages(self.year)
        self._packages = sorted(listed)[: self.limit]
        if not self._packages:
            raise ValueError(f"GovInfo sitemap lists no {self.collection} packages for {self.year}")
        ctx.selected_ids = tuple(self._packages)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(url=ctx.artifact_urls[0], bytes=self._client.estimate_bytes(len(self._packages)))],
            raw_path=self.retain_dir,
            stage_multiplier=0.0,
            database_multiplier=1.5,
            reserve_bytes=CAPACITY_RESERVE_BYTES,
        )
        if not preview["approved"]:
            raise RuntimeError(
                f"capacity gate: {preview['reason']} for {preview['path']} "
                f"(need {preview['peak_required_bytes']} bytes, {preview['filesystem_free_bytes']} free)"
            )
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        try:
            for package in self._packages:
                try:
                    self._items[package] = self._client.fetch_package(package)
                except PackageUnavailable:
                    # Not stored, so the next backfill asks for it again.
                    self.unavailable.append(package)
        finally:
            if self._owns_client:
                self._client.close()
        if not self._items:
            raise PackageUnavailable(f"GovInfo serves no MODS record for any of {self.unavailable[:5]}")
        self._bundle = build_bundle(self._items, self.spec.text_name)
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
            metadata={"collection": self.collection, "year": self.year, "packages": len(self._items)},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._records = [parse_mods(m, t, self.collection) for m, t in (self._items[p] for p in sorted(self._items))]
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
            SOURCE_ID, mode="backfill", parameters={"collection": self.collection, "year": self.year, "packages": len(self._items), "unavailable": self.unavailable}
        )
        self._run.__enter__()
        inserted = updated = chunks = linked = 0
        with connect() as conn:
            with conn.cursor() as cur:
                for rec in self._records:
                    published = None
                    if rec.date_issued:
                        try:
                            published = datetime.fromisoformat(rec.date_issued).replace(tzinfo=UTC)
                        except ValueError:
                            published = None
                    row = cur.execute(
                        "INSERT INTO core.document "
                        "(document_type, source_key, title, published_at, canonical_url, "
                        "checksum_sha256, artifact_id, congress, bill_type, bill_number, version_code, source_member, metadata) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (document_type, source_key) DO UPDATE SET "
                        "title = EXCLUDED.title, published_at = EXCLUDED.published_at, "
                        "canonical_url = EXCLUDED.canonical_url, checksum_sha256 = EXCLUDED.checksum_sha256, "
                        "artifact_id = EXCLUDED.artifact_id, metadata = EXCLUDED.metadata "
                        "RETURNING document_id, (xmax = 0) AS inserted",
                        (
                            self.spec.document_type,
                            rec.package_id,
                            rec.title or rec.package_id,
                            published,
                            rec.detail_url,
                            rec.text_sha256,
                            self._artifact_id,
                            rec.congress,
                            rec.bill_type,
                            rec.bill_number,
                            rec.version_code,
                            f"{rec.package_id}/mods.xml",
                            Jsonb(
                                {
                                    "source": SOURCE_ID,
                                    "collection": rec.collection,
                                    "package_id": rec.package_id,
                                    "session": rec.session,
                                    "chamber": rec.chamber,
                                    "doc_class": rec.doc_class,
                                    "number": rec.number,
                                    "date_issued": rec.date_issued,
                                    "bills": list(rec.bills),
                                    "associated_bills": list(rec.associated_bills),
                                    "legislative_history": rec.legislative_history,
                                    "statute_at_large": {"volume": rec.statute_volume, "pages": rec.statute_pages},
                                    "is_conference_report": rec.is_conference_report,
                                    "committees": list(rec.committees),
                                    "members": list(rec.members),
                                    "president": rec.president,
                                    "text_available": rec.text_bytes > 0,
                                    "text_bytes": rec.text_bytes,
                                    "bundle_member_mods": f"{rec.package_id}/mods.xml",
                                }
                            ),
                        ),
                    ).fetchone()
                    if row["inserted"]:
                        inserted += 1
                    else:
                        updated += 1
                    if rec.bill_type:
                        linked += cur.execute(
                            "INSERT INTO core.bill_document (bill_id, document_id, relation) "
                            "SELECT bill_id, %s, 'text' FROM core.bill WHERE jurisdiction = 'us' "
                            "AND legislative_session = %s AND bill_type = %s AND bill_number = %s "
                            "ON CONFLICT DO NOTHING",
                            (row["document_id"], str(rec.congress), rec.bill_type, rec.bill_number),
                        ).rowcount
                    raw = self._items[rec.package_id][1]
                    if raw:
                        chunks += self._write_chunks(cur, row["document_id"], html_to_text(raw))
                register_artifact(
                    SOURCE_ID,
                    ctx.artifact_urls[0],
                    str(retained_path(self._path, self._checksum)),
                    self._key,
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._bundle),
                    content_type="application/zip",
                    metadata={"collection": self.collection, "year": self.year, "packages": len(self._items)},
                    conn=conn,
                )
            conn.commit()
        self.result = {
            "collection": self.collection,
            "year": self.year,
            "packages_parsed": len(self._records),
            "without_text": sum(1 for r in self._records if not r.text_bytes),
            "bill_references": sum(len(r.bills) for r in self._records),
            "documents_inserted": inserted,
            "documents_updated": updated,
            "bill_links_added": linked,
            "chunks_written": chunks,
            "artifact_id": self._artifact_id,
        }
        self._run.record_count = len(self._records)
        self._run.record_target(
            "core.document", f"govinfo-{self.collection.lower()}:{self.year}", inserted=inserted, updated=updated
        )
        return ctx

    @staticmethod
    def _write_chunks(cur: Any, document_id: Any, text: str) -> int:
        """Replace one package's derived chunks (about 350 words, 40 overlap); the text is the retained rendition."""
        cur.execute("DELETE FROM core.document_chunk WHERE document_id = %s", (document_id,))
        rows = [
            (document_id, i, piece, estimate_tokens(piece), hashlib.sha256(piece.encode()).hexdigest(), Jsonb({"char_start": s, "char_end": e}))
            for i, (piece, s, e) in enumerate(_split_text(text, 350, 40))
        ]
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


def retain_list(client: GovInfoCollectionClient, source_id: str, year: int, retain_dir: Path, *, changed_before: datetime | None = None) -> list[str]:
    """Keep the publisher's list of the year, which a check compares with what is loaded, and return its packages (or those changed before a moment)."""
    listing = client.sitemap(year)
    if listing is None:
        return []
    code, checksum = client.collection.code, hashlib.sha256(listing).hexdigest()
    packages = packages_in(code, listing)
    path = retained_path(retain_dir / "lists" / f"{code}_{year}_sitemap.xml", checksum)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(listing)
    register_artifact(
        source_id, client.sitemap_url(year), str(path), f"govinfo-list/{code}/{year}", status="loaded", checksum_sha256=checksum,
        bytes_downloaded=len(listing), content_type="application/xml",
        metadata={"year": year, "document_type": client.collection.document_type, "packages": packages})
    return packages if changed_before is None else packages_in(code, listing, changed_before=changed_before)


def missing(document_type: str, packages: list[str]) -> list[str]:
    """The packages that are not in ``core.document`` yet."""
    with connect() as conn:
        held = {row["source_key"] for row in conn.execute(
            "SELECT source_key FROM core.document WHERE document_type = %s AND source_key = ANY(%s)", (document_type, packages))}
    return [package for package in packages if package not in held]


def without_xml(packages: list[str]) -> list[str]:
    """The bill texts that ``sync-bill-text`` has not brought as XML.

    About one text in a hundred has no XML. When many more are absent, the XML is not loaded completely (never, for one bill
    type only, or interrupted), and taking the plain text now would store those bills twice: that is an error.
    """
    recent = {package: int(match[1]) for package in packages if (match := re.match(r"BILLS-(\d+)", package)) and int(match[1]) >= XML_CONGRESS}
    with connect() as conn:
        held = {row["package"] for row in conn.execute(
            "SELECT regexp_replace(source_member, '^.*/|\\.xml$', '', 'g') AS package FROM core.bill_text_source_record WHERE congress = ANY(%s)", (sorted(set(recent.values())),))}
    absent = recent.keys() - held
    if len(absent) > max(MOST_WITHOUT_XML, len(recent) // 50):
        congresses = sorted({recent[package] for package in absent})
        raise ValueError(f"{len(absent)} of {len(recent)} listed bill texts have no XML here, so the XML is not loaded completely; "
                         f"run `research-db sync-bill-text --congress N` for {congresses} first, then this again")
    return [package for package in packages if package not in held]


def backfill(
    collection: str,
    from_year: int,
    to_year: int,
    *,
    batch: int = 100,
    client: GovInfoCollectionClient | None = None,
    retain_dir: Path | None = None,
) -> dict[str, Any]:
    """Load every package of ``collection`` for the year range; resumable.

    Packages already in ``core.document`` are skipped, so a rerun continues where it stopped.
    Packages the sitemap lists before GovInfo serves their MODS record are reported in
    ``packages_unavailable`` and asked for again on the next run.
    """
    from .connector import run_connector

    spec = COLLECTIONS[collection]
    shared = client or GovInfoCollectionClient(collection)
    totals: dict[str, Any] = {
        "packages_loaded": 0, "packages_skipped": 0, "packages_unavailable": [], "chunks": 0, "years": {}
    }
    try:
        for year in range(max(from_year, spec.first_year), to_year + 1):
            mixed = spec.xml_since is not None and year >= spec.xml_since  # a new text may still get its XML
            listed = retain_list(shared, SOURCE_ID, year, retain_dir or Path(settings.data_root) / "govinfo" / collection.lower(),
                                 changed_before=datetime.now(UTC) - XML_LAG if mixed else None)
            todo = missing(spec.document_type, without_xml(listed) if mixed else listed)
            totals["packages_skipped"] += len(listed) - len(todo)
            unavailable: list[str] = []
            for i in range(0, len(todo), batch):
                part = todo[i : i + batch]
                connector = GovInfoCollectionConnector(
                    collection=collection, year=year, packages=part, limit=max(batch, len(part)),
                    client=shared, retain_dir=retain_dir,
                )
                try:
                    run_connector(connector)
                except PackageUnavailable:
                    if len(part) > OUTAGE_THRESHOLD:
                        raise  # a whole batch missing is an outage, not a publishing lag
                    unavailable += part
                    continue
                unavailable += connector.unavailable
                totals["chunks"] += connector.result["chunks_written"]
            loaded = len(todo) - len(unavailable)
            totals["packages_loaded"] += loaded
            totals["packages_unavailable"] += unavailable
            totals["years"][year] = {"listed": len(listed), "loaded": loaded, "unavailable": len(unavailable)}
    finally:
        if client is None:
            shared.close()
    return totals
