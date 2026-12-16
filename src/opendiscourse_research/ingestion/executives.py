"""Portable Federal Executives Connector (``congress.executives``, Phase 4A).

Downloads ``executive.yaml`` from ``unitedstates/congress-legislators`` at a
pinned commit into ``DATA_ROOT``, retains the raw file with SHA-256 checksum
in ``ingest.artifact``, stores a lossless JSON safety copy per person in
``core.legislator_source_record``, resolves people strictly by official
identifiers (BioGuide when present, else GovTrack/ICPSR/Wikidata — never by
name), and loads all presidential and vice-presidential terms into
``core.membership``.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.congress_legislators import CongressLegislatorsClient
from ..repositories.legislation import register_artifact
from ..repositories.people import Identifier, lock_person_identity, resolve_person
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "congress.executives"
FILE_NAME = "executive.yaml"
EXECUTIVE_ORG_OCD = "ocd-organization/us-executive"
CAPACITY_RESERVE_BYTES = 1 * GiB
_QUERY_ROOT = Path(__file__).resolve().parents[3] / "sql" / "query" / "executives"
_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
_ROLE_MAP = {"prez": "president", "viceprez": "vice_president"}


@cache
def _query(name: str) -> str:
    return (_QUERY_ROOT / f"{name}.sql").read_text()


@dataclass(frozen=True)
class ExecutiveTerm:
    """One presidential or vice-presidential term from ``executive.yaml``."""

    role: str
    start: date
    end: date | None
    party: str | None
    how: str | None


@dataclass(frozen=True)
class ExecutiveRecord:
    """One parsed person entry from ``executive.yaml``."""

    member_key: str
    bioguide_key: str
    full_name: str
    given_name: str | None
    family_name: str | None
    birthday: date | None
    gender: str | None
    identifiers: tuple[Identifier, ...]
    terms: tuple[ExecutiveTerm, ...]
    raw: dict[str, Any]


def _parse_date(value: Any, label: str) -> date:
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{label} is not an ISO date: {value!r}") from exc


def parse_executives(content: bytes) -> list[ExecutiveRecord]:
    """Parse ``executive.yaml`` into typed records. Refuses entries with no stable id."""
    rows = yaml.load(content, Loader=_Loader)
    if not isinstance(rows, list) or not rows:
        raise ValueError("executive.yaml must be a non-empty YAML list")
    parsed: list[ExecutiveRecord] = []
    for idx, entry in enumerate(rows):
        if not isinstance(entry, dict):
            raise ValueError(f"executive entry #{idx} is not a mapping")
        ids_raw = entry.get("id") or {}
        if not isinstance(ids_raw, dict):
            raise ValueError(f"executive entry #{idx} id is not a mapping")
        identifiers: list[Identifier] = []
        for ns, val in sorted(ids_raw.items()):
            if isinstance(val, list):
                for item in val:
                    text = str(item or "").strip()
                    if text:
                        identifiers.append((str(ns), text))
            elif val is not None:
                text = str(val).strip()
                if text:
                    identifiers.append((str(ns), text))
        bioguide = str(ids_raw.get("bioguide") or "").strip() or None
        govtrack = str(ids_raw.get("govtrack") or "").strip() or None
        if not identifiers or (bioguide is None and govtrack is None):
            raise ValueError(f"executive entry #{idx} has neither bioguide nor govtrack id")
        member_key = bioguide or f"govtrack:{govtrack}"
        name_raw = entry.get("name") or {}
        given = str(name_raw.get("first") or "").strip() or None
        family = str(name_raw.get("last") or "").strip() or None
        official = str(name_raw.get("official_full") or "").strip()
        full_name = official or " ".join(p for p in (given, family) if p)
        if not full_name:
            raise ValueError(f"executive entry {member_key} has no name")
        bio = entry.get("bio") or {}
        birthday = _parse_date(bio["birthday"], "birthday") if bio.get("birthday") else None
        gender = str(bio.get("gender") or "").strip() or None
        terms: list[ExecutiveTerm] = []
        for t in entry.get("terms") or []:
            term_type = str(t.get("type") or "").strip()
            role = _ROLE_MAP.get(term_type)
            if role is None:
                raise ValueError(f"executive {member_key} has unknown term type {term_type!r}")
            terms.append(
                ExecutiveTerm(
                    role=role,
                    start=_parse_date(t.get("start"), "term start"),
                    end=_parse_date(t["end"], "term end") if t.get("end") else None,
                    party=str(t.get("party") or "").strip() or None,
                    how=str(t.get("how") or "").strip() or None,
                )
            )
        parsed.append(
            ExecutiveRecord(
                member_key=member_key,
                bioguide_key=member_key,
                full_name=full_name,
                given_name=given,
                family_name=family,
                birthday=birthday,
                gender=gender,
                identifiers=tuple(identifiers),
                terms=tuple(terms),
                raw=entry,
            )
        )
    # Drop identifiers shared across >1 executive in the upstream file (e.g.
    # icpsr_prez=99883 assigned to both James Buchanan and John Breckinridge);
    # the full unmodified upstream block stays preserved in raw/source_record.
    id_counts: dict[Identifier, int] = {}
    for rec in parsed:
        for ident in set(rec.identifiers):
            id_counts[ident] = id_counts.get(ident, 0) + 1
    shared_ids = {ident for ident, count in id_counts.items() if count > 1}
    if not shared_ids:
        return parsed
    return [
        ExecutiveRecord(
            member_key=rec.member_key,
            bioguide_key=rec.bioguide_key,
            full_name=rec.full_name,
            given_name=rec.given_name,
            family_name=rec.family_name,
            birthday=rec.birthday,
            gender=rec.gender,
            identifiers=tuple(i for i in rec.identifiers if i not in shared_ids),
            terms=rec.terms,
            raw=rec.raw,
        )
        for rec in parsed
    ]


def _ensure_executive_organization(cur: Any) -> str:
    """Return the U.S. Executive Branch organization_id, creating it idempotently if absent."""
    row = cur.execute(
        "SELECT organization_id FROM core.organization_identifier "
        "WHERE namespace = 'ocd' AND external_id = %s",
        (EXECUTIVE_ORG_OCD,),
    ).fetchone()
    if row is not None:
        return str(row["organization_id"])
    created = cur.execute(
        "INSERT INTO core.organization (organization_type, name, jurisdiction_geoid, metadata) "
        "VALUES ('executive', 'Executive Branch of the United States', 'US', %s) "
        "RETURNING organization_id",
        (Jsonb({"ocd_id": EXECUTIVE_ORG_OCD, "source": SOURCE_ID}),),
    ).fetchone()
    org_id = str(created["organization_id"])
    cur.execute(
        "INSERT INTO core.organization_identifier (organization_id, namespace, external_id) "
        "VALUES (%s, 'ocd', %s) ON CONFLICT DO NOTHING",
        (org_id, EXECUTIVE_ORG_OCD),
    )
    return org_id


class ExecutivesConnector:
    """Download, retain, and load U.S. Presidents and Vice Presidents from ``executive.yaml``."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        client: CongressLegislatorsClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        self._client = client or CongressLegislatorsClient()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "congress" / "executives")
        self._commit = ""
        self._url = ""
        self._size = 0
        self._content = b""
        self._checksum = ""
        self._artifact_id = ""
        self._records: list[ExecutiveRecord] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        commit = self._client.resolve_commit()
        self._commit = commit.sha
        self._url = self._client.file_url(commit.sha, FILE_NAME)
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (FILE_NAME,)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        self._size = self._client.size(self._url, FILE_NAME)
        preview = storage_preview(
            [RemoteObject(url=self._url, bytes=self._size)],
            raw_path=self.retain_dir,
            stage_multiplier=0.0,
            database_multiplier=0.0,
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
            self._content = self._client.download(self._url, FILE_NAME, self._size)
        finally:
            if self._owns_client:
                self._client.close()
        self._checksum = hashlib.sha256(self._content).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        dest = retained_path(self.retain_dir / FILE_NAME, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._content)
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            "congress-legislators/executive",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._content),
            content_type="application/yaml",
            metadata={"upstream_commit": self._commit, "file": FILE_NAME},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._records = parse_executives(self._content)
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self._records:
            raise ValueError("no executive records parsed")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={"upstream_commit": self._commit, "file": FILE_NAME},
        )
        self._run.__enter__()
        run_id = self._run.run_id
        people_created = 0
        people_matched = 0
        identifiers_created = 0
        terms_inserted = 0
        terms_updated = 0
        source_records_changed = 0
        conflicts: list[dict[str, Any]] = []

        with connect() as conn:
            with conn.cursor() as cur:
                lock_person_identity(cur)
                org_id = _ensure_executive_organization(cur)
                for rec in self._records:
                    outcome = resolve_person(
                        cur,
                        list(rec.identifiers),
                        dataset_id=SOURCE_ID,
                        subject=rec.member_key,
                        new_person={
                            "full_name": rec.full_name,
                            "given_name": rec.given_name,
                            "family_name": rec.family_name,
                            "metadata": {"source": SOURCE_ID},
                        },
                        run_id=run_id,
                        artifact_id=self._artifact_id,
                    )
                    if outcome["person_id"] is None:
                        conflicts.append({"member_key": rec.member_key, "details": outcome})
                        continue
                    person_id = outcome["person_id"]
                    if outcome["outcome"] == "created":
                        people_created += 1
                    else:
                        people_matched += 1
                    identifiers_created += outcome["attached"]
                    if rec.birthday is not None or rec.gender is not None:
                        cur.execute(
                            "UPDATE core.person "
                            "SET birthday = COALESCE(birthday, %s), gender = COALESCE(gender, %s) "
                            "WHERE person_id = %s",
                            (rec.birthday, rec.gender, person_id),
                        )
                    cur.execute(
                        _query("upsert_executive_source_record"),
                        {
                            "member_key": rec.member_key,
                            "bioguide_key": rec.bioguide_key,
                            "record": Jsonb(rec.raw),
                            "source_artifact_id": self._artifact_id,
                            "run_id": run_id,
                        },
                    )
                    if cur.fetchone() is not None:
                        source_records_changed += 1
                    for term in rec.terms:
                        cur.execute(
                            _query("upsert_executive_membership"),
                            {
                                "person_id": person_id,
                                "organization_id": org_id,
                                "role": term.role,
                                "start_date": term.start,
                                "end_date": term.end,
                                "source_artifact_id": self._artifact_id,
                                "metadata": Jsonb(
                                    {
                                        "party": term.party,
                                        "how": term.how,
                                        "source": SOURCE_ID,
                                    }
                                ),
                            },
                        )
                        row = cur.fetchone()
                        if row is not None:
                            if row["inserted"]:
                                terms_inserted += 1
                            else:
                                terms_updated += 1
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(retained_path(self.retain_dir / FILE_NAME, self._checksum)),
                    "congress-legislators/executive",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._content),
                    content_type="application/yaml",
                    metadata={"upstream_commit": self._commit, "file": FILE_NAME},
                    conn=conn,
                )
            conn.commit()

        self.result = {
            "upstream_commit": self._commit,
            "executives": len(self._records),
            "people_created": people_created,
            "people_matched": people_matched,
            "identifiers_created": identifiers_created,
            "terms_inserted": terms_inserted,
            "terms_updated": terms_updated,
            "source_records_changed": source_records_changed,
            "conflicts": conflicts,
        }
        self._run.record_count = len(self._records)
        self._run.record_target(
            "core.person",
            "executives",
            inserted=people_created,
            skipped=people_matched,
            status="partial" if conflicts else "succeeded",
        )
        self._run.record_target(
            "core.membership",
            "executives",
            inserted=terms_inserted,
            updated=terms_updated,
            status="partial" if conflicts else "succeeded",
        )
        return ctx

    def checkpoint(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._run is None:
            return ctx
        if ctx.error or not self.result:
            exc = RuntimeError(ctx.error or "interrupted before publish finished")
            self._run.__exit__(type(exc), exc, None)
        else:
            if self.result.get("conflicts"):
                self._run.mark_partial()
            self._run.__exit__(None, None, None)
        self._run = None
        return ctx
