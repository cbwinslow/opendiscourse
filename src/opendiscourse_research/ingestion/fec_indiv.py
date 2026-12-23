"""Cold-tier FEC Individual Contributions (``indiv``) Parquet Connector (ADR 0007, Phase 10C).

Streams official FEC bulk ``indiv{yy}.zip`` archives from
``https://www.fec.gov/files/bulk-downloads/{cycle}/indiv{yy}.zip`` into
``DATA_ROOT``, registers the retained zip with SHA-256 in ``ingest.artifact``,
and writes atomic Zstd-compressed Parquet partitions under::

    DATA_ROOT/cold/fec_indiv/cycle=YYYY/part-*.parquet

Never loads raw individual rows into PostgreSQL ``stage.fec_row`` JSONB so the
hot database stays lean, and NEVER name-matches individual contributors to
``core.person``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..identitygate import require_person_join
from ..providers.fec import FecBulkClient
from ..repositories.legislation import register_artifact
from .connector import ConnectorContext
from .fec_bulk import FIELDS, INNER_MEMBER

SOURCE_ID = "fec.campaign_finance"
FAMILY = "indiv"
DEFAULT_RESERVE_BYTES = 300 * GiB
PARQUET_BATCH_SIZE = 250_000

FEC_INDIV_STATUTORY_NOTICE = (
    "52 U.S.C. 30111(a)(4): FEC individual contributor names and addresses may NOT "
    "be sold or used by any person for the purpose of soliciting contributions or "
    "for commercial purposes."
)


def parse_fec_date(raw: str | None) -> str | None:
    """Convert FEC ``MMDDYYYY`` date string into ISO ``YYYY-MM-DD``, or None if invalid."""
    text = (raw or "").strip()
    if len(text) != 8 or not text.isdigit():
        return None
    month = int(text[0:2])
    day = int(text[2:4])
    year = int(text[4:8])
    try:
        return dt.date(year, month, day).isoformat()
    except ValueError:
        return None


def parse_fec_amount(raw: str | None) -> float | None:
    """Parse an FEC dollar amount string into a float, or None if blank/unparseable."""
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_indiv_line(
    line: str,
    *,
    cycle: int,
    artifact_id: str,
    source_ordinal: int,
) -> dict[str, Any]:
    """Parse one pipe-delimited ``itcont.txt`` line into a typed Parquet record dict."""
    schema = FIELDS[FAMILY]
    parts = line.split("|")
    if len(parts) < len(schema):
        parts.extend([""] * (len(schema) - len(parts)))
    raw = dict(zip(schema, parts[: len(schema)], strict=True))
    zip_raw = raw["zip_code"].strip()
    zip5 = zip_raw[:5] if len(zip_raw) >= 5 and zip_raw[:5].isdigit() else None
    return {
        "cycle": cycle,
        "artifact_id": artifact_id,
        "source_ordinal": source_ordinal,
        "cmte_id": raw["cmte_id"].strip() or None,
        "amndt_ind": raw["amndt_ind"].strip() or None,
        "rpt_tp": raw["rpt_tp"].strip() or None,
        "transaction_pgi": raw["transaction_pgi"].strip() or None,
        "image_num": raw["image_num"].strip() or None,
        "transaction_tp": raw["transaction_tp"].strip() or None,
        "entity_tp": raw["entity_tp"].strip() or None,
        "name": raw["name"].strip() or None,
        "city": raw["city"].strip() or None,
        "state": raw["state"].strip().upper() or None,
        "zip_code": zip_raw or None,
        "zip5": zip5,
        "employer": raw["employer"].strip() or None,
        "occupation": raw["occupation"].strip() or None,
        "transaction_dt": parse_fec_date(raw["transaction_dt"]),
        "transaction_amt": parse_fec_amount(raw["transaction_amt"]),
        "other_id": raw["other_id"].strip() or None,
        "tran_id": raw["tran_id"].strip() or None,
        "file_num": raw["file_num"].strip() or None,
        "memo_cd": raw["memo_cd"].strip().upper() or None,
        "memo_text": raw["memo_text"].strip() or None,
        "sub_id": raw["sub_id"].strip() or None,
    }


def _select_zip_members(archive: ZipFile) -> list[str]:
    """Return the text member(s) containing Schedule A rows inside an ``indiv{yy}.zip``."""
    names = archive.namelist()
    preferred = INNER_MEMBER[FAMILY]
    if preferred in names:
        return [preferred]
    txt_members = sorted(
        n for n in names if n.lower().endswith(".txt") and not n.endswith("/") and "__MACOSX" not in n
    )
    if not txt_members:
        raise ValueError(f"No .txt members found in FEC indiv archive: {names[:10]}")
    return txt_members


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def write_indiv_zip_to_parquet(
    zip_path: Path,
    partition_dir: Path,
    *,
    cycle: int,
    artifact_id: str,
    checksum_sha256: str,
    batch_size: int = PARQUET_BATCH_SIZE,
) -> dict[str, Any]:
    """Stream an ``indiv{yy}.zip`` archive into Zstd Parquet files under ``partition_dir``.

    Writes to a sibling staging directory and atomically swaps ``partition_dir``
    only after verifying ``parquet_row_count == raw_line_count``.
    """
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError(
            "pyarrow is required to write cold-tier FEC indiv Parquet partitions. "
            "Install with: uv sync --extra analytics"
        ) from exc

    pa_schema = pa.schema(
        [
            ("cycle", pa.int32()),
            ("artifact_id", pa.string()),
            ("source_ordinal", pa.int64()),
            ("cmte_id", pa.string()),
            ("amndt_ind", pa.string()),
            ("rpt_tp", pa.string()),
            ("transaction_pgi", pa.string()),
            ("image_num", pa.string()),
            ("transaction_tp", pa.string()),
            ("entity_tp", pa.string()),
            ("name", pa.string()),
            ("city", pa.string()),
            ("state", pa.string()),
            ("zip_code", pa.string()),
            ("zip5", pa.string()),
            ("employer", pa.string()),
            ("occupation", pa.string()),
            ("transaction_dt", pa.string()),
            ("transaction_amt", pa.float64()),
            ("other_id", pa.string()),
            ("tran_id", pa.string()),
            ("file_num", pa.string()),
            ("memo_cd", pa.string()),
            ("memo_text", pa.string()),
            ("sub_id", pa.string()),
        ]
    )

    partition_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = partition_dir.parent / f".{partition_dir.name}.tmp-{checksum_sha256[:12]}"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    raw_line_count = 0
    parquet_row_count = 0
    part_idx = 0
    columns: dict[str, list[Any]] = {field.name: [] for field in pa_schema}

    def _flush() -> None:
        nonlocal part_idx, parquet_row_count
        if not columns["source_ordinal"]:
            return
        table = pa.Table.from_pydict(columns, schema=pa_schema)
        out_path = tmp_dir / f"part-{part_idx:05d}.parquet"
        pq.write_table(table, out_path, compression="zstd", compression_level=3)
        parquet_row_count += table.num_rows
        part_idx += 1
        for col in columns.values():
            col.clear()

    try:
        with ZipFile(zip_path) as archive:
            for member in _select_zip_members(archive):
                with archive.open(member) as binary:
                    for raw_bytes in binary:
                        line = (
                            raw_bytes.decode("utf-8", errors="replace")
                            .replace("\x00", "")
                            .rstrip("\r\n")
                        )
                        if not line:
                            continue
                        raw_line_count += 1
                        row = parse_indiv_line(
                            line,
                            cycle=cycle,
                            artifact_id=artifact_id,
                            source_ordinal=raw_line_count,
                        )
                        for key, val in row.items():
                            columns[key].append(val)
                        if len(columns["source_ordinal"]) >= batch_size:
                            _flush()
        _flush()

        if parquet_row_count != raw_line_count:
            raise RuntimeError(
                f"FEC indiv cycle {cycle} verification failed: "
                f"parquet_row_count={parquet_row_count} != raw_line_count={raw_line_count}"
            )

        manifest = {
            "source_id": "fec.individual_contributions",
            "cycle": cycle,
            "artifact_id": artifact_id,
            "checksum_sha256": checksum_sha256,
            "raw_line_count": raw_line_count,
            "parquet_row_count": parquet_row_count,
            "parquet_files": part_idx,
            "compression": "zstd",
            "generated_at": dt.datetime.now(dt.UTC).isoformat(),
            "notice": FEC_INDIV_STATUTORY_NOTICE,
        }
        (tmp_dir / "_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        backup_dir = partition_dir.parent / f".{partition_dir.name}.old"
        if backup_dir.exists():
            shutil.rmtree(backup_dir)
        if partition_dir.exists():
            partition_dir.rename(backup_dir)
        tmp_dir.rename(partition_dir)
        if backup_dir.exists():
            shutil.rmtree(backup_dir)
        return manifest
    except Exception:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        raise


class FecIndivParquetConnector:
    """10-stage Connector writing FEC ``indiv`` Schedule A rows to cold-tier Zstd Parquet."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        cycle: int = 2026,
        client: FecBulkClient | None = None,
        retain_dir: Path | None = None,
        cold_root: Path | None = None,
        reserve_bytes: int = DEFAULT_RESERVE_BYTES,
        force: bool = False,
        register_db_artifact: bool = True,
    ) -> None:
        if cycle < 1980 or cycle % 2 != 0:
            raise ValueError(f"FEC cycle must be an even year >= 1980, got {cycle}")
        self.cycle = cycle
        self._client = client or FecBulkClient(timeout=300.0)
        self._owns_client = client is None
        self.retain_dir = retain_dir or (Path(settings.data_root) / "fec" / str(cycle))
        self.cold_root = cold_root or (Path(settings.data_root) / "cold" / "fec_indiv")
        self.reserve_bytes = reserve_bytes
        self.force = force
        self.register_db_artifact = register_db_artifact
        self._url = ""
        self._size = 0
        self._checksum = ""
        self._artifact_id = ""
        self._retained_file: Path | None = None
        self._skipped = False
        self.result: dict[str, Any] = {}

    @property
    def partition_dir(self) -> Path:
        return self.cold_root / f"cycle={self.cycle}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        require_person_join(SOURCE_ID)
        self._url = self._client.archive_url(self.cycle, FAMILY)
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = (f"{FAMILY}-{self.cycle}",)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        manifest_path = self.partition_dir / "_manifest.json"
        if manifest_path.exists() and not self.force:
            self._skipped = True
            self.result = {
                "status": "skipped_existing",
                "cycle": self.cycle,
                "partition_dir": str(self.partition_dir),
                "manifest": json.loads(manifest_path.read_text(encoding="utf-8")),
            }
            return ctx

        self._size = self._client.size(self.cycle, FAMILY)
        preview = storage_preview(
            [RemoteObject(url=self._url, bytes=self._size)],
            raw_path=self.retain_dir,
            stage_multiplier=1.0,
            database_multiplier=1.2,
            reserve_bytes=self.reserve_bytes,
        )
        if not preview["approved"]:
            raise RuntimeError(
                f"capacity gate: {preview['reason']} for {preview['path']} "
                f"(need {preview['peak_required_bytes']} bytes, "
                f"{preview['filesystem_free_bytes']} free)"
            )
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._skipped:
            return ctx
        yy = self.cycle % 100
        tmp_zip = self.retain_dir / f".{FAMILY}{yy:02d}.download.zip"
        try:
            self._url, self._checksum, self._size = self._client.download_to_file(
                self.cycle, FAMILY, tmp_zip
            )
            dest = retained_path(self.retain_dir / f"{FAMILY}{yy:02d}.zip", self._checksum)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                tmp_zip.unlink(missing_ok=True)
            else:
                tmp_zip.replace(dest)
            self._retained_file = dest
        finally:
            if self._owns_client:
                self._client.close()
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._skipped or self._retained_file is None:
            return ctx
        if self.register_db_artifact:
            reg = register_artifact(
                SOURCE_ID,
                self._url,
                str(self._retained_file),
                f"fec-{FAMILY}-{self.cycle}",
                status="downloaded",
                checksum_sha256=self._checksum,
                bytes_downloaded=self._size,
                content_type="application/zip",
                metadata={
                    "family": FAMILY,
                    "cycle": self.cycle,
                    "storage_tier": "cold_parquet_duckdb",
                    "admission": "network",
                },
            )
            self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        else:
            self._artifact_id = f"local-{self._checksum[:16]}"
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._skipped or self._retained_file is None:
            return ctx
        with ZipFile(self._retained_file) as archive:
            members = _select_zip_members(archive)
            with archive.open(members[0]) as binary:
                first_line = binary.readline().decode("utf-8", errors="replace").strip()
                if not first_line:
                    raise ValueError(f"FEC indiv archive for {self.cycle} has empty first line")
                parse_indiv_line(
                    first_line,
                    cycle=self.cycle,
                    artifact_id=self._artifact_id,
                    source_ordinal=1,
                )
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._skipped or self._retained_file is None:
            return ctx
        manifest = write_indiv_zip_to_parquet(
            self._retained_file,
            self.partition_dir,
            cycle=self.cycle,
            artifact_id=self._artifact_id,
            checksum_sha256=self._checksum,
        )
        self.result = {
            "status": "published",
            "cycle": self.cycle,
            "artifact_id": self._artifact_id,
            "retained_file": str(self._retained_file),
            "partition_dir": str(self.partition_dir),
            "manifest": manifest,
        }
        return ctx

    def verify(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def checkpoint(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def report(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx
