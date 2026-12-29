"""DOJ Foreign Agents Registration Act (FARA) Connector (``doj.fara``).

Streams all 4 official daily bulk CSV ZIPs (~5 MB total, ~225K rows) from
``https://efile.fara.gov/bulk/zip/`` into typed PostgreSQL tables via ``COPY``.
Rows with DOJ's occasional unescaped-quote shift (e.g. non-date text inside a
date column) preserve their exact original line in ``raw_record`` JSONB rather
than failing the load or silently dropping data.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..artifact_storage import retained_path
from ..config import settings
from ..db import connect
from ..providers.doj_fara import FILES, DojFaraClient
from ..repositories import doj_fara as repo
from ..repositories.artifacts import mark_artifacts_loaded
from ..repositories.legislation import register_artifact
from .connector import BaseConnector

SOURCE_ID = "doj.fara"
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


def _opt_date(value: str | None) -> tuple[datetime.date | None, bool]:
    """Parse ``MM/DD/YYYY``; returns ``(date_or_none, was_invalid)``."""
    text = _clean(value)
    if text is None:
        return None, False
    match = _MDY_RE.match(text)
    if not match:
        return None, True
    try:
        return datetime.date(int(match.group(3)), int(match.group(1)), int(match.group(2))), False
    except ValueError:
        return None, True


def parse_row(
    key: str,
    snapshot_id: Any,
    row_number: int,
    record: dict[str | None, Any],
) -> tuple[tuple[Any, ...], bool]:
    """Convert one CSV row dict into a typed COPY tuple and ``shifted`` flag."""
    shifted = bool(record.get(None))

    def d(col: str) -> datetime.date | None:
        nonlocal shifted
        val, bad = _opt_date(record.get(col))
        if bad:
            shifted = True
        return val

    def s(col: str) -> str | None:
        return _clean(record.get(col))

    if key == "registrants":
        base: tuple[Any, ...] = (
            snapshot_id, row_number, s("Registration Number"), d("Registration Date"),
            d("Termination Date"), s("Name"), s("Business Name"), s("Address 1"),
            s("Address 2"), s("City"), s("State"), s("Zip"),
        )
    elif key == "foreign_principals":
        base = (
            snapshot_id, row_number, d("Foreign Principal Termination Date"), s("Foreign Principal"),
            d("Foreign Principal Registration Date"), s("Country/Location Represented"),
            s("Registration Number"), d("Registrant Date"), s("Registrant Name"),
            s("Address 1"), s("Address 2"), s("City"), s("State"), s("Zip"),
        )
    elif key == "short_forms":
        base = (
            snapshot_id, row_number, d("Short Form Termination Date"), d("Short Form Date"),
            s("Short Form Last Name"), s("Short Form First Name"), s("Registration Number"),
            d("Registration Date"), s("Registrant Name"), s("Address 1"), s("Address 2"),
            s("City"), s("State"), s("Zip"),
        )
    elif key == "documents":
        base = (
            snapshot_id, row_number, d("Date Stamped"), s("Registrant Name"),
            s("Registration Number"), s("Document Type"), s("Short Form Name"),
            s("Foreign Principal Name"), s("Foreign Principal Country"), s("URL"),
        )
    else:
        raise ValueError(f"Unknown DOJ FARA table key: {key}")

    raw_json = json.dumps({str(k): v for k, v in record.items()}) if shifted else None
    return (*base, raw_json), shifted


def _default_zip_path(url: str) -> Path:
    return Path(settings.data_root) / "doj" / "fara" / url.rsplit("/", 1)[-1]


def load_doj_fara(
    *,
    download: bool = True,
    client: DojFaraClient | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Download/retain and load all 4 DOJ FARA bulk CSV archives."""
    report = progress or (lambda _msg: None)
    owns_client = client is None
    api = client or DojFaraClient()
    retained: dict[str, tuple[str, Path, str, int]] = {}
    try:
        for key, url in FILES.items():
            dest = _default_zip_path(url)
            if not dest.exists():
                if not download:
                    raise FileNotFoundError(f"DOJ FARA archive for {key} not found at {dest}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                report(f"Downloading FARA {key}: {url}")
                api.stream_url(url, dest)
            checksum = _sha256_file(dest)
            final_path = retained_path(dest, checksum)
            if dest != final_path:
                if not final_path.exists():
                    dest.replace(final_path)
                dest = final_path
            retained[key] = (url, dest, checksum, dest.stat().st_size)
    finally:
        if owns_client:
            api.close()

    with connect() as conn:
        run_id = uuid4()
        snapshot_id = uuid4()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingest.run (run_id, dataset_id, mode, status, parameters) "
                "VALUES (%s, %s, 'backfill', 'running', '{}'::jsonb)",
                (run_id, SOURCE_ID),
            )
        conn.commit()

        artifact_ids: list[Any] = []
        for key, (url, dest, checksum, byte_size) in retained.items():
            art = register_artifact(
                SOURCE_ID,
                url,
                str(dest),
                f"doj-fara-{key}",
                status="downloaded",
                checksum_sha256=checksum,
                bytes_downloaded=byte_size,
                content_type="application/zip",
                metadata={"filename": dest.name, "table_key": key},
                conn=conn,
            )
            artifact_ids.append(art["artifact_id"])

        counts: dict[str, int] = {}
        shifted_total = 0
        try:
            repo.insert_snapshot(conn, snapshot_id=snapshot_id, source_run_id=run_id)
            for key, (_, dest, _, _) in retained.items():
                with zipfile.ZipFile(dest) as zf:
                    csv_name = zf.namelist()[0]
                    with zf.open(csv_name) as raw:
                        reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""))

                        def _iter_rows(rdr: csv.DictReader[str] = reader, tbl_key: str = key):
                            nonlocal shifted_total
                            for row_num, rec in enumerate(rdr, start=1):
                                tup, is_shifted = parse_row(tbl_key, snapshot_id, row_num, rec)
                                if is_shifted:
                                    shifted_total += 1
                                yield tup

                        counts[key] = repo.copy_table(conn, key, _iter_rows())
                report(f"FARA {key}: {counts[key]:,} rows")

            repo.update_snapshot_totals(
                conn,
                snapshot_id=snapshot_id,
                registrant_count=counts["registrants"],
                foreign_principal_count=counts["foreign_principals"],
                short_form_count=counts["short_forms"],
                document_count=counts["documents"],
                shifted_row_count=shifted_total,
            )
            total = sum(counts.values())
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ingest.run SET status = 'succeeded', record_count = %s, finished_at = now() "
                    "WHERE run_id = %s",
                    (total, run_id),
                )
            mark_artifacts_loaded(artifact_ids, conn=conn)
            conn.commit()
        except Exception as exc:
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ingest.run SET status = 'failed', error_message = %s, finished_at = now() "
                    "WHERE run_id = %s",
                    (str(exc), run_id),
                )
            conn.commit()
            raise

    return {
        "snapshot_id": str(snapshot_id),
        "run_id": str(run_id),
        "counts": counts,
        "total_rows": sum(counts.values()),
        "shifted_rows": shifted_total,
    }


class DojFaraConnector(BaseConnector):
    """Connector wrapper for ``doj.fara``."""

    source_id = SOURCE_ID
