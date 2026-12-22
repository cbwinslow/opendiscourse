"""BLS API v2 time-series ingestion, targeting fact.measurement like FRED."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import yaml
from sqlalchemy.dialects.postgresql import insert

from ..config import settings
from ..db import session
from ..models.core import measurement_table
from .base import IngestionRun, client, json_response

BLS_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
# Monthly periods only (M01-M12); M13 ("annual average") and any
# quarterly/annual period codes are skipped so this stays one clean grain
# rather than mixing monthly and annualized observations for the same field.
_MONTH_PERIODS = {f"M{month:02d}": month for month in range(1, 13)}


# History starts here so BLS overlaps the rest of the warehouse.
FIRST_YEAR = 2000
MAX_SERIES_PER_REQUEST = 25  # limit without a key


def year_windows(start_year: int, end_year: int, span: int) -> list[tuple[int, int]]:
    """Split a year range into windows the API answers in full."""
    if start_year > end_year:
        raise ValueError(f"start year {start_year} is after end year {end_year}")
    return [(year, min(year + span - 1, end_year)) for year in range(start_year, end_year + 1, span)]


def _store(dataset_id: str, series_id: str, observations: list[dict], payload_id: object) -> int:
    """Upsert the monthly observations of one series and return how many were written."""
    table = measurement_table()
    rows = []
    for observation in observations:
        month = _MONTH_PERIODS.get(observation["period"])
        if month is None:
            continue
        raw_value = observation["value"]
        rows.append(
            {
                "dataset_id": dataset_id,
                "field_id": series_id,
                "period_start": date(int(observation["year"]), month, 1),
                # BLS prints "-" for a month it did not publish (October 2025, government shutdown).
                "value_numeric": None if raw_value in ("", ".", "-") else float(raw_value),
                "unit": "source-defined",
                "flags": {"source": "BLS"},
                "source_payload_id": payload_id,
            }
        )
    if not rows:
        return 0
    statement = insert(table).values(rows)
    with session() as active_session:
        active_session.execute(
            statement.on_conflict_do_update(
                index_elements=(
                    table.c.dataset_id,
                    table.c.field_id,
                    table.c.geography_id,
                    table.c.period_start,
                    table.c.period_end,
                    table.c.vintage_date,
                ),
                set_={
                    "value_numeric": statement.excluded.value_numeric,
                    "flags": statement.excluded.flags,
                    "source_payload_id": statement.excluded.source_payload_id,
                },
            )
        )
    return len(rows)


def ingest_batch(
    dataset_id: str,
    series_ids: list[str],
    start_year: int | None = None,
    end_year: int | None = None,
) -> dict[str, int]:
    """Ingest several series of one dataset; returns observations stored per series.

    Without a key BLS answers only the FIRST ten years of a longer request and still reports
    success, and allows 25 requests a day. So the range is split into windows and the series share
    each request. A series that returns nothing in any window is absent from the result.
    """
    if not 1 <= len(series_ids) <= MAX_SERIES_PER_REQUEST:
        raise ValueError(f"1 to {MAX_SERIES_PER_REQUEST} series per batch, got {len(series_ids)}")
    end_year = end_year or datetime.now(UTC).date().year
    start_year = start_year or FIRST_YEAR
    span = 20 if settings.bls_api_key else 10
    parameters = {
        "dataset_id": dataset_id,
        "series_ids": series_ids,
        "start_year": start_year,
        "end_year": end_year,
    }
    counts: dict[str, int] = {}
    with client() as http, IngestionRun(dataset_id, parameters) as run:
        for first, last in year_windows(start_year, end_year, span):
            request = {"seriesid": series_ids, "startyear": str(first), "endyear": str(last)}
            if settings.bls_api_key:
                request["registrationkey"] = settings.bls_api_key
            response = http.post(BLS_URL, json=request)
            payload = json_response(response)
            messages = payload.get("message") or []
            if payload.get("status") != "REQUEST_SUCCEEDED":
                raise ValueError(f"BLS request for {first}-{last} did not succeed: {messages}")
            if any("year range has been reduced" in str(message).lower() for message in messages):
                raise ValueError(f"BLS cut the requested years {first}-{last}: {messages}")
            payload_id = run.store_payload(response, payload)
            for item in payload.get("Results", {}).get("series", []):
                stored = _store(dataset_id, item["seriesID"], item.get("data", []), payload_id)
                if stored:
                    counts[item["seriesID"]] = counts.get(item["seriesID"], 0) + stored
                run.record_count += stored
    return counts


def ingest_series(
    dataset_id: str,
    series_id: str,
    start_year: int | None = None,
    end_year: int | None = None,
) -> int:
    """Ingest one BLS series into fact.measurement under the given dataset_id."""
    return ingest_batch(dataset_id, [series_id], start_year, end_year).get(series_id, 0)


def ingest_manifest(
    category: str | None = None,
    priority: int | None = None,
    report: Callable[[str], None] | None = None,
) -> tuple[dict[str, int], dict[str, str]]:
    """Backfill the version-controlled BLS core manifest, one traceable run per dataset.

    A failed batch is recorded for each of its series and the next dataset still runs;
    a series BLS returned nothing for is a failure. Returns (successes, failures).
    """
    path = Path(__file__).resolve().parents[3] / "inventory" / "core_bls_series.yaml"
    series = yaml.safe_load(path.read_text())["series"]
    selected = [
        entry
        for entry in series
        if (category is None or entry["category"] == category)
        and (priority is None or entry["priority"] <= priority)
    ]
    successes: dict[str, int] = {}
    failures: dict[str, str] = {}
    by_dataset: dict[str, list[str]] = {}
    for entry in selected:
        by_dataset.setdefault(entry["dataset"], []).append(entry["series_id"])
    for dataset_id, ids in by_dataset.items():
        for start in range(0, len(ids), MAX_SERIES_PER_REQUEST):
            batch = ids[start : start + MAX_SERIES_PER_REQUEST]
            try:
                counts = ingest_batch(dataset_id, batch)
            except Exception as exc:  # noqa: BLE001 -- one bad batch must not abort the rest
                failures.update(dict.fromkeys(batch, str(exc)))
                counts = {}
            for series_id in batch:
                if series_id in counts:
                    successes[series_id] = counts[series_id]
                else:
                    failures.setdefault(series_id, "BLS returned no observations")
                if report:
                    outcome = f"failed ({failures[series_id]})" if series_id in failures else f"{counts[series_id]} observations"
                    report(f"{series_id}: {outcome}")
    return successes, failures
