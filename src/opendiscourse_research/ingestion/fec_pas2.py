"""Portable FEC PAC-to-Candidate Transfers Connector (``fec.campaign_finance``, Phase 8B).

Downloads official FEC ``pas2{yy}.zip`` archives directly from
``https://www.fec.gov/files/bulk-downloads/{cycle}/pas2{yy}.zip`` into
``DATA_ROOT``, retains every zip with SHA-256 checksum in ``ingest.artifact``,
and streams all parsed rows into ``stage.fec_row`` via a PostgreSQL ``COPY``
temporary table with ``ON CONFLICT (artifact_id, source_ordinal) DO NOTHING``.

Enforces the ``fec.campaign_finance`` ``person_join`` gate before publishing
so downstream joins strictly use ``core.person_identifier (namespace='fec')``
and never name-matching.
"""

from __future__ import annotations

import hashlib
import io
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..identitygate import require_person_join
from ..providers.fec import FecBulkClient
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext
from .fec_bulk import INNER_MEMBER, parse_row

SOURCE_ID = "fec.campaign_finance"
FAMILY = "pas2"
CAPACITY_RESERVE_BYTES = 1 * GiB
COPY_BATCH_SIZE = 25_000


def iter_pas2_rows_from_zip(payload: bytes) -> Iterator[tuple[int, dict[str, str]]]:
    """Stream ``(source_ordinal, row_dict)`` pairs from a ``pas2{yy}.zip`` archive."""
    member = INNER_MEMBER[FAMILY]
    with ZipFile(io.BytesIO(payload)) as archive:
        target = member if member in archive.namelist() else archive.namelist()[0]
        with archive.open(target) as binary:
            ordinal = 0
            for raw_line in binary:
                line = raw_line.decode("utf-8", errors="replace").replace("\x00", "").rstrip("\r\n")
                if not line:
                    continue
                ordinal += 1
                yield ordinal, parse_row(FAMILY, line.split("|"))


class FecPas2Connector:
    """10-stage Connector for portable FEC ``pas2`` PAC-to-candidate transfer files."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        cycle: int = 2026,
        client: FecBulkClient | None = None,
        retain_dir: Path | None = None,
    ) -> None:
        if cycle < 1980 or cycle % 2 != 0:
            raise ValueError(f"FEC cycle must be an even year >= 1980, got {cycle}")
        self.cycle = cycle
        self._client = client or FecBulkClient(timeout=120.0)
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "fec" / str(cycle))
        self._url = ""
        self._size = 0
        self._payload = b""
        self._checksum = ""
        self._artifact_id = ""
        self._retained_file: Path | None = None
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        require_person_join(SOURCE_ID)
        self._url = self._client.archive_url(self.cycle, FAMILY)
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (f"{FAMILY}-{self.cycle}",)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        self._size = self._client.size(self.cycle, FAMILY)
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
            self._url, self._payload = self._client.download(self.cycle, FAMILY)
            self._checksum = hashlib.sha256(self._payload).hexdigest()
        finally:
            if self._owns_client:
                self._client.close()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        yy = self.cycle % 100
        filename = f"{FAMILY}{yy:02d}.zip"
        dest = retained_path(self.retain_dir / filename, self._checksum)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(self._payload)
        self._retained_file = dest
        reg = register_artifact(
            SOURCE_ID,
            self._url,
            str(dest),
            f"fec-{FAMILY}-{self.cycle}",
            status="downloaded",
            checksum_sha256=self._checksum,
            bytes_downloaded=len(self._payload),
            content_type="application/zip",
            metadata={"family": FAMILY, "cycle": self.cycle, "admission": "network"},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        # Probe first row to fail fast on malformed archives before opening a DB run.
        first = next(iter_pas2_rows_from_zip(self._payload), None)
        if first is None:
            raise ValueError(f"FEC {FAMILY} {self.cycle} archive parsed zero rows")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={"cycle": self.cycle, "family": FAMILY},
        )
        self._run.__enter__()

        parsed_count = 0
        inserted_count = 0
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "CREATE TEMP TABLE _fec_pas2_stage ("
                    "artifact_id uuid, family text, cycle smallint, "
                    "source_ordinal bigint, raw jsonb"
                    ") ON COMMIT DROP"
                )
                with cur.copy(
                    "COPY _fec_pas2_stage (artifact_id, family, cycle, source_ordinal, raw) FROM STDIN"
                ) as copy:
                    for ordinal, row in iter_pas2_rows_from_zip(self._payload):
                        copy.write_row(
                            (
                                self._artifact_id,
                                FAMILY,
                                self.cycle,
                                ordinal,
                                json.dumps(row, ensure_ascii=False),
                            )
                        )
                        parsed_count += 1
                cur.execute(
                    "INSERT INTO stage.fec_row (artifact_id, family, cycle, source_ordinal, raw) "
                    "SELECT artifact_id, family, cycle, source_ordinal, raw FROM _fec_pas2_stage "
                    "ON CONFLICT (artifact_id, source_ordinal) DO NOTHING"
                )
                inserted_count = cur.rowcount or 0
                register_artifact(
                    SOURCE_ID,
                    self._url,
                    str(self._retained_file),
                    f"fec-{FAMILY}-{self.cycle}",
                    status="loaded",
                    checksum_sha256=self._checksum,
                    bytes_downloaded=len(self._payload),
                    content_type="application/zip",
                    metadata={"family": FAMILY, "cycle": self.cycle, "admission": "network"},
                    conn=conn,
                )
            conn.commit()

        self.result = {
            "cycle": self.cycle,
            "family": FAMILY,
            "artifact_id": self._artifact_id,
            "parsed": parsed_count,
            "inserted": inserted_count,
        }
        self._run.record_count = inserted_count
        self._run.record_target("stage.fec_row", f"{FAMILY}:{self.cycle}", inserted=inserted_count)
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
