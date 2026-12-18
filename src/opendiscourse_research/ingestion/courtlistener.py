"""Portable CourtListener opinion Connector (``courtlistener.cases``, Phase 8C-3).

Searches the Free Law Project's CourtListener REST API (free account token) for published
opinion clusters from one court and filing window, retains the raw search results verbatim
in a checksummed JSON file under ``DATA_ROOT``, and stores one ``core.document``
(``document_type = 'courtlistener_opinion_cluster'``) per cluster.

This is a context-only source. Judges, panel members and parties are kept as the strings
CourtListener supplies and are never matched to ``core.person`` or ``core.organization``;
such joins stay gated by ``person_join`` and need an official-identifier bridge. Citations
are kept as printed (``144 S. Ct. 540``) and are not resolved to statutes or bills.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.courtlistener import BYTES_PER_CLUSTER, SEARCH_URL, CourtListenerClient
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "courtlistener.cases"
DOCUMENT_TYPE = "courtlistener_opinion_cluster"
SITE = "https://www.courtlistener.com"
CAPACITY_RESERVE_BYTES = 1 * GiB
MAX_LIMIT = 500


def cluster_metadata(result: dict[str, Any]) -> dict[str, Any]:
    """Typed, bounded view of one search result; everything else stays in the retained JSON."""
    return {
        "source": SOURCE_ID,
        "cluster_id": result.get("cluster_id"),
        "docket_id": result.get("docket_id"),
        "court_id": result.get("court_id"),
        "court": result.get("court"),
        "docket_number": result.get("docketNumber"),
        "case_name": result.get("caseName"),
        "case_name_full": result.get("caseNameFull"),
        "date_filed": result.get("dateFiled"),
        "date_argued": result.get("dateArgued"),
        "status": result.get("status"),
        "citations": list(result.get("citation") or []),
        "cite_count": result.get("citeCount"),
        "judge_raw": result.get("judge") or None,
        "panel_names_raw": list(result.get("panel_names") or []),
        "suit_nature": result.get("suitNature") or None,
        "syllabus_raw": result.get("syllabus") or None,
        "opinions": [
            {
                "opinion_id": o.get("id"),
                "type": o.get("type"),
                "download_url": o.get("download_url"),
                "snippet": o.get("snippet"),
            }
            for o in result.get("opinions") or []
        ],
    }


def canonical_bytes(results: list[dict[str, Any]]) -> bytes:
    """Deterministic JSON (sorted clusters and keys) so a rerun has the same checksum."""
    ordered = sorted(results, key=lambda r: int(r.get("cluster_id") or 0))
    return json.dumps(ordered, sort_keys=True, separators=(",", ":")).encode()


class CourtListenerConnector:
    """10-stage Connector for CourtListener opinion clusters (bounded)."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        court: str = "scotus",
        year: int = 2024,
        limit: int = 100,
        client: CourtListenerClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if not court.isalnum() or not court.islower():
            raise ValueError(f"court id must be a lowercase CourtListener id, got {court!r}")
        if year < 1700 or year > 2100:
            raise ValueError(f"year out of range: {year}")
        if limit < 1 or limit > MAX_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_LIMIT}, got {limit}")
        self.court, self.year, self.limit = court, year, limit
        self._client = client
        self.retain_dir = retain_dir or (Path(settings.data_root) / "courtlistener")
        self._results: list[dict[str, Any]] = []
        self._payload = b""
        self._checksum = ""
        self._artifact_id = ""
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    @property
    def _key(self) -> str:
        return f"courtlistener/{self.court}-{self.year}-limit-{self.limit}"

    @property
    def _path(self) -> Path:
        return self.retain_dir / f"{self.court}-{self.year}-limit-{self.limit}.json"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (SEARCH_URL,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        est = self.limit * BYTES_PER_CLUSTER
        preview = storage_preview(
            [RemoteObject(url=SEARCH_URL, bytes=est)],
            raw_path=self.retain_dir,
            stage_multiplier=0.0,
            database_multiplier=1.0,
            reserve_bytes=CAPACITY_RESERVE_BYTES,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        client = self._client or CourtListenerClient(settings.courtlistener_api_key)
        try:
            self._results = list(
                client.search_clusters(
                    court=self.court,
                    filed_after=f"{self.year}-01-01",
                    filed_before=f"{self.year}-12-31",
                    limit=self.limit,
                )
            )
        finally:
            if self._client is None:
                client.close()
        if not self._results:
            raise ValueError(f"CourtListener returned no opinions for {self.court} in {self.year}")
        self._payload = canonical_bytes(self._results)
        self._checksum = hashlib.sha256(self._payload).hexdigest()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        dest = retained_path(self._path, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._payload)
        reg = register_artifact(
            SOURCE_ID,
            SEARCH_URL,
            str(dest),
            self._key,
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._payload),
            content_type="application/json",
            metadata={"court": self.court, "year": self.year, "limit": self.limit,
                      "clusters": len(self._results)},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        bad = [r for r in self._results if not r.get("cluster_id") or r.get("court_id") != self.court]
        if bad:
            raise ValueError(f"{len(bad)} results are missing a cluster id or are from another court")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={"court": self.court, "year": self.year, "limit": self.limit},
        )
        self._run.__enter__()
        inserted = updated = 0
        with connect() as conn:
            with conn.cursor() as cur:
                for result in self._results:
                    filed = None
                    if result.get("dateFiled"):
                        filed = datetime.fromisoformat(result["dateFiled"]).replace(tzinfo=UTC)
                    row = cur.execute(
                        "INSERT INTO core.document "
                        "(document_type, source_key, title, published_at, canonical_url, "
                        "checksum_sha256, artifact_id, source_member, metadata) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (document_type, source_key) DO UPDATE SET "
                        "title = EXCLUDED.title, published_at = EXCLUDED.published_at, "
                        "canonical_url = EXCLUDED.canonical_url, "
                        "checksum_sha256 = EXCLUDED.checksum_sha256, "
                        "artifact_id = EXCLUDED.artifact_id, metadata = EXCLUDED.metadata "
                        "RETURNING (xmax = 0) AS inserted",
                        (
                            DOCUMENT_TYPE,
                            f"cluster:{result['cluster_id']}",
                            result.get("caseName") or f"cluster {result['cluster_id']}",
                            filed,
                            SITE + result["absolute_url"] if result.get("absolute_url") else None,
                            hashlib.sha256(
                                json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
                            ).hexdigest(),
                            self._artifact_id,
                            f"clusters/{result['cluster_id']}",
                            Jsonb(cluster_metadata(result)),
                        ),
                    ).fetchone()
                    if row["inserted"]:
                        inserted += 1
                    else:
                        updated += 1
                register_artifact(
                    SOURCE_ID,
                    SEARCH_URL,
                    str(retained_path(self._path, self._checksum)),
                    self._key,
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._payload),
                    content_type="application/json",
                    metadata={"court": self.court, "year": self.year, "limit": self.limit,
                              "clusters": len(self._results)},
                    conn=conn,
                )
            conn.commit()
        self.result = {
            "court": self.court,
            "year": self.year,
            "clusters_parsed": len(self._results),
            "documents_inserted": inserted,
            "documents_updated": updated,
            "artifact_id": self._artifact_id,
        }
        self._run.record_count = len(self._results)
        self._run.record_target(
            "core.document", f"courtlistener:{self.court}:{self.year}", inserted=inserted, updated=updated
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
