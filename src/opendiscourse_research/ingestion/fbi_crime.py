"""FBI Crime Data Explorer Connector (``fbi.crime``).

Downloads official law-enforcement agency rosters and monthly state-level crime series
(rates, clearances, counts, population, reporting coverage) from ``api.usa.gov/crime/fbi/cde``
using the operator's existing ``api.data.gov`` key (``FBI_API_KEY`` or ``CONGRESS_API_KEY``).
Every raw JSON response is retained verbatim in ``DATA_ROOT`` with SHA-256 checksum.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..config import settings
from ..db import connect
from ..providers.fbi_cde import OFFENSE_SLUGS, STATE_ABBRS, FbiCdeClient
from ..repositories import fbi_crime as repo
from ..repositories.artifacts import current_artifacts, mark_artifacts_loaded
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "fbi.crime"
_MM_YYYY_RE = re.compile(r"^(\d{2})-(\d{4})$")


def _parse_mm_yyyy(text: str) -> datetime.date:
    match = _MM_YYYY_RE.match(text.strip())
    if not match:
        raise ValueError(f"unexpected FBI CDE month format: {text!r}")
    return datetime.date(int(match.group(2)), int(match.group(1)), 1)


def _opt_dec(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _opt_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return round(float(value))


def _opt_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def parse_agencies_json(raw_bytes: bytes, *, state_abbr: str) -> list[dict[str, Any]]:
    """Flatten ``agency/byStateAbbr/{ST}`` JSON into typed agency rows."""
    payload = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"FBI CDE agency payload for {state_abbr} must be a JSON object")
    out: dict[str, dict[str, Any]] = {}
    for county_key, items in payload.items():
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            ori = str(item.get("ori") or "").strip()
            if not ori:
                continue
            out[ori] = {
                "ori": ori,
                "state_abbr": str(item.get("state_abbr") or state_abbr).upper(),
                "state_name": item.get("state_name"),
                "agency_name": item.get("agency_name"),
                "agency_type_name": item.get("agency_type_name"),
                "counties": item.get("counties") or str(county_key),
                "is_nibrs": item.get("is_nibrs") if isinstance(item.get("is_nibrs"), bool) else None,
                "nibrs_start_date": item.get("nibrs_start_date"),
                "latitude": _opt_float(item.get("latitude")),
                "longitude": _opt_float(item.get("longitude")),
                "raw_record": item,
            }
    return list(out.values())


def _pick_state_series(mapping: dict[str, Any], *, exclude: str = "United States", suffix: str | None = None) -> dict[str, Any]:
    for key, series in mapping.items():
        if not isinstance(series, dict):
            continue
        if exclude.lower() in key.lower():
            continue
        if suffix is None or key.lower().endswith(suffix.lower()):
            return series
    return {}


def parse_summarized_json(
    raw_bytes: bytes,
    *,
    state_abbr: str,
    offense: str,
) -> tuple[str | None, str | None, list[tuple[Any, ...]]]:
    """Parse ``summarized/state/{ST}/{offense}`` JSON into metadata + monthly rows."""
    payload = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"FBI CDE summarized payload for {state_abbr}/{offense} must be a JSON object")

    offenses = payload.get("offenses") or {}
    rates = offenses.get("rates") or {}
    actuals = offenses.get("actuals") or {}
    offense_rates = _pick_state_series(rates, suffix="Offenses")
    clearance_rates = _pick_state_series(rates, suffix="Clearances")
    offense_counts = _pick_state_series(actuals, suffix="Offenses")
    clearance_counts = _pick_state_series(actuals, suffix="Clearances")

    pops = payload.get("populations") or {}
    pop_map = _pick_state_series(pops.get("population") or {})
    part_pop_map = _pick_state_series(pops.get("participated_population") or {})
    cov_map = _pick_state_series((payload.get("tooltips") or {}).get("Percent of Population Coverage") or {})

    props = payload.get("cde_properties") or {}
    max_date = ((props.get("max_data_date") or {}).get("UCR")) if isinstance(props.get("max_data_date"), dict) else None
    refresh_date = ((props.get("last_refresh_date") or {}).get("UCR")) if isinstance(props.get("last_refresh_date"), dict) else None

    months = sorted(
        set(offense_rates) | set(clearance_rates) | set(offense_counts) | set(clearance_counts),
        key=_parse_mm_yyyy,
    )
    rows: list[tuple[Any, ...]] = [
        (
            state_abbr.upper(),
            offense,
            _parse_mm_yyyy(m),
            _opt_dec(offense_rates.get(m)),
            _opt_dec(clearance_rates.get(m)),
            _opt_int(offense_counts.get(m)),
            _opt_int(clearance_counts.get(m)),
            _opt_int(pop_map.get(m)),
            _opt_int(part_pop_map.get(m)),
            _opt_dec(cov_map.get(m)),
        )
        for m in months
    ]
    return max_date, refresh_date, rows


def last_finished_month(day: datetime.date | None = None) -> str:
    """Last month of which every day has passed, as ``MM-YYYY``."""
    last = (day or datetime.datetime.now(datetime.UTC).date()).replace(day=1) - datetime.timedelta(days=1)
    return f"{last:%m-%Y}"


class FbiCrimeConnector(BaseConnector):
    """10-stage Connector for FBI Crime Data Explorer agencies and monthly state series."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        states: tuple[str, ...] | None = None,
        offenses: tuple[str, ...] | None = None,
        from_month: str = "01-1985",
        to_month: str | None = None,
        refresh: bool = False,
        client: FbiCdeClient | None = None,
        retain_dir: Path | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.states = tuple(s.upper() for s in (states or STATE_ABBRS))
        self.offenses = tuple(offenses or OFFENSE_SLUGS)
        self.from_month = from_month
        self.to_month = to_month or last_finished_month()
        self.refresh = refresh
        self.retain_dir = retain_dir or (Path(settings.data_root) / "fbi" / "crime")
        self._client = client or FbiCdeClient()
        self._report = report or (lambda text: None)
        self._kept: dict[str, dict[str, Any]] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {
            "states": list(self.states),
            "offenses": list(self.offenses),
            "from_month": self.from_month,
            "to_month": self.to_month,
            "refresh": self.refresh,
        }

    def _agency_key(self, state: str) -> str:
        return f"fbi-cde-agencies-{state}"

    def _series_key(self, state: str, offense: str) -> str:
        return f"fbi-cde-series-{state}-{offense}"

    def _store_bytes(self, key: str, rel_name: str, url: str, body: bytes, meta: dict[str, Any]) -> dict[str, Any]:
        checksum = hashlib.sha256(body).hexdigest()
        path = retained_path(self.retain_dir / rel_name, checksum)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(body)
        saved = register_artifact(
            SOURCE_ID,
            url,
            str(path),
            key,
            status="downloaded",
            checksum_sha256=checksum,
            bytes_downloaded=len(body),
            content_type="application/json",
            metadata=meta,
        )
        return {"artifact_id": saved["artifact_id"], "local_path": str(path)}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        known = current_artifacts(SOURCE_ID)
        if not self.refresh:
            for key, item in known.items():
                if item.get("local_path") and Path(item["local_path"]).exists():
                    self._kept[key] = item
        ctx.selected_ids = tuple(
            [self._agency_key(s) for s in self.states]
            + [self._series_key(s, o) for s in self.states for o in self.offenses]
        )
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        self.retain_dir.mkdir(parents=True, exist_ok=True)
        for state in self.states:
            akey = self._agency_key(state)
            if akey not in self._kept:
                self._report(f"FBI CDE: agencies {state}")
                url, body = self._client.fetch_agencies(state)
                self._kept[akey] = self._store_bytes(
                    akey, f"agencies/{state}.json", url, body, {"kind": "agencies", "state": state}
                )
            for offense in self.offenses:
                skey = self._series_key(state, offense)
                if skey not in self._kept:
                    self._report(f"FBI CDE: {state} {offense}")
                    url, body = self._client.fetch_summarized(
                        state, offense, from_month=self.from_month, to_month=self.to_month
                    )
                    self._kept[skey] = self._store_bytes(
                        skey,
                        f"series/{state}_{offense}.json",
                        url,
                        body,
                        {"kind": "summarized", "state": state, "offense": offense},
                    )
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        agency_total = 0
        monthly_total = 0
        with connect() as conn:
            for state in self.states:
                art = self._kept[self._agency_key(state)]
                agencies = parse_agencies_json(Path(art["local_path"]).read_bytes(), state_abbr=state)
                agency_total += repo.upsert_agencies(
                    conn, agencies, state_abbr=state, artifact_id=art["artifact_id"], run_id=run.run_id
                )
                for offense in self.offenses:
                    sart = self._kept[self._series_key(state, offense)]
                    max_date, refresh_date, rows = parse_summarized_json(
                        Path(sart["local_path"]).read_bytes(), state_abbr=state, offense=offense
                    )
                    monthly_total += repo.replace_series(
                        conn,
                        state_abbr=state,
                        offense=offense,
                        from_month=self.from_month,
                        to_month=self.to_month,
                        max_data_date=max_date,
                        last_refresh_date=refresh_date,
                        artifact_id=sart["artifact_id"],
                        run_id=run.run_id,
                        monthly_rows=rows,
                    )
            mark_artifacts_loaded(
                [item["artifact_id"] for item in self._kept.values() if item.get("artifact_id")],
                conn=conn,
            )
            conn.commit()
        self.result = {
            "states": len(self.states),
            "offenses": len(self.offenses),
            "agencies": agency_total,
            "monthly_rows": monthly_total,
        }
        run.record_count = monthly_total
        run.record_target("fact.fbi_crime_agency", "all", parsed=agency_total, inserted=agency_total)
        run.record_target("fact.fbi_crime_monthly", "all", parsed=monthly_total, inserted=monthly_total)
        return ctx
