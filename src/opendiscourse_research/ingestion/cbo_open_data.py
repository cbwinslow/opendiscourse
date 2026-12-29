"""Loader for the official CBO Open Data repository (``US-CBO/cbo-data``).

Downloads (or reloads from ``DATA_ROOT``) all 13 official Congressional Budget
Office tidy CSV datasets (83 CSV distributions across published vintages),
including ``spending_detail`` keyed by Treasury Identification Number (``tin``).
Every row retains its exact original CSV dictionary in ``raw_record`` JSONB.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

from ..artifact_storage import retained_path
from ..config import settings
from ..db import connect
from ..providers.cbo_open_data import CATALOG_URL, RAW_BASE_URL, CboOpenDataClient
from ..repositories.artifacts import mark_artifacts_loaded
from ..repositories.legislation import register_artifact
from ..spans import traced

SOURCE_ID = "cbo.open_data"
YEAR_RE = re.compile(r"(19|20)\d{2}")


@dataclass(frozen=True, slots=True)
class CboDistribution:
    """Single CSV distribution listed in ``US-CBO/cbo-data/catalog.json``."""

    dataset_identifier: str
    publication_id: str | None
    vintage: str
    file_type: str | None
    file_name: str
    relative_path: str

    @property
    def download_url(self) -> str:
        return f"{RAW_BASE_URL}/{self.relative_path.lstrip('/')}"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_catalog_distributions(catalog: dict[str, Any]) -> list[CboDistribution]:
    """Flatten every CSV distribution in ``catalog.json`` into typed entries."""
    out: list[CboDistribution] = []
    for ds in catalog.get("datasets", []):
        ident = str(ds["identifier"]).strip()
        pub_id = str(ds["publication_id"]).strip() if ds.get("publication_id") else None
        for dist in ds.get("distribution", []):
            if str(dist.get("format", "")).upper() != "CSV":
                continue
            rel = str(dist["downloadURL"]).strip()
            vintage = str(dist.get("vintage") or "unknown").strip()
            file_type = str(dist["file_type"]).strip() if dist.get("file_type") else None
            title = str(dist.get("title") or Path(rel).name).strip()
            out.append(
                CboDistribution(
                    dataset_identifier=ident,
                    publication_id=pub_id,
                    vintage=vintage,
                    file_type=file_type,
                    file_name=title,
                    relative_path=rel,
                )
            )
    return out


def parse_period_year(period_text: str | None) -> int | None:
    """Extract a 4-digit year from CBO period strings like ``FY2026`` or ``2025-Q1``."""
    if not period_text:
        return None
    match = YEAR_RE.search(period_text)
    return int(match.group(0)) if match else None


def parse_float(raw: str | None) -> float | None:
    """Parse a numeric CSV field, returning ``None`` for blanks or non-numeric markers."""
    if raw is None:
        return None
    cleaned = raw.strip().replace(",", "")
    if not cleaned or cleaned.lower() in {"na", "n/a", "null", "none", ".", "-"}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


@traced("copy", "cbo.observation_csv")
def _copy_observation_csv(
    cur: psycopg.Cursor,
    *,
    snapshot_id: uuid.UUID,
    file_id: uuid.UUID,
    dist: CboDistribution,
    csv_path: Path,
) -> int:
    count = 0
    with (
        cur.copy(
            """
            COPY fact.cbo_open_data_observation (
                snapshot_id, file_id, row_number, dataset_identifier,
                vintage, file_type, period_text, period_year,
                variable, value_num, value_text, raw_record
            ) FROM STDIN
            """
        ) as copy,
        csv_path.open("r", encoding="utf-8-sig", newline="") as fh,
    ):
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader, start=1):
            period_text = (
                row.get("date") or row.get("period") or row.get("year") or ""
            ).strip()
            variable = (row.get("variable") or row.get("series") or "").strip()
            val_text = row.get("value")
            copy.write_row(
                (
                    snapshot_id,
                    file_id,
                    idx,
                    dist.dataset_identifier,
                    dist.vintage,
                    dist.file_type,
                    period_text,
                    parse_period_year(period_text),
                    variable,
                    parse_float(val_text),
                    val_text,
                    json.dumps(row),
                )
            )
            count += 1
    return count


@traced("copy", "cbo.spending_detail_csv")
def _copy_spending_detail_csv(
    cur: psycopg.Cursor,
    *,
    snapshot_id: uuid.UUID,
    file_id: uuid.UUID,
    dist: CboDistribution,
    csv_path: Path,
) -> int:
    count = 0
    with (
        cur.copy(
            """
            COPY fact.cbo_spending_account_projection (
                snapshot_id, file_id, row_number, vintage, period_text, fiscal_year,
                tin, title, disc_or_mand, category, agency, bureau,
                function_code, subfunction_code, off_budget,
                budget_authority_millions, outlays_millions, raw_record
            ) FROM STDIN
            """
        ) as copy,
        csv_path.open("r", encoding="utf-8-sig", newline="") as fh,
    ):
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader, start=1):
            period_text = (row.get("date") or "").strip()
            copy.write_row(
                (
                    snapshot_id,
                    file_id,
                    idx,
                    dist.vintage,
                    period_text,
                    parse_period_year(period_text),
                    (row.get("tin") or "").strip() or None,
                    (row.get("title") or "").strip() or None,
                    (row.get("disc_or_mand") or "").strip() or None,
                    (row.get("category") or "").strip() or None,
                    (row.get("agency") or "").strip() or None,
                    (row.get("bureau") or "").strip() or None,
                    (row.get("function_code") or "").strip() or None,
                    (row.get("subfunction_code") or "").strip() or None,
                    (row.get("off_budget") or "").strip() or None,
                    parse_float(row.get("budget_authority")),
                    parse_float(row.get("outlays")),
                    json.dumps(row),
                )
            )
            count += 1
    return count


def load_cbo_open_data(
    *,
    data_root: Path | None = None,
    download: bool = True,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Fetch, archive, and load all 13 datasets from ``US-CBO/cbo-data``."""
    report = progress or (lambda _msg: None)
    root = data_root or (Path(settings.data_root) / "cbo" / "open_data")
    root.mkdir(parents=True, exist_ok=True)
    catalog_path = root / "catalog.json"

    client = CboOpenDataClient()
    try:
        if download or not catalog_path.exists():
            report("Fetching US-CBO/cbo-data catalog.json...")
            catalog = client.fetch_catalog()
            catalog_path.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
        else:
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

        distributions = parse_catalog_distributions(catalog)
        if not distributions:
            raise RuntimeError("No CSV distributions found in CBO catalog.json")

        local_files: list[tuple[CboDistribution, Path, str, int]] = []
        for idx, dist in enumerate(distributions, start=1):
            dest = root / dist.relative_path
            if download or not dest.exists():
                report(
                    f"Downloading CBO CSV {idx}/{len(distributions)}: "
                    f"{dist.dataset_identifier}/{dist.file_name}"
                )
                client.download_file(dist.relative_path, dest)
            checksum = _sha256_file(dest)
            byte_size = dest.stat().st_size
            local_files.append((dist, dest, checksum, byte_size))
    finally:
        client.close()

    snapshot_id = uuid.uuid4()
    run_id = uuid.uuid4()
    series_rows = 0
    spending_rows = 0
    dataset_names = {d.dataset_identifier for d in distributions}

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingest.run (run_id, dataset_id, mode, status, parameters) "
                "VALUES (%s, %s, 'backfill', 'running', %s::jsonb)",
                (
                    run_id,
                    SOURCE_ID,
                    json.dumps(
                        {
                            "operation": "load-cbo-open-data",
                            "source_url": CATALOG_URL,
                            "dataset_count": len(dataset_names),
                            "file_count": len(local_files),
                        }
                    ),
                ),
            )
            cur.execute(
                """
                INSERT INTO fact.cbo_open_data_snapshot (
                    snapshot_id, source_run_id, catalog_generated_at,
                    dataset_count, file_count
                ) VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    snapshot_id,
                    run_id,
                    catalog.get("generated"),
                    len(dataset_names),
                    len(local_files),
                ),
            )
        conn.commit()

        try:
            for idx, (dist, csv_path, checksum, byte_size) in enumerate(
                local_files, start=1
            ):
                report(
                    f"Loading CBO CSV {idx}/{len(local_files)}: "
                    f"{dist.dataset_identifier}/{dist.file_name}"
                )
                final_path = retained_path(csv_path, checksum)
                if csv_path != final_path:
                    if not final_path.exists():
                        csv_path.replace(final_path)
                    csv_path = final_path
                stored_path = str(csv_path)
                artifact = register_artifact(
                    SOURCE_ID,
                    dist.download_url,
                    stored_path,
                    f"cbo-{dist.dataset_identifier}-{dist.vintage}-{dist.file_name}",
                    status="downloaded",
                    checksum_sha256=checksum,
                    bytes_downloaded=byte_size,
                    content_type="text/csv",
                    metadata={
                        "dataset_identifier": dist.dataset_identifier,
                        "vintage": dist.vintage,
                        "file_type": dist.file_type,
                        "file_name": dist.file_name,
                    },
                    conn=conn,
                )
                artifact_id = artifact["artifact_id"]
                mark_artifacts_loaded([artifact_id], conn=conn)
                file_id = uuid.uuid4()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO fact.cbo_open_data_file (
                            file_id, snapshot_id, dataset_identifier, publication_id,
                            vintage, file_type, file_name, download_url, source_artifact_id
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            file_id,
                            snapshot_id,
                            dist.dataset_identifier,
                            dist.publication_id,
                            dist.vintage,
                            dist.file_type,
                            dist.file_name,
                            dist.download_url,
                            artifact_id,
                        ),
                    )
                    if dist.dataset_identifier == "spending_detail":
                        row_count = _copy_spending_detail_csv(
                            cur,
                            snapshot_id=snapshot_id,
                            file_id=file_id,
                            dist=dist,
                            csv_path=csv_path,
                        )
                        spending_rows += row_count
                    else:
                        row_count = _copy_observation_csv(
                            cur,
                            snapshot_id=snapshot_id,
                            file_id=file_id,
                            dist=dist,
                            csv_path=csv_path,
                        )
                        series_rows += row_count

                    cur.execute(
                        "UPDATE fact.cbo_open_data_file SET row_count = %s WHERE file_id = %s",
                        (row_count, file_id),
                    )

            total_rows = series_rows + spending_rows
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE fact.cbo_open_data_snapshot
                    SET series_row_count = %s,
                        spending_account_row_count = %s,
                        total_row_count = %s
                    WHERE snapshot_id = %s
                    """,
                    (series_rows, spending_rows, total_rows, snapshot_id),
                )
                cur.execute(
                    """
                    UPDATE ingest.run
                    SET status = 'succeeded', record_count = %s, finished_at = now()
                    WHERE run_id = %s
                    """,
                    (total_rows, run_id),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE ingest.run
                    SET status = 'failed', finished_at = now()
                    WHERE run_id = %s
                    """,
                    (run_id,),
                )
            conn.commit()
            raise

    return {
        "snapshot_id": str(snapshot_id),
        "dataset_count": len(dataset_names),
        "file_count": len(local_files),
        "series_row_count": series_rows,
        "spending_account_row_count": spending_rows,
        "total_row_count": series_rows + spending_rows,
    }
