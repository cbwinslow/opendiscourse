"""Portable FEC Candidate Summary & Linkage Connector (``fec.campaign_finance``, Phase 5A).

Downloads the FEC's official per-cycle candidate master (``cn``), committee
master (``cm``), candidate-committee linkage (``ccl``), and House/Senate
current campaign financial summary (``webl``) archives directly from
``https://www.fec.gov/files/bulk-downloads/{cycle}/`` into ``DATA_ROOT``,
retains every zip with SHA-256 checksum in ``ingest.artifact``, and stages all
named rows into ``stage.fec_row`` (zero machine-specific paths, zero dropped
columns, 100% idempotent).

Requires the ``fec.campaign_finance`` ``person_join`` gate to be ``ready``
before publishing, enforcing strict identifier-only joins via
``core.person_identifier (namespace='fec')`` — never name-matching.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from psycopg.types.json import Jsonb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..identitygate import require_person_join
from ..providers.fec import FecBulkClient
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "fec.campaign_finance"
DEFAULT_FAMILIES: tuple[str, ...] = ("cn", "cm", "ccl", "webl")
PRE_2000_FAMILIES: tuple[str, ...] = ("cn", "cm", "webl")
CAPACITY_RESERVE_BYTES = 1 * GiB


def default_families_for_cycle(cycle: int) -> tuple[str, ...]:
    """Return the FEC summary families published for ``cycle``.

    FEC first published candidate-committee linkage (``ccl``) in the 2000
    election cycle; 1980-1998 return HTTP 404 for ``ccl``.
    """
    return PRE_2000_FAMILIES if cycle < 2000 else DEFAULT_FAMILIES

SUMMARY_FIELDS: dict[str, tuple[str, ...]] = {
    "cn": (
        "cand_id",
        "cand_name",
        "cand_pty_affiliation",
        "cand_election_yr",
        "cand_office_st",
        "cand_office",
        "cand_office_district",
        "cand_ici",
        "cand_status",
        "cand_pcc",
        "cand_st1",
        "cand_st2",
        "cand_city",
        "cand_st",
        "cand_zip",
    ),
    "cm": (
        "cmte_id",
        "cmte_nm",
        "tres_nm",
        "cmte_st1",
        "cmte_st2",
        "cmte_city",
        "cmte_st",
        "cmte_zip",
        "cmte_dsgn",
        "cmte_tp",
        "cmte_pty_affiliation",
        "cmte_filing_freq",
        "org_tp",
        "connected_org_nm",
        "cand_id",
    ),
    "ccl": (
        "cand_id",
        "cand_election_yr",
        "fec_election_yr",
        "cmte_id",
        "cmte_tp",
        "cmte_dsgn",
        "linkage_id",
    ),
    "webl": (
        "cand_id",
        "cand_name",
        "cand_ici",
        "pty_cd",
        "cand_pty_affiliation",
        "ttl_receipts",
        "trans_from_auth",
        "ttl_disb",
        "trans_to_auth",
        "coh_bop",
        "coh_cop",
        "cand_contrib",
        "cand_loans",
        "other_loans",
        "cand_loan_repay",
        "other_loan_repay",
        "debts_owed_by",
        "ttl_indiv_contrib",
        "cand_office_st",
        "cand_office_district",
        "spec_election",
        "prim_election",
        "run_election",
        "gen_election",
        "gen_election_percent",
        "other_pol_cmte_contrib",
        "pol_pty_contrib",
        "cvg_end_dt",
        "indiv_refunds",
        "cmte_refunds",
    ),
}


def inner_member_name(family: str, cycle: int) -> str:
    """Return the pipe-delimited text filename inside the FEC zip archive."""
    if family == "webl":
        return f"webl{cycle % 100:02d}.txt"
    return f"{family}.txt"


def parse_fec_summary_row(family: str, fields: list[str]) -> dict[str, str]:
    """Map one pipe-split FEC master/summary row onto its named columns."""
    schema = SUMMARY_FIELDS[family]
    if len(fields) not in (len(schema), len(schema) + 1):
        raise ValueError(
            f"FEC {family} row has {len(fields)} fields, expected {len(schema)} "
            f"(or {len(schema) + 1} with trailing delimiter)"
        )
    return dict(zip(schema, fields, strict=False))


def parse_fec_zip_bytes(family: str, cycle: int, payload: bytes) -> list[dict[str, str]]:
    """Extract and parse all pipe-delimited rows from a downloaded FEC zip archive."""
    member = inner_member_name(family, cycle)
    rows: list[dict[str, str]] = []
    with ZipFile(io.BytesIO(payload)) as archive:
        target = member if member in archive.namelist() else archive.namelist()[0]
        with archive.open(target) as binary:
            for raw_line in binary:
                line = raw_line.decode("utf-8", errors="replace").replace("\x00", "").rstrip("\r\n")
                if not line:
                    continue
                rows.append(parse_fec_summary_row(family, line.split("|")))
    return rows


class FecSummaryConnector:
    """10-stage Connector for portable FEC candidate master, linkage, and summary files."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        cycle: int = 2024,
        families: tuple[str, ...] | None = None,
        client: FecBulkClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if cycle < 1980 or cycle % 2 != 0:
            raise ValueError(f"FEC cycle must be an even year >= 1980, got {cycle}")
        resolved_families = default_families_for_cycle(cycle) if families is None else families
        unknown = [f for f in resolved_families if f not in SUMMARY_FIELDS]
        if unknown:
            raise ValueError(f"Unknown FEC summary families: {unknown}")
        self.cycle = cycle
        self.families = resolved_families
        self._client = client or FecBulkClient()
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "fec" / str(cycle))
        self._urls: dict[str, str] = {}
        self._sizes: dict[str, int] = {}
        self._payloads: dict[str, bytes] = {}
        self._checksums: dict[str, str] = {}
        self._artifact_ids: dict[str, str] = {}
        self._parsed: dict[str, list[dict[str, str]]] = {}
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        require_person_join(SOURCE_ID)
        for fam in self.families:
            self._urls[fam] = self._client.archive_url(self.cycle, fam)
        ctx.artifact_urls = tuple(self._urls[f] for f in self.families)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = tuple(f"{f}-{self.cycle}" for f in self.families)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        objects: list[RemoteObject] = []
        for fam in self.families:
            size = self._client.size(self.cycle, fam)
            self._sizes[fam] = size
            objects.append(RemoteObject(url=self._urls[fam], bytes=size))
        preview = storage_preview(
            objects,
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
            for fam in self.families:
                url, payload = self._client.download(self.cycle, fam)
                self._urls[fam] = url
                self._payloads[fam] = payload
                self._checksums[fam] = hashlib.sha256(payload).hexdigest()
        finally:
            if self._owns_client:
                self._client.close()
        ctx.checksums = tuple(self._checksums[f] for f in self.families)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        yy = self.cycle % 100
        for fam in self.families:
            filename = f"{fam}{yy:02d}.zip"
            checksum = self._checksums[fam]
            payload = self._payloads[fam]
            dest = retained_path(self.retain_dir / filename, checksum)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                dest.write_bytes(payload)
            reg = register_artifact(
                SOURCE_ID,
                self._urls[fam],
                str(dest),
                f"fec-{fam}-{self.cycle}",
                status="downloaded",
                checksum_sha256=checksum,
                bytes_downloaded=len(payload),
                content_type="application/zip",
                metadata={"family": fam, "cycle": self.cycle, "admission": "network"},
            )
            self._artifact_ids[fam] = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        for fam in self.families:
            self._parsed[fam] = parse_fec_zip_bytes(fam, self.cycle, self._payloads[fam])
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        for fam in self.families:
            if not self._parsed.get(fam):
                raise ValueError(f"FEC {fam} {self.cycle} parsed zero rows")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={"cycle": self.cycle, "families": list(self.families)},
        )
        self._run.__enter__()
        yy = self.cycle % 100
        counts: dict[str, dict[str, int]] = {}
        total_inserted = 0

        with connect() as conn:
            with conn.cursor() as cur:
                for fam in self.families:
                    art_id = self._artifact_ids[fam]
                    rows = self._parsed[fam]
                    inserted = 0
                    batch: list[tuple[Any, ...]] = []
                    for ordinal, parsed in enumerate(rows, start=1):
                        batch.append((art_id, fam, self.cycle, ordinal, Jsonb(parsed)))
                        if len(batch) == 5_000:
                            cur.executemany(
                                "INSERT INTO stage.fec_row "
                                "(artifact_id, family, cycle, source_ordinal, raw) "
                                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                                batch,
                            )
                            inserted += cur.rowcount
                            batch = []
                    if batch:
                        cur.executemany(
                            "INSERT INTO stage.fec_row "
                            "(artifact_id, family, cycle, source_ordinal, raw) "
                            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                            batch,
                        )
                        inserted += cur.rowcount
                    counts[fam] = {"parsed": len(rows), "inserted": inserted}
                    total_inserted += inserted
                    filename = f"{fam}{yy:02d}.zip"
                    register_artifact(
                        SOURCE_ID,
                        self._urls[fam],
                        str(retained_path(self.retain_dir / filename, self._checksums[fam])),
                        f"fec-{fam}-{self.cycle}",
                        status="loaded",
                        checksum_sha256=self._checksums[fam],
                        bytes_downloaded=len(self._payloads[fam]),
                        content_type="application/zip",
                        metadata={"family": fam, "cycle": self.cycle, "admission": "network"},
                        conn=conn,
                    )
            conn.commit()

        self.result = {
            "cycle": self.cycle,
            "families": counts,
            "total_parsed": sum(c["parsed"] for c in counts.values()),
            "total_inserted": total_inserted,
            "artifact_ids": dict(self._artifact_ids),
        }
        self._run.record_count = total_inserted
        for fam, c in counts.items():
            self._run.record_target("stage.fec_row", f"{fam}:{self.cycle}", inserted=c["inserted"])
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
