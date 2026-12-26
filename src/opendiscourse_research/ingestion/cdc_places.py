"""CDC PLACES local health outcomes Connector (``cdc.places``).

Streams official bulk CSV exports from ``data.cdc.gov`` (public domain, zero auth) for
every U.S. county, place, census tract, and ZCTA; retains each CSV verbatim with SHA-256
checksum; deduplicates measure metadata into ``fact.cdc_places_measure``; and bulk-loads
all estimates via PostgreSQL ``COPY`` into ``fact.cdc_places_estimate``.
"""

from __future__ import annotations

import csv
import hashlib
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import MiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.cdc_places import RELEASE_DATASETS, CdcPlacesClient
from ..repositories import cdc_places as repo
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "cdc.places"
ESTIMATED_BYTES_PER_LEVEL = {
    "county": 50 * MiB,
    "zcta": 250 * MiB,
    "place": 450 * MiB,
    "tract": 700 * MiB,
}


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
    if text is None:
        return None
    return int(text.replace(",", ""))


def _opt_decimal(value: str | None) -> Decimal | None:
    text = _clean(value)
    if text is None:
        return None
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal in CDC PLACES CSV: {value!r}") from exc


def parse_places_csv(
    csv_path: Path,
    *,
    release_year: int,
    geography_level: str,
) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]]:
    """Read a CDC PLACES CSV into ``(measure_rows, estimate_rows)``.

    Preserves every published column and raises ``ValueError`` on missing required keys.
    """
    measures: dict[tuple[str, str], tuple[Any, ...]] = {}
    estimates: list[tuple[Any, ...]] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"CDC PLACES CSV {csv_path} has no header row")
        low_fields = {name.strip().lower() for name in reader.fieldnames}
        required = {"locationid", "measureid", "datavaluetypeid", "categoryid", "category", "measure", "data_value_type"}
        missing = required - low_fields
        if missing:
            raise ValueError(f"CDC PLACES CSV {csv_path} is missing required columns: {sorted(missing)}")

        for row_num, raw in enumerate(reader, start=2):
            row = {k.strip().lower(): v for k, v in raw.items() if k is not None}
            location_id = _clean(row.get("locationid"))
            measure_id = _clean(row.get("measureid"))
            dv_type_id = _clean(row.get("datavaluetypeid"))
            category_id = _clean(row.get("categoryid"))
            category = _clean(row.get("category"))
            measure = _clean(row.get("measure"))
            dv_type = _clean(row.get("data_value_type"))
            if not (location_id and measure_id and dv_type_id and category_id and category and measure and dv_type):
                raise ValueError(f"CDC PLACES CSV {csv_path} row {row_num} is missing a required key column")

            mkey = (measure_id, dv_type_id)
            if mkey not in measures:
                measures[mkey] = (
                    measure_id,
                    dv_type_id,
                    category_id,
                    category,
                    measure,
                    _clean(row.get("data_value_unit")),
                    dv_type,
                    _clean(row.get("short_question_text")),
                    _clean(row.get("datasource")),
                )

            estimates.append(
                (
                    release_year,
                    geography_level,
                    location_id,
                    measure_id,
                    dv_type_id,
                    _opt_int(row.get("year")),
                    _clean(row.get("stateabbr")),
                    _clean(row.get("statedesc")),
                    _clean(row.get("countyname")),
                    _clean(row.get("countyfips")),
                    _clean(row.get("locationname")),
                    _opt_decimal(row.get("data_value")),
                    _opt_decimal(row.get("low_confidence_limit")),
                    _opt_decimal(row.get("high_confidence_limit")),
                    _opt_int(row.get("totalpopulation")),
                    _opt_int(row.get("totalpop18plus")),
                    _clean(row.get("data_value_footnote_symbol")),
                    _clean(row.get("data_value_footnote")),
                    _clean(row.get("geolocation")),
                )
            )
    return list(measures.values()), estimates


class CdcPlacesConnector(BaseConnector):
    """10-stage Connector for one CDC PLACES release year (one or all geography levels)."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        year: int = 2025,
        levels: tuple[str, ...] | None = None,
        refresh: bool = False,
        client: CdcPlacesClient | None = None,
        retain_dir: Path | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        if year not in RELEASE_DATASETS:
            raise ValueError(f"CDC PLACES release year {year} is not registered; known: {sorted(RELEASE_DATASETS)}")
        self.year = year
        available = RELEASE_DATASETS[year]
        chosen = levels or tuple(available.keys())
        bad = [lvl for lvl in chosen if lvl not in available]
        if bad:
            raise ValueError(f"unknown CDC PLACES geography level(s): {bad}; valid: {sorted(available)}")
        self.levels = tuple(chosen)
        self.refresh = refresh
        self.retain_dir = retain_dir or (Path(settings.data_root) / "cdc" / "places" / str(year))
        self._client = client or CdcPlacesClient()
        self._report = report or (lambda text: None)
        self._kept: dict[str, dict[str, Any]] = {}
        self._expected_counts: dict[str, int] = {}
        self._loaded: dict[str, int] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"year": self.year, "levels": list(self.levels), "refresh": self.refresh}

    def _key(self, level: str) -> str:
        return f"cdc-places-{self.year}-{level}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        known = current_artifacts(SOURCE_ID)
        for level in self.levels:
            key = self._key(level)
            if not self.refresh and key in known:
                candidate = known[key]
                if candidate.get("local_path") and Path(candidate["local_path"]).exists():
                    self._kept[level] = candidate
        ctx.selected_ids = self.levels
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        wanted = [
            RemoteObject(
                url=self._client.csv_url(RELEASE_DATASETS[self.year][level]),
                bytes=ESTIMATED_BYTES_PER_LEVEL.get(level, 300 * MiB),
            )
            for level in self.levels
            if level not in self._kept
        ]
        if wanted:
            preview = storage_preview(
                wanted,
                raw_path=self.retain_dir,
                stage_multiplier=0.0,
                database_multiplier=1.0,
                reserve_bytes=2 * 1024 * MiB,
            )
            if not preview["approved"]:
                raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        self.retain_dir.mkdir(parents=True, exist_ok=True)
        for level in self.levels:
            socrata_id = RELEASE_DATASETS[self.year][level]
            self._expected_counts[level] = self._client.row_count(socrata_id)
            if level in self._kept:
                continue
            self._report(f"CDC PLACES {self.year}: downloading {level} ({socrata_id})")
            tmp_dest = self.retain_dir / f"{level}.download.csv"
            url, size = self._client.stream_csv(socrata_id, tmp_dest)
            checksum = _sha256_file(tmp_dest)
            final_path = retained_path(self.retain_dir / f"{level}.csv", checksum)
            if final_path.exists():
                tmp_dest.unlink(missing_ok=True)
            else:
                tmp_dest.replace(final_path)
            saved = register_artifact(
                SOURCE_ID,
                url,
                str(final_path),
                self._key(level),
                status="downloaded",
                checksum_sha256=checksum,
                bytes_downloaded=size,
                content_type="text/csv",
                metadata={"release_year": self.year, "level": level, "socrata_id": socrata_id},
            )
            self._kept[level] = {"artifact_id": saved["artifact_id"], "local_path": str(final_path)}
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        total = 0
        for level in self.levels:
            socrata_id = RELEASE_DATASETS[self.year][level]
            artifact = self._kept[level]
            csv_path = Path(artifact["local_path"])
            self._report(f"CDC PLACES {self.year}: loading {level}")
            measures, estimates = parse_places_csv(csv_path, release_year=self.year, geography_level=level)
            expected = self._expected_counts[level]
            if len(estimates) != expected:
                raise ValueError(
                    f"CDC PLACES {self.year} {level}: CSV has {len(estimates):,} rows but publisher reported {expected:,}"
                )
            with connect() as conn:
                loaded = repo.replace_level(
                    conn,
                    release_year=self.year,
                    geography_level=level,
                    socrata_id=socrata_id,
                    source_url=self._client.csv_url(socrata_id),
                    artifact_id=artifact["artifact_id"],
                    run_id=run.run_id,
                    measures=measures,
                    estimate_rows=estimates,
                )
                conn.commit()
            self._loaded[level] = loaded
            total += loaded
            run.record_target("fact.cdc_places_estimate", f"{self.year}:{level}", parsed=loaded, inserted=loaded)
        self.result = {"year": self.year, "levels": dict(self._loaded), "total_rows": total}
        run.record_count = total
        return ctx
