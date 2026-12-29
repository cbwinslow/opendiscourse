"""EPA Toxics Release Inventory (Basic Plus) Connector (``epa.tri``).

Discovers every annual ZIP (1987-present) from EPA's ``#select_year`` dropdown,
retains each archive with SHA-256 checksums, and streams all 10 tab-delimited
file types (``1a``, ``1b``, ``2a``, ``2b``, ``3a``, ``3b``, ``3c``, ``4``, ``5``,
``6``) into PostgreSQL preserving every published column verbatim in ``payload``.
"""

from __future__ import annotations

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
from ..providers.epa_tri import EpaTriClient
from ..repositories import epa_tri as repo
from ..repositories.artifacts import mark_artifacts_loaded
from ..repositories.legislation import register_artifact
from .connector import BaseConnector

SOURCE_ID = "epa.tri"
ARTIFACT_KEY_PREFIX = "epa-tri-basic-plus"
_MEMBER_RE = re.compile(r"us_([1-6][abc]?)_(\d{4})\.txt$", re.IGNORECASE)
_NUM_PREFIX_RE = re.compile(r"^\d+\.\s*")
_STAMP_RE = re.compile(r"^\d{8}$")
_WS_RE = re.compile(r"\s+")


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


def _opt_float(value: str | None) -> float | None:
    text = _clean(value)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _canon(header: str) -> str:
    """Normalize an EPA numbered header like ``'14. FACILITY  STATE'`` -> ``'FACILITY STATE'``."""
    stripped = _NUM_PREFIX_RE.sub("", header.replace("\x92", "'").strip())
    return _WS_RE.sub(" ", stripped).upper()


def parse_header(line: str) -> tuple[list[str], str | None, str | None]:
    """Parse the first line of an EPA TRI Basic Plus ``.txt`` file.

    Returns ``(headers, epa_stamp, notice)``. When a file only holds a notice
    (such as ``US_3b_2025.txt`` explaining 3B ended in 2010), ``headers`` is
    empty and ``notice`` holds the text.
    """
    raw = line.rstrip("\r\n")
    if "\t" not in raw:
        return [], None, raw.strip() or None
    cols = [c.strip() for c in raw.split("\t")]
    while cols and cols[-1] == "":
        cols.pop()
    epa_stamp: str | None = None
    if cols and _STAMP_RE.match(cols[-1]):
        epa_stamp = cols.pop()
    return cols, epa_stamp, None


def _build_payload_and_keys(
    headers: list[str],
    canon_headers: list[str],
    values: list[str],
) -> tuple[dict[str, str], dict[str, Any]]:
    """Build a verbatim ``payload`` dict and extracted typed join keys.

    Any trailing columns beyond ``len(headers)`` are preserved as ``_extra_N``
    so no published field is ever silently dropped.
    """
    payload: dict[str, str] = {}
    lookup: dict[str, str] = {}
    for idx, hdr in enumerate(headers):
        val = values[idx].strip() if idx < len(values) else ""
        if val != "":
            payload[hdr] = val
            lookup[canon_headers[idx]] = val
    for extra_idx in range(len(headers), len(values)):
        val = values[extra_idx].strip()
        if val != "":
            payload[f"_extra_{extra_idx - len(headers) + 1}"] = val

    def first(*names: str) -> str | None:
        for name in names:
            v = lookup.get(name)
            if v:
                return v
        return None

    keys = {
        "form_type": first("FORM TYPE"),
        "trifid": first("TRIFID", "TRIFD"),
        "document_control_number": first("DOCUMENT CONTROL NUMBER"),
        "facility_name": first("FACILITY NAME", "NAME"),
        "city": first("FACILITY CITY", "CITY"),
        "county": first("FACILITY COUNTY", "COUNTY"),
        "state": first("FACILITY STATE", "STATE"),
        "zip_code": first("FACILITY ZIP CODE", "ZIP CODE"),
        "latitude": _opt_float(first("LATITUDE")),
        "longitude": _opt_float(first("LONGITUDE")),
        "primary_naics": first("PRIMARY NAICS CODE", "PRIMARY NAICS"),
        "cas_number": first("CAS NUMBER"),
        "tri_chem_id": first("TRI_CHEM_ID"),
        "chemical_name": first("CHEMICAL NAME"),
        "parent_company_name": first("STANDARDIZED PARENT COMPANY NAME", "PARENT COMPANY NAME"),
    }
    return payload, keys


def _default_zip_path(year: int) -> Path:
    return Path(settings.data_root) / "epa" / "tri" / f"us_{year}.zip"


def load_epa_tri_year(
    year: int,
    url: str,
    *,
    path: Path | None = None,
    download: bool = True,
    client: EpaTriClient | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Download/retain and load one annual EPA TRI Basic Plus ZIP."""
    report = progress or (lambda _msg: None)
    dest = path or _default_zip_path(year)
    if not dest.exists():
        retained = sorted(dest.parent.glob(f"us_{year}.*.zip"))
        if retained:
            dest = retained[-1]
    owns_client = client is None
    api = client or EpaTriClient()
    try:
        if not dest.exists():
            if not download:
                raise FileNotFoundError(f"EPA TRI ZIP for {year} not found at {dest}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            report(f"Downloading TRI {year}: {url}")
            api.stream_url(url, dest)
        checksum = _sha256_file(dest)
        final_path = retained_path(dest, checksum)
        if dest != final_path:
            if not final_path.exists():
                dest.replace(final_path)
            dest = final_path
        byte_size = dest.stat().st_size
    finally:
        if owns_client:
            api.close()

    with connect() as conn:
        run_id = uuid4()
        snapshot_id = uuid4()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingest.run (run_id, dataset_id, mode, status, parameters) "
                "VALUES (%s, %s, 'backfill', 'running', %s::jsonb)",
                (run_id, SOURCE_ID, json.dumps({"reporting_year": year})),
            )
        conn.commit()
        artifact = register_artifact(
            SOURCE_ID,
            url,
            str(dest),
            f"{ARTIFACT_KEY_PREFIX}-{year}",
            status="downloaded",
            checksum_sha256=checksum,
            bytes_downloaded=byte_size,
            content_type="application/zip",
            metadata={"filename": dest.name, "reporting_year": year},
            conn=conn,
        )
        try:
            repo.insert_snapshot(
                conn,
                snapshot_id=snapshot_id,
                reporting_year=year,
                epa_version_date=None,
                source_url=url,
                source_artifact_id=artifact["artifact_id"],
                source_run_id=run_id,
            )
            file_count = 0
            total_rows = 0
            epa_version_date: str | None = None
            with zipfile.ZipFile(dest) as zf:
                for member in sorted(zf.namelist()):
                    m = _MEMBER_RE.search(member)
                    if not m:
                        continue
                    file_type = m.group(1).lower()
                    file_count += 1
                    with zf.open(member) as raw:
                        text_stream = io.TextIOWrapper(raw, encoding="latin-1", errors="replace", newline="")
                        header_line = text_stream.readline()
                        headers, epa_stamp, notice = parse_header(header_line)
                        if epa_stamp and not epa_version_date:
                            epa_version_date = epa_stamp
                        if not headers:
                            repo.insert_file(
                                conn,
                                snapshot_id=snapshot_id,
                                file_type=file_type,
                                member_name=member,
                                header_count=0,
                                row_count=0,
                                epa_stamp=epa_stamp,
                                headers=[],
                                notes=notice,
                            )
                            continue
                        canon_headers = [_canon(h) for h in headers]

                        def _iter_rows(
                            stream: io.TextIOWrapper = text_stream,
                            hdrs: list[str] = headers,
                            chdrs: list[str] = canon_headers,
                            ftype: str = file_type,
                        ):
                            for row_num, line in enumerate(stream, start=1):
                                stripped = line.rstrip("\r\n")
                                if not stripped:
                                    continue
                                values = stripped.split("\t")
                                payload, keys = _build_payload_and_keys(hdrs, chdrs, values)
                                yield (
                                    snapshot_id,
                                    year,
                                    ftype,
                                    row_num,
                                    keys["form_type"],
                                    keys["trifid"],
                                    keys["document_control_number"],
                                    keys["facility_name"],
                                    keys["city"],
                                    keys["county"],
                                    keys["state"],
                                    keys["zip_code"],
                                    keys["latitude"],
                                    keys["longitude"],
                                    keys["primary_naics"],
                                    keys["cas_number"],
                                    keys["tri_chem_id"],
                                    keys["chemical_name"],
                                    keys["parent_company_name"],
                                    json.dumps(payload),
                                )

                        copied = repo.copy_records(conn, _iter_rows())
                        repo.insert_file(
                            conn,
                            snapshot_id=snapshot_id,
                            file_type=file_type,
                            member_name=member,
                            header_count=len(headers),
                            row_count=copied,
                            epa_stamp=epa_stamp,
                            headers=headers,
                            notes=notice,
                        )
                        total_rows += copied
                        report(f"TRI {year} file {file_type}: {copied:,} rows")

            repo.update_snapshot_totals(
                conn,
                snapshot_id=snapshot_id,
                file_count=file_count,
                total_row_count=total_rows,
                epa_version_date=epa_version_date,
            )
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ingest.run SET status = 'succeeded', record_count = %s, finished_at = now() "
                    "WHERE run_id = %s",
                    (total_rows, run_id),
                )
            mark_artifacts_loaded([artifact["artifact_id"]], conn=conn)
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
        "reporting_year": year,
        "snapshot_id": str(snapshot_id),
        "run_id": str(run_id),
        "artifact_id": str(artifact["artifact_id"]),
        "file_count": file_count,
        "total_rows": total_rows,
        "bytes": byte_size,
        "checksum": checksum,
    }


def load_epa_tri(
    *,
    years: list[int] | None = None,
    download: bool = True,
    client: EpaTriClient | None = None,
    progress: Callable[[str], None] | None = None,
) -> list[dict[str, Any]]:
    """Discover and load requested EPA TRI Basic Plus years (all years when ``years`` is None)."""
    owns_client = client is None
    api = client or EpaTriClient()
    try:
        available = api.discover_years()
        target_years = sorted(years, reverse=True) if years else list(available.keys())
        missing = [y for y in target_years if y not in available]
        if missing:
            raise ValueError(f"EPA TRI reporting years not available on landing page: {missing}")
        results: list[dict[str, Any]] = []
        for year in target_years:
            results.append(
                load_epa_tri_year(
                    year,
                    available[year],
                    download=download,
                    client=api,
                    progress=progress,
                )
            )
        return results
    finally:
        if owns_client:
            api.close()


class EpaTriConnector(BaseConnector):
    """Connector wrapper for ``epa.tri``."""

    source_id = SOURCE_ID
