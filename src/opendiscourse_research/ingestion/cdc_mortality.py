"""CDC NCHS mortality & census-tract life expectancy Connector (``cdc.mortality``).

Streams official public-domain Socrata v3 CSV exports from ``data.cdc.gov`` for:
- ``leading_causes`` (``bi63-dtpu``): Leading Causes of Death by state and year
- ``weekly_deaths`` (``u6jv-9ijr``): Weekly Counts of Death by jurisdiction and select causes
- ``life_expectancy_tract`` (``5h56-n989``): Life Expectancy at Birth by state & census tract
"""

from __future__ import annotations

import csv
import datetime
import hashlib
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..config import settings
from ..db import connect
from ..providers.cdc_mortality import DATASETS, CdcMortalityClient
from ..repositories import cdc_mortality as repo
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "cdc.mortality"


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
    return round(float(text.replace(",", ""))) if text is not None else None


def _opt_dec(value: str | None) -> Decimal | None:
    text = _clean(value)
    if text is None:
        return None
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal in CDC mortality CSV: {value!r}") from exc


def _opt_date(value: str | None) -> datetime.date | None:
    text = _clean(value)
    if text is None:
        return None
    return datetime.date.fromisoformat(text[:10])


def parse_mortality_csv(csv_path: Path, dataset_key: str) -> list[tuple[Any, ...]]:
    """Parse one CDC mortality CSV into typed tuples matching ``TABLE_SPECS``."""
    rows: list[tuple[Any, ...]] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"CDC mortality CSV {csv_path} has no header row")
        for row_num, raw in enumerate(reader, start=1):
            r = {k.strip().lower(): v for k, v in raw.items() if k is not None}
            if dataset_key == "leading_causes":
                rows.append((
                    dataset_key, row_num, _opt_int(r.get("year")),
                    _clean(r.get("_113_cause_name")), _clean(r.get("cause_name")),
                    _clean(r.get("state")), _opt_int(r.get("deaths")), _opt_dec(r.get("aadr")),
                ))
            elif dataset_key == "weekly_deaths":
                rows.append((
                    dataset_key, row_num, _clean(r.get("jurisdiction")),
                    _opt_date(r.get("week_ending_date")), _clean(r.get("state_abbreviation")),
                    _opt_int(r.get("mmwryear")), _opt_int(r.get("mmwrweek")),
                    _clean(r.get("cause_group")), _opt_int(r.get("number_of_deaths")),
                    _clean(r.get("cause_subgroup")), _clean(r.get("time_period")),
                    _clean(r.get("suppress")), _clean(r.get("note")),
                    _opt_dec(r.get("average_number_of_deaths")),
                    _opt_dec(r.get("difference_from_2015_2019_to_2020")),
                    _opt_dec(r.get("percent_difference_from_15_19_to_20")),
                    _clean(r.get("type")),
                ))
            elif dataset_key == "life_expectancy_tract":
                rows.append((
                    dataset_key, row_num, _clean(r.get("state_name")),
                    _clean(r.get("county_name")), _clean(r.get("full_ct_num")),
                    _opt_dec(r.get("le")), _clean(r.get("le_range")), _opt_dec(r.get("se_le")),
                ))
            else:
                raise ValueError(f"unknown CDC mortality dataset_key: {dataset_key!r}")
    return rows


class CdcMortalityConnector(BaseConnector):
    """10-stage Connector loading CDC NCHS mortality & life-expectancy tables."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        datasets: tuple[str, ...] | None = None,
        refresh: bool = False,
        client: CdcMortalityClient | None = None,
        retain_dir: Path | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        chosen = datasets or tuple(DATASETS.keys())
        bad = [k for k in chosen if k not in DATASETS]
        if bad:
            raise ValueError(f"unknown CDC mortality dataset(s): {bad}; valid: {sorted(DATASETS)}")
        self.datasets = tuple(chosen)
        self.refresh = refresh
        self.retain_dir = retain_dir or (Path(settings.data_root) / "cdc" / "mortality")
        self._client = client or CdcMortalityClient()
        self._report = report or (lambda text: None)
        self._kept: dict[str, dict[str, Any]] = {}
        self._expected: dict[str, int] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"datasets": list(self.datasets), "refresh": self.refresh}

    def _key(self, name: str) -> str:
        return f"cdc-mortality-{name}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        known = current_artifacts(SOURCE_ID)
        for name in self.datasets:
            key = self._key(name)
            if not self.refresh and key in known:
                candidate = known[key]
                if candidate.get("local_path") and Path(candidate["local_path"]).exists():
                    self._kept[name] = candidate
        ctx.selected_ids = self.datasets
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        self.retain_dir.mkdir(parents=True, exist_ok=True)
        for name in self.datasets:
            sid = DATASETS[name]
            self._expected[name] = self._client.row_count(sid)
            if name in self._kept:
                continue
            self._report(f"CDC mortality: downloading {name} ({sid})")
            tmp_dest = self.retain_dir / f"{name}.download.csv"
            url, size = self._client.stream_csv(sid, tmp_dest)
            checksum = _sha256_file(tmp_dest)
            final_path = retained_path(self.retain_dir / f"{name}.csv", checksum)
            if final_path.exists():
                tmp_dest.unlink(missing_ok=True)
            else:
                tmp_dest.replace(final_path)
            saved = register_artifact(
                SOURCE_ID,
                url,
                str(final_path),
                self._key(name),
                status="downloaded",
                checksum_sha256=checksum,
                bytes_downloaded=size,
                content_type="text/csv",
                metadata={"dataset_key": name, "socrata_id": sid},
            )
            self._kept[name] = {"artifact_id": saved["artifact_id"], "local_path": str(final_path)}
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        loaded: dict[str, int] = {}
        total = 0
        for name in self.datasets:
            sid = DATASETS[name]
            art = self._kept[name]
            self._report(f"CDC mortality: loading {name}")
            rows = parse_mortality_csv(Path(art["local_path"]), name)
            expected = self._expected[name]
            if len(rows) != expected:
                raise ValueError(f"CDC mortality {name}: CSV has {len(rows):,} rows but publisher reported {expected:,}")
            with connect() as conn:
                n = repo.replace_dataset(
                    conn,
                    dataset_key=name,
                    socrata_id=sid,
                    source_url=self._client.csv_url(sid),
                    artifact_id=art["artifact_id"],
                    run_id=run.run_id,
                    rows=rows,
                )
                conn.commit()
            loaded[name] = n
            total += n
            run.record_target(repo.TABLE_SPECS[name][0], name, parsed=n, inserted=n)
        self.result = {"datasets": loaded, "total_rows": total}
        run.record_count = total
        return ctx
