"""EPA Safe Drinking Water Act (SDWA) Connector (``epa.sdwa``).

Streams all 11 published CSV files directly from inside the retained
``SDWA_latest_downloads.zip`` archive (~532 MiB compressed, ~4.9 GiB uncompressed,
zero auth) and bulk-loads them into typed PostgreSQL tables via ``COPY``.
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
from ..providers.epa_sdwa import EpaSdwaClient
from ..repositories import epa_sdwa as repo
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "epa.sdwa"
ARTIFACT_KEY = "epa-sdwa-downloads-zip"
ESTIMATED_BYTES = 560 * MiB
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


def _opt_dec(value: str | None) -> Decimal | None:
    text = _clean(value)
    if text is None:
        return None
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal in EPA SDWA CSV: {value!r}") from exc


def _opt_date(value: str | None) -> datetime.date | None:
    text = _clean(value)
    if text is None or text == "--->":
        # EPA uses "--->" in NON_COMPL_PER_END_DATE for ongoing/open-ended non-compliance.
        return None
    match = _MDY_RE.match(text)
    if not match:
        raise ValueError(f"unrecognized date format in EPA SDWA CSV: {value!r}")
    return datetime.date(int(match.group(3)), int(match.group(1)), int(match.group(2)))


def _open_csv(zip_path: Path, member: str) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(zip_path) as zf, zf.open(member) as raw:
        reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""))
        yield from reader


def _iter_member(
    zip_path: Path,
    member: str,
    snapshot_id: Any,
    mapping: tuple[tuple[str, Callable[[str | None], Any]], ...],
) -> Iterator[tuple[Any, ...]]:
    for row_num, rec in enumerate(_open_csv(zip_path, member), start=1):
        yield (snapshot_id, row_num, *(fn(rec.get(col)) for col, fn in mapping))


_MEMBER_SPECS: list[tuple[str, str, tuple[tuple[str, Callable[[str | None], Any]], ...]]] = [
    (
        "ref_codes",
        "SDWA_REF_CODE_VALUES.csv",
        (("VALUE_TYPE", _clean), ("VALUE_CODE", _clean), ("VALUE_DESCRIPTION", _clean)),
    ),
    (
        "ref_ansi",
        "SDWA_REF_ANSI_AREAS.csv",
        (
            ("ANSI_STATE_CODE", _clean),
            ("ANSI_ENTITY_CODE", _clean),
            ("ANSI_NAME", _clean),
            ("STATE_CODE", _clean),
        ),
    ),
    (
        "water_systems",
        "SDWA_PUB_WATER_SYSTEMS.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("PWS_NAME", _clean),
            ("PRIMACY_AGENCY_CODE", _clean), ("EPA_REGION", _clean), ("PWS_ACTIVITY_CODE", _clean),
            ("PWS_DEACTIVATION_DATE", _opt_date), ("PWS_TYPE_CODE", _clean),
            ("DBPR_SCHEDULE_CAT_CODE", _clean), ("CDS_ID", _clean), ("GW_SW_CODE", _clean),
            ("LT2_SCHEDULE_CAT_CODE", _clean), ("OWNER_TYPE_CODE", _clean),
            ("POPULATION_SERVED_COUNT", _opt_int), ("POP_CAT_2_CODE", _clean),
            ("POP_CAT_3_CODE", _clean), ("POP_CAT_4_CODE", _clean), ("POP_CAT_5_CODE", _clean),
            ("POP_CAT_11_CODE", _clean), ("PRIMACY_TYPE", _clean), ("PRIMARY_SOURCE_CODE", _clean),
            ("IS_GRANT_ELIGIBLE_IND", _clean), ("IS_WHOLESALER_IND", _clean),
            ("IS_SCHOOL_OR_DAYCARE_IND", _clean), ("SERVICE_CONNECTIONS_COUNT", _opt_int),
            ("SUBMISSION_STATUS_CODE", _clean), ("ORG_NAME", _clean), ("ADMIN_NAME", _clean),
            ("EMAIL_ADDR", _clean), ("PHONE_NUMBER", _clean), ("PHONE_EXT_NUMBER", _clean),
            ("FAX_NUMBER", _clean), ("ALT_PHONE_NUMBER", _clean), ("ADDRESS_LINE1", _clean),
            ("ADDRESS_LINE2", _clean), ("CITY_NAME", _clean), ("ZIP_CODE", _clean),
            ("COUNTRY_CODE", _clean), ("FIRST_REPORTED_DATE", _opt_date),
            ("LAST_REPORTED_DATE", _opt_date), ("STATE_CODE", _clean),
            ("SOURCE_WATER_PROTECTION_CODE", _clean), ("SOURCE_PROTECTION_BEGIN_DATE", _opt_date),
            ("OUTSTANDING_PERFORMER", _clean), ("OUTSTANDING_PERFORM_BEGIN_DATE", _opt_date),
            ("REDUCED_RTCR_MONITORING", _clean), ("REDUCED_MONITORING_BEGIN_DATE", _opt_date),
            ("REDUCED_MONITORING_END_DATE", _opt_date), ("SEASONAL_STARTUP_SYSTEM", _clean),
        ),
    ),
    (
        "geographic_areas",
        "SDWA_GEOGRAPHIC_AREAS.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("GEO_ID", _clean),
            ("AREA_TYPE_CODE", _clean), ("TRIBAL_CODE", _clean), ("STATE_SERVED", _clean),
            ("ANSI_ENTITY_CODE", _clean), ("ZIP_CODE_SERVED", _clean), ("CITY_SERVED", _clean),
            ("COUNTY_SERVED", _clean), ("LAST_REPORTED_DATE", _opt_date),
        ),
    ),
    (
        "service_areas",
        "SDWA_SERVICE_AREAS.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("SERVICE_AREA_TYPE_CODE", _clean),
            ("IS_PRIMARY_SERVICE_AREA_CODE", _clean), ("FIRST_REPORTED_DATE", _opt_date),
            ("LAST_REPORTED_DATE", _opt_date),
        ),
    ),
    (
        "facilities",
        "SDWA_FACILITIES.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("FACILITY_ID", _clean),
            ("FACILITY_NAME", _clean), ("STATE_FACILITY_ID", _clean), ("FACILITY_ACTIVITY_CODE", _clean),
            ("FACILITY_DEACTIVATION_DATE", _opt_date), ("FACILITY_TYPE_CODE", _clean),
            ("SUBMISSION_STATUS_CODE", _clean), ("IS_SOURCE_IND", _clean), ("WATER_TYPE_CODE", _clean),
            ("AVAILABILITY_CODE", _clean), ("SELLER_TREATMENT_CODE", _clean), ("SELLER_PWSID", _clean),
            ("SELLER_PWS_NAME", _clean), ("FILTRATION_STATUS_CODE", _clean),
            ("IS_SOURCE_TREATED_IND", _clean), ("FIRST_REPORTED_DATE", _opt_date),
            ("LAST_REPORTED_DATE", _opt_date),
        ),
    ),
    (
        "events",
        "SDWA_EVENTS_MILESTONES.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("EVENT_SCHEDULE_ID", _clean),
            ("EVENT_END_DATE", _opt_date), ("EVENT_ACTUAL_DATE", _opt_date),
            ("EVENT_COMMENTS_TEXT", _clean), ("EVENT_MILESTONE_CODE", _clean),
            ("EVENT_REASON_CODE", _clean), ("FIRST_REPORTED_DATE", _opt_date),
            ("LAST_REPORTED_DATE", _opt_date),
        ),
    ),
    (
        "lcr_samples",
        "SDWA_LCR_SAMPLES.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("SAMPLE_ID", _clean),
            ("SAMPLING_END_DATE", _opt_date), ("SAMPLING_START_DATE", _opt_date),
            ("RECONCILIATION_ID", _clean), ("SAMPLE_FIRST_REPORTED_DATE", _opt_date),
            ("SAMPLE_LAST_REPORTED_DATE", _opt_date), ("SAR_ID", _clean),
            ("CONTAMINANT_CODE", _clean), ("RESULT_SIGN_CODE", _clean),
            ("SAMPLE_MEASURE", _opt_dec), ("UNIT_OF_MEASURE", _clean),
            ("SAR_FIRST_REPORTED_DATE", _opt_date), ("SAR_LAST_REPORTED_DATE", _opt_date),
        ),
    ),
    (
        "pn_violations",
        "SDWA_PN_VIOLATION_ASSOC.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("PN_VIOLATION_ID", _clean),
            ("RELATED_VIOLATION_ID", _clean), ("COMPL_PER_BEGIN_DATE", _opt_date),
            ("COMPL_PER_END_DATE", _opt_date), ("NON_COMPL_PER_BEGIN_DATE", _opt_date),
            ("NON_COMPL_PER_END_DATE", _opt_date), ("VIOLATION_CODE", _clean),
            ("CONTAMINANT_CODE", _clean), ("FIRST_REPORTED_DATE", _opt_date),
            ("LAST_REPORTED_DATE", _opt_date),
        ),
    ),
    (
        "site_visits",
        "SDWA_SITE_VISITS.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("VISIT_ID", _clean),
            ("VISIT_DATE", _opt_date), ("AGENCY_TYPE_CODE", _clean), ("VISIT_REASON_CODE", _clean),
            ("MANAGEMENT_OPS_EVAL_CODE", _clean), ("SOURCE_WATER_EVAL_CODE", _clean),
            ("SECURITY_EVAL_CODE", _clean), ("PUMPS_EVAL_CODE", _clean), ("OTHER_EVAL_CODE", _clean),
            ("COMPLIANCE_EVAL_CODE", _clean), ("DATA_VERIFICATION_EVAL_CODE", _clean),
            ("TREATMENT_EVAL_CODE", _clean), ("FINISHED_WATER_STOR_EVAL_CODE", _clean),
            ("DISTRIBUTION_EVAL_CODE", _clean), ("FINANCIAL_EVAL_CODE", _clean),
            ("VISIT_COMMENTS", _clean), ("FIRST_REPORTED_DATE", _opt_date),
            ("LAST_REPORTED_DATE", _opt_date),
        ),
    ),
    (
        "violations",
        "SDWA_VIOLATIONS_ENFORCEMENT.csv",
        (
            ("SUBMISSIONYEARQUARTER", _clean), ("PWSID", _clean), ("VIOLATION_ID", _clean),
            ("FACILITY_ID", _clean), ("COMPL_PER_BEGIN_DATE", _opt_date),
            ("COMPL_PER_END_DATE", _opt_date), ("NON_COMPL_PER_BEGIN_DATE", _opt_date),
            ("NON_COMPL_PER_END_DATE", _opt_date), ("PWS_DEACTIVATION_DATE", _opt_date),
            ("VIOLATION_CODE", _clean), ("VIOLATION_CATEGORY_CODE", _clean),
            ("IS_HEALTH_BASED_IND", _clean), ("CONTAMINANT_CODE", _clean),
            ("VIOL_MEASURE", _opt_dec), ("UNIT_OF_MEASURE", _clean), ("FEDERAL_MCL", _clean),
            ("STATE_MCL", _clean), ("IS_MAJOR_VIOL_IND", _clean), ("SEVERITY_IND_CNT", _opt_int),
            ("CALCULATED_RTC_DATE", _opt_date), ("VIOLATION_STATUS", _clean),
            ("PUBLIC_NOTIFICATION_TIER", _clean), ("CALCULATED_PUB_NOTIF_TIER", _clean),
            ("VIOL_ORIGINATOR_CODE", _clean), ("SAMPLE_RESULT_ID", _clean),
            ("CORRECTIVE_ACTION_ID", _clean), ("RULE_CODE", _clean), ("RULE_GROUP_CODE", _clean),
            ("RULE_FAMILY_CODE", _clean), ("VIOL_FIRST_REPORTED_DATE", _opt_date),
            ("VIOL_LAST_REPORTED_DATE", _opt_date), ("ENFORCEMENT_ID", _clean),
            ("ENFORCEMENT_DATE", _opt_date), ("ENFORCEMENT_ACTION_TYPE_CODE", _clean),
            ("ENF_ACTION_CATEGORY", _clean), ("ENF_ORIGINATOR_CODE", _clean),
            ("ENF_FIRST_REPORTED_DATE", _opt_date), ("ENF_LAST_REPORTED_DATE", _opt_date),
        ),
    ),
]


def iter_all_streams(zip_path: Path, snapshot_id: Any) -> dict[str, Iterator[tuple[Any, ...]]]:
    """Return lazy row iterators for all 11 CSV members inside ``SDWA_latest_downloads.zip``."""
    return {
        key: _iter_member(zip_path, member, snapshot_id, mapping)
        for key, member, mapping in _MEMBER_SPECS
    }


def _default_zip_path() -> Path:
    return Path(settings.data_root) / "epa" / "sdwa" / "SDWA_latest_downloads.zip"


def load_epa_sdwa(
    *,
    zip_path: Path | None = None,
    download: bool = True,
    client: EpaSdwaClient | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Ensure ``SDWA_latest_downloads.zip`` is retained and load all 11 tables."""
    report = progress or (lambda _msg: None)
    dest = zip_path or _default_zip_path()
    owns_client = client is None
    api = client or EpaSdwaClient()
    try:
        if not dest.exists():
            if not download:
                raise FileNotFoundError(f"EPA SDWA archive not found at {dest}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            report(f"Downloading {api.url}")
            api.stream_zip(dest)
        checksum = _sha256_file(dest)
        final_path = retained_path(dest, checksum)
        if dest != final_path:
            if not final_path.exists():
                dest.replace(final_path)
            elif zip_path is None:
                dest.unlink()  # the same bytes are kept already; left here, it would stop every later download
            dest = final_path
        byte_size = dest.stat().st_size
        source_url = api.url
    finally:
        if owns_client:
            api.close()

    with connect() as conn:
        with conn.cursor() as cur:
            run_id = uuid4()
            cur.execute(
                "INSERT INTO ingest.run (run_id, dataset_id, mode, status, parameters) "
                "VALUES (%s, %s, 'backfill', 'running', '{}'::jsonb)",
                (run_id, SOURCE_ID),
            )
        conn.commit()
        artifact = register_artifact(
            SOURCE_ID,
            source_url,
            str(dest),
            ARTIFACT_KEY,
            status="downloaded",
            checksum_sha256=checksum,
            bytes_downloaded=byte_size,
            content_type="application/zip",
            metadata={"archive": dest.name},
            conn=conn,
        )
        artifact_id = artifact["artifact_id"]

        snapshot_id = uuid4()
        report("Loading all 11 EPA SDWA CSVs via COPY")
        try:
            counts = repo.replace_snapshot(
                conn,
                snapshot_id=snapshot_id,
                source_url=source_url,
                artifact_id=artifact_id,
                run_id=run_id,
                streams=iter_all_streams(dest, snapshot_id),
            )
            total_rows = sum(counts.values())
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ingest.run SET status = 'succeeded', record_count = %s, finished_at = now() "
                    "WHERE run_id = %s",
                    (total_rows, run_id),
                )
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

    return {"snapshot_id": str(snapshot_id), "total_rows": total_rows, **counts}


class EpaSdwaConnector(BaseConnector):
    """Connector wrapper for the official EPA Safe Drinking Water Act bulk ZIP."""

    source_id = SOURCE_ID

    def capacity_preview(self, ctx: ConnectorContext) -> dict[str, Any]:
        """Estimate disk footprint for the compressed ZIP and PostgreSQL tables."""
        return storage_preview(
            [RemoteObject(label=ARTIFACT_KEY, url="https://echo.epa.gov/files/echodownloads/SDWA_latest_downloads.zip",
                          estimated_bytes=ESTIMATED_BYTES)],
            unpack_multiplier=4.0,
        )

    def fetch(self, ctx: ConnectorContext) -> list[Any]:
        """Stream ``SDWA_latest_downloads.zip`` into ``DATA_ROOT`` if not already present."""
        dest = _default_zip_path()
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            client = EpaSdwaClient()
            try:
                client.stream_zip(dest)
            finally:
                client.close()
        return [dest]

    def inventory(self, ctx: ConnectorContext) -> list[Any]:
        """Return currently usable retained artifact entries for ``epa.sdwa``."""
        with connect() as conn:
            return current_artifacts(conn, SOURCE_ID)

    def load(self, ctx: ConnectorContext) -> dict[str, Any]:
        """Load the currently retained usable archive into PostgreSQL."""
        with connect() as conn:
            arts = current_artifacts(conn, SOURCE_ID)
        path = retained_path(arts[0]) if arts else _default_zip_path()
        return load_epa_sdwa(zip_path=path, download=False)
