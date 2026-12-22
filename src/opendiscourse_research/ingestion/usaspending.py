"""Portable USAspending.gov Federal Awards Connector (``usaspending.awards``, Phase 7C).

Fetches a bounded bundle of federal contracts and grants for one fiscal year
from the zero-auth USAspending public API, retains the raw JSON bundle in
``DATA_ROOT`` with SHA-256 checksum in ``ingest.artifact``, upserts recipient
organizations strictly by official UEI into ``core.organization`` +
``core.organization_identifier (namespace='uei')``, and stores every award
losslessly in ``core.document`` (``document_type = 'usaspending_award'``).

Never name-matches recipients to ``core.person``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.usaspending import UsaspendingClient
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "usaspending.awards"
DOCUMENT_TYPE = "usaspending_award"
CAPACITY_RESERVE_BYTES = 1 * GiB
MAX_PILOT_LIMIT = 25_000

STATE_ABBREV_TO_FIPS: dict[str, str] = {
    "AL": "01",
    "AK": "02",
    "AZ": "04",
    "AR": "05",
    "CA": "06",
    "CO": "08",
    "CT": "09",
    "DE": "10",
    "DC": "11",
    "FL": "12",
    "GA": "13",
    "HI": "15",
    "ID": "16",
    "IL": "17",
    "IN": "18",
    "IA": "19",
    "KS": "20",
    "KY": "21",
    "LA": "22",
    "ME": "23",
    "MD": "24",
    "MA": "25",
    "MI": "26",
    "MN": "27",
    "MS": "28",
    "MO": "29",
    "MT": "30",
    "NE": "31",
    "NV": "32",
    "NH": "33",
    "NJ": "34",
    "NM": "35",
    "NY": "36",
    "NC": "37",
    "ND": "38",
    "OH": "39",
    "OK": "40",
    "OR": "41",
    "PA": "42",
    "RI": "44",
    "SC": "45",
    "SD": "46",
    "TN": "47",
    "TX": "48",
    "UT": "49",
    "VT": "50",
    "VA": "51",
    "WA": "53",
    "WV": "54",
    "WI": "55",
    "WY": "56",
    "AS": "60",
    "GU": "66",
    "MP": "69",
    "PR": "72",
    "VI": "78",
}


@dataclass(frozen=True)
class UsaspendingAward:
    """One normalized federal contract or grant award."""

    generated_internal_id: str
    award_id: str
    award_group: str
    recipient_name: str | None
    recipient_uei: str | None
    award_amount: float | None
    awarding_agency: str | None
    awarding_agency_code: str | None
    awarding_sub_agency: str | None
    awarding_sub_agency_code: str | None
    start_date: str | None
    end_date: str | None
    description: str | None
    place_of_performance_city_code: str | None
    place_of_performance_state_code: str | None
    place_of_performance_country_code: str | None
    place_of_performance_zip5: str | None
    place_of_performance_congressional_code: str | None
    congressional_district_geoid: str | None
    raw_search: dict[str, Any]
    raw_detail: dict[str, Any] | None


def _parse_float(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _clean(raw: Any) -> str | None:
    text = str(raw or "").strip()
    return text or None


def _normalize_uei(raw: Any) -> str | None:
    text = "".join(ch for ch in str(raw or "").strip().upper() if ch.isalnum())
    if len(text) != 12:
        return None
    return text


def build_congressional_district_geoid(
    state_code: str | None, congressional_code: str | None
) -> str | None:
    """Build a ``core.geography`` Congressional district geoid (state FIPS + 2-digit district)."""
    state_fips = STATE_ABBREV_TO_FIPS.get(str(state_code or "").strip().upper())
    district_digits = "".join(ch for ch in str(congressional_code or "") if ch.isdigit())
    if not state_fips or not district_digits:
        return None
    return f"{state_fips}{int(district_digits):02d}"


def parse_usaspending_awards(content: bytes) -> list[UsaspendingAward]:
    """Parse the retained USAspending JSON bundle into typed ``UsaspendingAward`` rows."""
    bundle = json.loads(content)
    if not isinstance(bundle, dict):
        raise ValueError("USAspending payload must be a JSON object")
    entries = bundle.get("awards")
    if not isinstance(entries, list):
        raise ValueError("USAspending payload is missing the 'awards' list")

    parsed: list[UsaspendingAward] = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"USAspending award #{idx} is not a JSON object")
        search = entry.get("search")
        if not isinstance(search, dict):
            raise ValueError(f"USAspending award #{idx} is missing 'search'")
        generated_id = _clean(search.get("generated_internal_id"))
        if generated_id is None:
            raise ValueError(f"USAspending award #{idx} is missing generated_internal_id")
        detail = entry.get("detail") if isinstance(entry.get("detail"), dict) else None
        pop = (detail or {}).get("place_of_performance")
        if not isinstance(pop, dict):
            pop = {}

        state_code = _clean(pop.get("state_code")) or _clean(
            search.get("Place of Performance State Code")
        )
        district_code = _clean(pop.get("congressional_code")) or _clean(
            search.get("Place of Performance Congressional District")
        )
        geoid = build_congressional_district_geoid(state_code, district_code)
        parsed.append(
            UsaspendingAward(
                generated_internal_id=generated_id,
                award_id=_clean(search.get("Award ID")) or generated_id,
                award_group=_clean(entry.get("award_group")) or "unknown",
                recipient_name=_clean(search.get("Recipient Name")),
                recipient_uei=_normalize_uei(search.get("Recipient UEI")),
                award_amount=_parse_float(search.get("Award Amount")),
                awarding_agency=_clean(search.get("Awarding Agency")),
                awarding_agency_code=_clean(search.get("Awarding Agency Code")),
                awarding_sub_agency=_clean(search.get("Awarding Sub Agency")),
                awarding_sub_agency_code=_clean(search.get("Awarding Sub Agency Code")),
                start_date=_clean(search.get("Start Date")),
                end_date=_clean(search.get("End Date")),
                description=_clean(search.get("Description")),
                place_of_performance_city_code=_clean(
                    pop.get("city_name") or search.get("Place of Performance City Code")
                ),
                place_of_performance_state_code=state_code,
                place_of_performance_country_code=_clean(pop.get("location_country_code"))
                or _clean(search.get("Place of Performance Country Code")),
                place_of_performance_zip5=_clean(pop.get("zip5"))
                or _clean(search.get("Place of Performance Zip5")),
                place_of_performance_congressional_code=district_code,
                congressional_district_geoid=geoid,
                raw_search=search,
                raw_detail=detail,
            )
        )
    return parsed


def _upsert_recipient_org(
    cur: Any, *, uei: str, name: str, state_code: str | None, meta: dict[str, Any]
) -> tuple[str, bool]:
    existing = cur.execute(
        "SELECT organization_id FROM core.organization_identifier "
        "WHERE namespace = 'uei' AND external_id = %s",
        (uei,),
    ).fetchone()
    if existing is not None:
        return str(existing["organization_id"]), False
    jurisdiction = STATE_ABBREV_TO_FIPS.get(str(state_code or "").upper(), "US")
    created = cur.execute(
        "INSERT INTO core.organization (organization_type, name, jurisdiction_geoid, metadata) "
        "VALUES ('award_recipient', %s, %s, %s) RETURNING organization_id",
        (name, jurisdiction, Jsonb({"source": SOURCE_ID, **meta})),
    ).fetchone()
    org_id = str(created["organization_id"])
    cur.execute(
        "INSERT INTO core.organization_identifier (organization_id, namespace, external_id) "
        "VALUES (%s, 'uei', %s) ON CONFLICT DO NOTHING",
        (org_id, uei),
    )
    return org_id, True


class UsaspendingConnector:
    """10-stage Connector for bounded USAspending federal contracts and grants."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        fiscal_year: int = 2025,
        limit: int = 200,
        client: UsaspendingClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if fiscal_year < 2008 or fiscal_year > 2100:
            raise ValueError(f"USAspending fiscal year out of range: {fiscal_year}")
        if limit < 1 or limit > MAX_PILOT_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_PILOT_LIMIT}, got {limit}")
        self.fiscal_year = fiscal_year
        self.limit = limit
        self._client = client or UsaspendingClient()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "awards" / "usaspending")
        self._url = ""
        self._payload = b""
        self._checksum = ""
        self._artifact_id = ""
        self._records: list[UsaspendingAward] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._url = self._client.search_url()
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (f"usaspending-fy{self.fiscal_year}-limit-{self.limit}",)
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
            self._url, self._payload = self._client.fetch_awards(
                fiscal_year=self.fiscal_year, limit=self.limit
            )
        finally:
            if self._owns_client:
                self._client.close()
        self._checksum = hashlib.sha256(self._payload).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        filename = f"usaspending-fy{self.fiscal_year}-limit-{self.limit}.json"
        dest = retained_path(self.retain_dir / filename, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._payload)
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            f"usaspending/fy{self.fiscal_year}-limit-{self.limit}",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._payload),
            content_type="application/json",
            metadata={"fiscal_year": self.fiscal_year, "limit": self.limit},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._records = parse_usaspending_awards(self._payload)
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self._records:
            raise ValueError(f"USAspending returned zero awards for fiscal year {self.fiscal_year}")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={"fiscal_year": self.fiscal_year, "limit": self.limit},
        )
        self._run.__enter__()
        orgs_created = 0
        docs_inserted = 0
        docs_updated = 0

        with connect() as conn:
            with conn.cursor() as cur:
                for rec in self._records:
                    org_id: str | None = None
                    if rec.recipient_uei and rec.recipient_name:
                        org_id, created = _upsert_recipient_org(
                            cur,
                            uei=rec.recipient_uei,
                            name=rec.recipient_name,
                            state_code=rec.place_of_performance_state_code,
                            meta={"uei": rec.recipient_uei},
                        )
                        if created:
                            orgs_created += 1
                    title = (
                        f"Federal {rec.award_group.rstrip('s')} award {rec.award_id} — "
                        f"{rec.recipient_name or 'Unknown recipient'}"
                    )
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
                            rec.generated_internal_id,
                            title,
                            f"https://www.usaspending.gov/award/{rec.generated_internal_id}",
                            self._artifact_id,
                            f"usaspending-fy{self.fiscal_year}.json",
                            Jsonb(
                                {
                                    "source": SOURCE_ID,
                                    "fiscal_year": self.fiscal_year,
                                    "generated_internal_id": rec.generated_internal_id,
                                    "award_id": rec.award_id,
                                    "award_group": rec.award_group,
                                    "award_amount": rec.award_amount,
                                    "recipient_name": rec.recipient_name,
                                    "recipient_uei": rec.recipient_uei,
                                    "recipient_organization_id": org_id,
                                    "awarding_agency": rec.awarding_agency,
                                    "awarding_agency_code": rec.awarding_agency_code,
                                    "awarding_sub_agency": rec.awarding_sub_agency,
                                    "awarding_sub_agency_code": rec.awarding_sub_agency_code,
                                    "start_date": rec.start_date,
                                    "end_date": rec.end_date,
                                    "description": rec.description,
                                    "place_of_performance_city_code": rec.place_of_performance_city_code,
                                    "place_of_performance_state_code": rec.place_of_performance_state_code,
                                    "place_of_performance_country_code": rec.place_of_performance_country_code,
                                    "place_of_performance_zip5": rec.place_of_performance_zip5,
                                    "place_of_performance_congressional_code": rec.place_of_performance_congressional_code,
                                    "congressional_district_geoid": rec.congressional_district_geoid,
                                    "raw_search": rec.raw_search,
                                    "raw_detail": rec.raw_detail,
                                }
                            ),
                        ),
                    ).fetchone()
                    if row["inserted"]:
                        docs_inserted += 1
                    else:
                        docs_updated += 1
                filename = f"usaspending-fy{self.fiscal_year}-limit-{self.limit}.json"
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(retained_path(self.retain_dir / filename, self._checksum)),
                    f"usaspending/fy{self.fiscal_year}-limit-{self.limit}",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._payload),
                    content_type="application/json",
                    metadata={"fiscal_year": self.fiscal_year, "limit": self.limit},
                    conn=conn,
                )
            conn.commit()

        self.result = {
            "fiscal_year": self.fiscal_year,
            "awards_parsed": len(self._records),
            "organizations_created": orgs_created,
            "documents_inserted": docs_inserted,
            "documents_updated": docs_updated,
            "artifact_id": self._artifact_id,
        }
        self._run.record_count = len(self._records)
        self._run.record_target(
            "core.document",
            f"usaspending:fy{self.fiscal_year}",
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
