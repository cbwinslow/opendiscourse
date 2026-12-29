"""Load the documents of the Federal Register (1994 on) from federalregister.gov, one retained file for each day.

The publisher's own count for every day decides what is asked for: a day whose stored number differs, and the last ``RECENT_DAYS``,
because documents are corrected after they appear. The same command therefore backfills, resumes and refreshes. Full text is a later step.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from ..artifact_storage import retain_downloaded_bytes, retained_path
from ..config import settings
from ..db import connect
from ..providers.federal_register import (
    API,
    FIELDS,
    LEFT_OUT,
    FederalRegisterClient,
    FederalRegisterError,
)
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "federalregister.documents"
FIRST_YEAR = 1994
RECENT_DAYS = 45
#: Published name -> column, where the two differ.
RENAMED = {"document_type": "type", "regulations_gov_url": "regulations_dot_gov_url", "regulation_ids": "regulation_id_numbers"}
PLAIN = (
    "publication_date", "document_number", "document_type", "subtype", "title", "abstract", "action", "dates", "effective_on", "comments_close_on", "signing_date", "citation", "volume", "start_page",
    "end_page", "page_length", "executive_order_number", "proclamation_number", "presidential_document_number", "executive_order_notes", "disposition_notes", "significant", "correction_of", "toc_subject",
    "toc_doc", "not_received_for_publication", "html_url", "pdf_url", "full_text_xml_url", "raw_text_url", "mods_url", "comment_url", "regulations_gov_url")
LISTS = ("docket_ids", "regulation_ids", "topics", "corrections")


def years_to_read(years: list[int], today: date) -> list[int]:
    """The years asked for; early in a year the current one brings the last along, whose latest days may still be corrected."""
    early = (today - timedelta(days=RECENT_DAYS)).year < today.year
    return [*years, today.year - 1] if early and today.year in years and today.year - 1 not in years else list(years)


def _blank(value: Any) -> Any:
    return None if value == "" else value


def read_document(item: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """One document, its agencies and the parts of the Code of Federal Regulations it names."""
    row = {column: _blank(item.get(RENAMED.get(column, column))) for column in PLAIN}
    row |= {column: [str(value) for value in item.get(RENAMED.get(column, column)) or []] for column in LISTS}
    row["regulation_info"] = Jsonb(item["regulation_id_number_info"]) if item.get("regulation_id_number_info") else None
    agencies = [{"agency_id": agency.get("id"), "name": agency.get("name"), "raw_name": agency.get("raw_name")} for agency in item.get("agencies") or []]
    parts = [{"cfr_title": part.get("title"), "cfr_part": None if part.get("part") is None else str(part["part"]), "cfr_chapter": None if part.get("chapter") is None else str(part["chapter"])}
             for part in item.get("cfr_references") or []]
    return row, agencies, parts


def _insert(conn: Connection[Any], table: str, rows: list[dict[str, Any]]) -> None:
    if rows:
        names = list(rows[0])
        with conn.cursor() as cursor:
            cursor.executemany(sql.SQL("INSERT INTO core.{} ({}) VALUES ({})").format(
                sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, names)), sql.SQL(", ").join(map(sql.Placeholder, names))), rows)


def save_day(conn: Connection[Any], day: date, items: list[dict[str, Any]], artifact_id: str) -> None:
    """Replace the documents of one day."""
    conn.execute("DELETE FROM core.federal_register_document WHERE publication_date = %s", (day,))
    documents, agencies, parts = [], [], []
    for item in items:
        row, bodies, references = read_document(item)
        key = {"publication_date": row["publication_date"], "document_number": row["document_number"]}
        documents.append({**row, "source_artifact_id": artifact_id})
        agencies += [{**key, "entry": entry, **line} for entry, line in enumerate(bodies, start=1)]
        parts += [{**key, "entry": entry, **line} for entry, line in enumerate(references, start=1)]
    _insert(conn, "federal_register_document", documents)
    _insert(conn, "federal_register_document_agency", agencies)
    _insert(conn, "federal_register_document_cfr", parts)


class FederalRegisterConnector(BaseConnector):
    """The documents of one year. ``again`` reads every day once more, to pick up late corrections."""

    source_id = SOURCE_ID

    def __init__(self, year: int, *, again: bool = False, client: FederalRegisterClient | None = None, report: Callable[[str], None] | None = None, today: date | None = None) -> None:
        super().__init__()
        self.today = today or datetime.now(UTC).date()
        if not FIRST_YEAR <= year <= self.today.year:
            raise ValueError(f"federalregister.gov has documents from {FIRST_YEAR} to {self.today.year}, not {year}")
        self.year, self.again, self.client, self._owned = year, again, client or FederalRegisterClient(), client is None
        self.report = report or (lambda _text: None)
        self.counts: dict[date, int] = {}
        self.days: list[date] = []

    def run_parameters(self) -> dict[str, Any]:
        return {"year": self.year, "again": self.again}

    def _held(self, conn: Connection[Any]) -> dict[date, int]:
        rows = conn.execute("SELECT publication_date, count(*) AS n FROM core.federal_register_document WHERE publication_date BETWEEN %s AND %s GROUP BY 1",
                            (date(self.year, 1, 1), date(self.year, 12, 31))).fetchall()
        return {row["publication_date"]: row["n"] for row in rows}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self.counts = self.client.day_counts(self.year)
        if not self.counts and self.year < self.today.year:
            raise FederalRegisterError(f"no document is counted for {self.year}; the reply may have changed")
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        with connect() as conn:
            held = self._held(conn)
        recent = self.today - timedelta(days=RECENT_DAYS)
        self.days = sorted((day for day in self.counts.keys() | held.keys() if self.again or day >= recent or self.counts.get(day, 0) != held.get(day, 0)), reverse=True)
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        """Keep and save each day on its own, so an interrupted run goes on where it stopped."""
        run, saved, unchanged, failed, unknown = self.start_run(), 0, 0, [], []
        folder = Path(settings.data_root) / "federal_register" / "documents" / str(self.year)
        artifacts = current_artifacts(SOURCE_ID)
        try:
            with connect() as conn:
                self._agencies(conn, folder.parent)
                held = self._held(conn)
                for number, day in enumerate(self.days, start=1):
                    try:
                        pages = self.client.day(day)
                    except FederalRegisterError as exc:
                        failed.append(f"{day}: {exc}")
                        continue
                    replies = [json.loads(page) for page in pages]
                    items = [item for reply in replies for item in reply.get("results") or []]
                    stated = int(replies[0]["count"])
                    if len({item["document_number"] for item in items}) != stated or len(items) != stated:
                        failed.append(f"{day}: {len(items)} documents received, {stated} stated")
                        continue
                    if items and not unknown and number == 1:
                        record = self.client.whole_record(items[0]["document_number"], day)
                        unknown = sorted(set(record) - set(FIELDS) - set(LEFT_OUT))
                    content = gzip.compress(json.dumps([page.decode() for page in pages]).encode(), mtime=0)
                    checksum, key = hashlib.sha256(content).hexdigest(), f"documents/{day}"
                    known = artifacts.get(key)
                    if known and known["status"] == "loaded" and known["checksum_sha256"] == checksum and held.get(day, 0) == stated:
                        unchanged += 1
                        continue
                    path = retained_path(folder / f"{day}.json.gz", checksum)
                    retain_downloaded_bytes(content, checksum, path)
                    artifact = register_artifact(SOURCE_ID, f"{API}/documents.json?conditions[publication_date][is]={day}", str(path), key, status="loaded", checksum_sha256=checksum,
                                                 bytes_downloaded=len(content), content_type="application/gzip", metadata={"documents": stated}, conn=conn)
                    save_day(conn, day, items, str(artifact["artifact_id"]))
                    conn.commit()
                    saved += stated
                    self.report(f"{self.year}: day {number:,} of {len(self.days):,}, {saved:,} documents")
                stored = sum(self._held(conn).values())
        finally:
            if self._owned:
                self.client.close()
        published = sum(self.counts.values())
        complete = not failed and stored >= published
        if not complete or unknown:
            run.mark_partial()
        run.record_count = saved
        run.record_target("core.federal_register_document", f"year={self.year}", inserted=saved, parsed=published, existing=stored, rejected=len(failed), status="succeeded" if complete else "partial")
        self.result = {"year": self.year, "published": published, "stored": stored, "saved": saved, "days_read": len(self.days), "days_unchanged": unchanged, "failed": failed,
                       "unknown_fields": unknown, "complete": complete}
        return ctx

    def _agencies(self, conn: Connection[Any], folder: Path) -> None:
        """The publisher's list of agencies, replaced when it changed."""
        content = self.client.agencies()
        checksum = hashlib.sha256(content).hexdigest()
        path = retained_path(folder / "agencies.json", checksum)
        retain_downloaded_bytes(content, checksum, path)
        artifact = register_artifact(SOURCE_ID, f"{API}/agencies.json", str(path), "agencies", status="loaded", checksum_sha256=checksum, bytes_downloaded=len(content), content_type="application/json", conn=conn)
        conn.execute("DELETE FROM core.federal_register_agency")
        _insert(conn, "federal_register_agency", [
            {"agency_id": item["id"], "name": item["name"], "short_name": _blank(item.get("short_name")), "slug": item.get("slug"), "parent_id": item.get("parent_id"),
             "description": _blank(item.get("description")), "agency_url": _blank(item.get("agency_url")), "source_artifact_id": artifact["artifact_id"]} for item in json.loads(content)])
        conn.commit()
