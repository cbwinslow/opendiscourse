"""HTTP client for the public federalregister.gov API (no key). Only addresses its robots.txt leaves open are used."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx

from ..telemetry import instrument
from .paced import PacedClient

API = "https://www.federalregister.gov/api/v1"
PACE_SECONDS = 0.5  # robots.txt (read 2026-12-29) gives no delay and leaves /api open; the page that would state a limit came back empty
PAGE = 1000

#: Everything stored, plus what identifies the document. Asked for by name so that a day's reply is the same until the publisher changes a document.
FIELDS = (
    "abstract", "action", "agencies", "cfr_references", "citation", "comment_url", "comments_close_on", "correction_of", "corrections", "dates", "disposition_notes", "docket_ids",
    "document_number", "effective_on", "end_page", "executive_order_notes", "executive_order_number", "full_text_xml_url", "html_url", "mods_url", "not_received_for_publication", "page_length",
    "pdf_url", "presidential_document_number", "proclamation_number", "publication_date", "raw_text_url", "regulation_id_number_info", "regulation_id_numbers", "regulations_dot_gov_url",
    "significant", "signing_date", "start_page", "subtype", "title", "toc_doc", "toc_subject", "topics", "type", "volume")
#: Published but not asked for: view and comment counts that change all the time, pictures, and addresses that follow from the number.
LEFT_OUT = ("body_html_url", "dockets", "images", "images_metadata", "json_url", "page_views", "public_inspection_pdf_url", "regulations_dot_gov_info")


class FederalRegisterError(RuntimeError):
    """The API refused or did not answer; ``status`` is None when no reply came."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(f"federalregister.gov: {message}")
        self.status = status


class FederalRegisterClient:
    """Counts, days, one full record, and the agency list."""

    def __init__(self, client: httpx.Client | None = None, *, pace_seconds: float = PACE_SECONDS) -> None:
        self._client = instrument(client or httpx.Client(timeout=120, follow_redirects=True))
        self._paced = PacedClient(lambda method, url: self._client.request(method, url), pace_seconds, error=FederalRegisterError)

    def _get(self, path: str, params: list[tuple[str, str]] | None = None) -> bytes:
        return self._paced.request("GET", str(httpx.URL(f"{API}/{path}", params=params or []))).content

    def day_counts(self, year: int) -> dict[date, int]:
        """How many documents the publisher counts for each day of a year; days without any are left out."""
        reply = json.loads(self._get("documents/facets/daily", [("conditions[publication_date][year]", str(year))]))
        return {date.fromisoformat(day): item["count"] for day, item in reply.items() if item["count"]}

    def day(self, day: date) -> list[bytes]:
        """Every page of one day's documents, as sent."""
        params = [("per_page", str(PAGE)), ("order", "oldest"), ("conditions[publication_date][is]", day.isoformat()), *(("fields[]", name) for name in FIELDS)]
        pages = [self._get("documents.json", params)]
        for number in range(2, int(json.loads(pages[0]).get("total_pages") or 1) + 1):
            pages.append(self._get("documents.json", [*params, ("page", str(number))]))
        return pages

    def whole_record(self, number: str, day: date) -> dict[str, Any]:
        """One document with every field the publisher has."""
        return json.loads(self._get(f"documents/{number}.json", [("publication_date", day.isoformat())]))

    def agencies(self) -> bytes:
        return self._get("agencies.json")

    def close(self) -> None:
        self._client.close()
