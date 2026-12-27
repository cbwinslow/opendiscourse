"""EPA ECHO regulated environmental facilities Connector (``epa.echo``).

Streams the official public-domain ``echo_exporter.zip`` (~430 MB, zero auth) into
``DATA_ROOT``, retains it verbatim with SHA-256 checksum, reads ``ECHO_EXPORTER.csv``
directly from inside the ZIP without unpacking 2.2 GB to disk, and bulk-loads every
facility via PostgreSQL ``COPY`` — preserving all 133 published columns in ``raw_record``.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable, Iterator
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..artifact_storage import retained_path
from ..capacity import MiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.epa_echo import EpaEchoClient
from ..repositories import epa_echo as repo
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "epa.echo"
ARTIFACT_KEY = "epa-echo-exporter-zip"
ESTIMATED_BYTES = 450 * MiB
_MDY_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _opt_int(value: str | None) -> int | None:
    text = _clean(value)
    return int(text.replace(",", "")) if text is not None else None


def _opt_float(value: str | None) -> float | None:
    text = _clean(value)
    return float(text) if text is not None else None


def _opt_decimal(value: str | None) -> Decimal | None:
    text = _clean(value)
    if text is None:
        return None
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal in EPA ECHO CSV: {value!r}") from exc


def _opt_date(value: str | None) -> datetime.date | None:
    text = _clean(value)
    if text is None:
        return None
    match = _MDY_RE.match(text)
    if not match:
        raise ValueError(f"unrecognized date format in EPA ECHO CSV: {value!r}")
    return datetime.date(int(match.group(3)), int(match.group(1)), int(match.group(2)))


def iter_echo_rows(
    zip_path: Path,
    *,
    snapshot_id: Any,
    limit: int | None = None,
) -> tuple[str, Iterator[tuple[Any, ...]]]:
    """Locate the CSV member in ``echo_exporter.zip`` and return ``(member_name, row_iter)``."""
    with zipfile.ZipFile(zip_path) as zf:
        csv_members = [name for name in zf.namelist() if name.lower().endswith(".csv")]
        if not csv_members:
            raise ValueError(f"EPA ECHO archive {zip_path} contains no CSV member")
        member_name = csv_members[0]

    def _gen() -> Iterator[tuple[Any, ...]]:
        emitted = 0
        with zipfile.ZipFile(zip_path) as zf, zf.open(member_name) as raw:
            reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""))
            if not reader.fieldnames or "REGISTRY_ID" not in reader.fieldnames:
                raise ValueError(f"EPA ECHO CSV {member_name} is missing required REGISTRY_ID column")
            for row_num, rec in enumerate(reader, start=1):
                registry_id = _clean(rec.get("REGISTRY_ID"))
                yield (
                    snapshot_id,
                    row_num,
                    registry_id,
                    _clean(rec.get("FAC_NAME")),
                    _clean(rec.get("FAC_STREET")),
                    _clean(rec.get("FAC_CITY")),
                    _clean(rec.get("FAC_STATE")),
                    _clean(rec.get("FAC_ZIP")),
                    _clean(rec.get("FAC_COUNTY")),
                    _clean(rec.get("FAC_FIPS_CODE")),
                    _clean(rec.get("FAC_EPA_REGION")),
                    _clean(rec.get("FAC_INDIAN_CNTRY_FLG")),
                    _clean(rec.get("FAC_FEDERAL_FLG")),
                    _clean(rec.get("FAC_FEDERAL_AGENCY")),
                    _opt_float(rec.get("FAC_LAT")),
                    _opt_float(rec.get("FAC_LONG")),
                    _clean(rec.get("FAC_DERIVED_STCTY_FIPS")),
                    _clean(rec.get("FAC_DERIVED_ZIP")),
                    _clean(rec.get("FAC_DERIVED_CD113")),
                    _clean(rec.get("FAC_DERIVED_CB2010")),
                    _clean(rec.get("FAC_DERIVED_HUC")),
                    _clean(rec.get("FAC_DERIVED_WBD")),
                    _opt_float(rec.get("FAC_PERCENT_MINORITY")),
                    _opt_float(rec.get("FAC_POP_DEN")),
                    _clean(rec.get("FAC_MAJOR_FLAG")),
                    _clean(rec.get("FAC_ACTIVE_FLAG")),
                    _clean(rec.get("FAC_COMPLIANCE_STATUS")),
                    _clean(rec.get("FAC_SNC_FLG")),
                    _opt_int(rec.get("FAC_INSPECTION_COUNT")),
                    _opt_date(rec.get("FAC_DATE_LAST_INSPECTION")),
                    _opt_int(rec.get("FAC_INFORMAL_COUNT")),
                    _opt_int(rec.get("FAC_FORMAL_ACTION_COUNT")),
                    _opt_int(rec.get("FAC_PENALTY_COUNT")),
                    _opt_decimal(rec.get("FAC_TOTAL_PENALTIES")),
                    _opt_date(rec.get("FAC_DATE_LAST_PENALTY")),
                    _opt_decimal(rec.get("FAC_LAST_PENALTY_AMT")),
                    _opt_int(rec.get("FAC_QTRS_WITH_NC")),
                    _opt_int(rec.get("FAC_PROGRAMS_WITH_SNC")),
                    _clean(rec.get("AIR_FLAG")),
                    _clean(rec.get("NPDES_FLAG")),
                    _clean(rec.get("SDWIS_FLAG")),
                    _clean(rec.get("RCRA_FLAG")),
                    _clean(rec.get("TRI_FLAG")),
                    _clean(rec.get("TRI_REPORTER")),
                    _clean(rec.get("GHG_FLAG")),
                    _opt_decimal(rec.get("CAA_PENALTIES")),
                    _opt_decimal(rec.get("CWA_PENALTIES")),
                    _opt_decimal(rec.get("RCRA_PENALTIES")),
                    _opt_int(rec.get("FEC_NUMBER_OF_CASES")),
                    _opt_decimal(rec.get("FEC_TOTAL_PENALTIES")),
                    _opt_decimal(rec.get("TRI_RELEASES_TRANSFERS")),
                    _opt_decimal(rec.get("TRI_ON_SITE_RELEASES")),
                    _opt_decimal(rec.get("TRI_OFF_SITE_TRANSFERS")),
                    _opt_decimal(rec.get("GHG_CO2_RELEASES")),
                    _clean(rec.get("FAC_SIC_CODES")),
                    _clean(rec.get("FAC_NAICS_CODES")),
                    _clean(rec.get("DFR_URL")),
                    json.dumps({k: v for k, v in rec.items() if v is not None and v != ""}),
                )
                emitted += 1
                if limit is not None and emitted >= limit:
                    return

    return member_name, _gen()


class EpaEchoConnector(BaseConnector):
    """10-stage Connector loading ``echo_exporter.zip`` into ``fact.epa_echo_facility``."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        refresh: bool = False,
        limit: int | None = None,
        client: EpaEchoClient | None = None,
        retain_dir: Path | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.refresh = refresh
        self.limit = limit
        self.retain_dir = retain_dir or (Path(settings.data_root) / "epa" / "echo")
        self._client = client or EpaEchoClient()
        self._report = report or (lambda text: None)
        self._artifact: dict[str, Any] | None = None

    def run_parameters(self) -> dict[str, Any]:
        return {"product": "echo_exporter", "refresh": self.refresh, "limit": self.limit}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        known = current_artifacts(SOURCE_ID)
        if not self.refresh and ARTIFACT_KEY in known:
            candidate = known[ARTIFACT_KEY]
            if candidate.get("local_path") and Path(candidate["local_path"]).exists():
                self._artifact = candidate
        ctx.selected_ids = (ARTIFACT_KEY,)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._artifact is None:
            size = self._client.size() or ESTIMATED_BYTES
            preview = storage_preview(
                [RemoteObject(url=self._client.url, bytes=size)],
                raw_path=self.retain_dir,
                stage_multiplier=0.0,
                database_multiplier=6.0,
                reserve_bytes=3 * 1024 * MiB,
            )
            if not preview["approved"]:
                raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._artifact is not None:
            return ctx
        self.retain_dir.mkdir(parents=True, exist_ok=True)
        existing_local = self.retain_dir / "echo_exporter.zip"
        if existing_local.exists() and not self.refresh:
            self._report("Registering local EPA ECHO echo_exporter.zip")
            url, size, tmp_dest = self._client.url, existing_local.stat().st_size, existing_local
        else:
            self._report("Downloading EPA ECHO echo_exporter.zip")
            tmp_dest = self.retain_dir / "echo_exporter.download.zip"
            url, size = self._client.stream_zip(tmp_dest)
        checksum = _sha256_file(tmp_dest)
        final_path = retained_path(self.retain_dir / "echo_exporter.zip", checksum)
        if tmp_dest != final_path:
            if final_path.exists():
                tmp_dest.unlink(missing_ok=True)
            else:
                tmp_dest.replace(final_path)
        saved = register_artifact(
            SOURCE_ID,
            url,
            str(final_path),
            ARTIFACT_KEY,
            status="downloaded",
            checksum_sha256=checksum,
            bytes_downloaded=size,
            content_type="application/zip",
            metadata={"archive": "echo_exporter.zip"},
        )
        self._artifact = {"artifact_id": saved["artifact_id"], "local_path": str(final_path)}
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._artifact is not None
        run = self.start_run()
        snapshot_id = uuid4()
        member_name, rows = iter_echo_rows(
            Path(self._artifact["local_path"]),
            snapshot_id=snapshot_id,
            limit=self.limit,
        )
        self._report("Loading EPA ECHO facilities via COPY")
        with connect() as conn:
            loaded = repo.replace_snapshot(
                conn,
                snapshot_id=snapshot_id,
                source_url=self._client.url,
                member_name=member_name,
                artifact_id=self._artifact["artifact_id"],
                run_id=run.run_id,
                rows=rows,
            )
            conn.commit()
        self.result = {"snapshot_id": str(snapshot_id), "member_name": member_name, "facilities": loaded}
        run.record_count = loaded
        run.record_target("fact.epa_echo_facility", "all", parsed=loaded, inserted=loaded)
        return ctx
