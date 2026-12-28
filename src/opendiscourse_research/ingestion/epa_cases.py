"""EPA federal environmental enforcement cases Connector (``epa.cases``).

Reads ``CASE_ENFORCEMENTS.csv``, ``CASE_FACILITIES.csv``, ``CASE_PENALTIES.csv``, and
``CASE_DEFENDANTS.csv`` directly from inside the retained ``case_downloads.zip`` archive
(~80 MB, zero auth) and bulk-loads all four tables via PostgreSQL ``COPY``. The other 18
companion CSVs remain preserved inside the retained ZIP in ``DATA_ROOT``.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import io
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
from ..providers.epa_cases import EpaCasesClient
from ..repositories import epa_cases as repo
from ..repositories.artifacts import current_artifacts, mark_artifacts_loaded
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "epa.cases"
ARTIFACT_KEY = "epa-case-downloads-zip"
ESTIMATED_BYTES = 85 * MiB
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
    text = value.replace("\x00", "").strip()
    return text or None


def _opt_int(value: str | None) -> int | None:
    text = _clean(value)
    return int(text.replace(",", "")) if text is not None else None


def _opt_dec(value: str | None) -> Decimal | None:
    text = _clean(value)
    if text is None:
        return None
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal in EPA cases CSV: {value!r}") from exc


def _opt_date(value: str | None) -> datetime.date | None:
    text = _clean(value)
    if text is None:
        return None
    match = _MDY_RE.match(text)
    if not match:
        raise ValueError(f"unrecognized date format in EPA cases CSV: {value!r}")
    return datetime.date(int(match.group(3)), int(match.group(1)), int(match.group(2)))


def _open_csv(zip_path: Path, member: str) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(zip_path) as zf, zf.open(member) as raw:
        reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""))
        yield from reader


def iter_enforcements(zip_path: Path, snapshot_id: Any) -> Iterator[tuple[Any, ...]]:
    for rec in _open_csv(zip_path, "CASE_ENFORCEMENTS.csv"):
        yield (
            snapshot_id,
            _clean(rec.get("ACTIVITY_ID")),
            _clean(rec.get("ACTIVITY_NAME")),
            _clean(rec.get("STATE_CODE")),
            _clean(rec.get("REGION_CODE")),
            _opt_int(rec.get("FISCAL_YEAR")),
            _clean(rec.get("CASE_NUMBER")),
            _clean(rec.get("CASE_NAME")),
            _clean(rec.get("ACTIVITY_TYPE_CODE")),
            _clean(rec.get("ACTIVITY_TYPE_DESC")),
            _clean(rec.get("ACTIVITY_STATUS_CODE")),
            _clean(rec.get("ACTIVITY_STATUS_DESC")),
            _opt_date(rec.get("ACTIVITY_STATUS_DATE")),
            _clean(rec.get("LEAD")),
            _opt_date(rec.get("CASE_STATUS_DATE")),
            _clean(rec.get("DOJ_DOCKET_NMBR")),
            _clean(rec.get("ENF_OUTCOME_CODE")),
            _clean(rec.get("ENF_OUTCOME_DESC")),
            _opt_dec(rec.get("TOTAL_PENALTY_ASSESSED_AMT")),
            _opt_dec(rec.get("TOTAL_COST_RECOVERY_AMT")),
            _opt_dec(rec.get("TOTAL_COMP_ACTION_AMT")),
            _clean(rec.get("HQ_DIVISION")),
            _clean(rec.get("BRANCH")),
            _clean(rec.get("VOLUNTARY_SELF_DISCLOSURE_FLAG")),
            _clean(rec.get("MULTIMEDIA_FLAG")),
            _clean(rec.get("ENF_SUMMARY_TEXT")),
        )


def iter_facilities(zip_path: Path, snapshot_id: Any) -> Iterator[tuple[Any, ...]]:
    for row_num, rec in enumerate(_open_csv(zip_path, "CASE_FACILITIES.csv"), start=1):
        yield (
            snapshot_id,
            row_num,
            _clean(rec.get("ACTIVITY_ID")),
            _clean(rec.get("CASE_NUMBER")),
            _clean(rec.get("REGISTRY_ID")),
            _clean(rec.get("FACILITY_NAME")),
            _clean(rec.get("LOCATION_ADDRESS")),
            _clean(rec.get("CITY")),
            _clean(rec.get("STATE_CODE")),
            _clean(rec.get("ZIP")),
            _clean(rec.get("PRIMARY_SIC_CODE")),
            _clean(rec.get("PRIMARY_NAICS_CODE")),
        )


def iter_penalties(zip_path: Path, snapshot_id: Any) -> Iterator[tuple[Any, ...]]:
    for row_num, rec in enumerate(_open_csv(zip_path, "CASE_PENALTIES.csv"), start=1):
        yield (
            snapshot_id,
            row_num,
            _clean(rec.get("ACTIVITY_ID")),
            _clean(rec.get("CASE_NUMBER")),
            _opt_dec(rec.get("FED_PENALTY")),
            _opt_dec(rec.get("ST_LCL_PENALTY")),
            _opt_dec(rec.get("TOTAL_SEP")),
            _opt_dec(rec.get("COMPLIANCE_ACTION_COST")),
            _opt_dec(rec.get("FEDERAL_COST_RECOVERY_AMT")),
            _opt_dec(rec.get("STATE_LOCAL_COST_RECOVERY_AMT")),
            _opt_dec(rec.get("PENALTY_COLLECTED_AMT")),
        )


def iter_defendants(zip_path: Path, snapshot_id: Any) -> Iterator[tuple[Any, ...]]:
    for row_num, rec in enumerate(_open_csv(zip_path, "CASE_DEFENDANTS.csv"), start=1):
        yield (
            snapshot_id,
            row_num,
            _clean(rec.get("ACTIVITY_ID")),
            _clean(rec.get("CASE_NUMBER")),
            _clean(rec.get("DEFENDANT_NAME")),
            _clean(rec.get("NAMED_IN_COMPLAINT_FLAG")),
            _clean(rec.get("NAMED_IN_SETTLEMENT_FLAG")),
        )


class EpaCasesConnector(BaseConnector):
    """10-stage Connector loading ``case_downloads.zip`` into ``fact.epa_case_*``."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        refresh: bool = False,
        client: EpaCasesClient | None = None,
        retain_dir: Path | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.refresh = refresh
        self.retain_dir = retain_dir or (Path(settings.data_root) / "epa" / "cases")
        self._client = client or EpaCasesClient()
        self._report = report or (lambda text: None)
        self._artifact: dict[str, Any] | None = None

    def run_parameters(self) -> dict[str, Any]:
        return {"product": "case_downloads", "refresh": self.refresh}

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
                database_multiplier=4.0,
                reserve_bytes=2 * 1024 * MiB,
            )
            if not preview["approved"]:
                raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._artifact is not None:
            return ctx
        self.retain_dir.mkdir(parents=True, exist_ok=True)
        existing_local = self.retain_dir / "case_downloads.zip"
        if existing_local.exists() and not self.refresh:
            self._report("Registering local EPA case_downloads.zip")
            url, size, tmp_dest = self._client.url, existing_local.stat().st_size, existing_local
        else:
            self._report("Downloading EPA case_downloads.zip")
            tmp_dest = self.retain_dir / "case_downloads.download.zip"
            url, size = self._client.stream_zip(tmp_dest)
        checksum = _sha256_file(tmp_dest)
        final_path = retained_path(self.retain_dir / "case_downloads.zip", checksum)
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
            metadata={"archive": "case_downloads.zip"},
        )
        self._artifact = {"artifact_id": saved["artifact_id"], "local_path": str(final_path)}
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._artifact is not None
        run = self.start_run()
        snapshot_id = uuid4()
        zip_path = Path(self._artifact["local_path"])
        self._report("Loading EPA enforcement cases via COPY")
        with connect() as conn:
            counts = repo.replace_snapshot(
                conn,
                snapshot_id=snapshot_id,
                source_url=self._client.url,
                artifact_id=self._artifact["artifact_id"],
                run_id=run.run_id,
                enforcements=iter_enforcements(zip_path, snapshot_id),
                facilities=iter_facilities(zip_path, snapshot_id),
                penalties=iter_penalties(zip_path, snapshot_id),
                defendants=iter_defendants(zip_path, snapshot_id),
            )
            mark_artifacts_loaded([self._artifact["artifact_id"]], conn=conn)
            conn.commit()
        total = sum(counts.values())
        self.result = {"snapshot_id": str(snapshot_id), **counts, "total_rows": total}
        run.record_count = total
        run.record_target("fact.epa_case_enforcement", "all", parsed=counts["enforcements"], inserted=counts["enforcements"])
        return ctx
