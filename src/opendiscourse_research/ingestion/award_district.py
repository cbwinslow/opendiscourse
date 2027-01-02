"""USAspending district award totals Connector (``usaspending.award_districts``, Story 10.11).

For one fiscal year it asks the USAspending API (``spending_by_geography``, district layer, award
level) for each award group (contracts, grants, direct payments, loans, other) and scope, retains
each raw response with its checksum in ``DATA_ROOT``, and loads one row per district into
``fact.award_district_total``.

Semantics, kept explicit:

* the district comes directly from the publisher (``district_basis = publisher_direct``); there is
  no crosswalk. The API contract does not say whether it uses a recipient's original or current
  district, so that is UNVERIFIED and recorded as such in the contract;
* obligations (``aggregated_amount``) and outlays (``total_outlays``) are separate columns and are
  never added together;
* every year, including 2008-2020, comes back on today's 119th-Congress district codes, so years compare on
  one map but do not describe the districts that existed at the time;
* rows are dated snapshots (the fetch date): a later run adds rows, never overwrites;
* spending the publisher could not place in a district (an empty code) is reported, not loaded;
* every returned district code must resolve to a 2024 boundary or the load fails.

Aggregates only; no recipient or person is identified.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers import usaspending_geography as provider
from ..repositories import award_district as repo
from ..repositories import cvap as geo_repo
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "usaspending.award_districts"
BOUNDARY_VINTAGE = 2024
FIRST_YEAR = 2008  # the API refuses earlier years; each year is about 1 MB


def approved_years(today: date | None = None) -> range:
    """Fiscal years that can be loaded: 2008 to the one running today, which starts each 1 October."""
    today = today or datetime.now(UTC).date()
    return range(FIRST_YEAR, today.year + (today.month >= 10) + 1)


class AwardDistrictError(ValueError):
    """The API response does not match its documented shape."""


def parse_results(payload: bytes) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Validate the response; return ``(district rows, the publisher's unassigned row or None)``.

    USAspending returns one row with an empty ``shape_code`` for spending it could not place in a
    district. It is kept out of the district table (it has no geography) but reported, never dropped
    silently; the raw response stays in the retained file.
    """
    body = json.loads(payload)
    rows = body.get("results")
    if not isinstance(rows, list) or not rows:
        raise AwardDistrictError("no district results")
    unassigned = [r for r in rows if r.get("shape_code") == ""]
    if len(unassigned) > 1:
        raise AwardDistrictError("more than one unassigned row")
    rows = [r for r in rows if r.get("shape_code") != ""]
    seen: set[str] = set()
    for row in rows:
        code = row.get("shape_code")
        if not isinstance(code, str) or len(code) != 4 or not code.isdigit():
            raise AwardDistrictError(f"bad district code {code!r}")
        if code in seen:
            raise AwardDistrictError(f"duplicate district {code}")
        seen.add(code)
        if row.get("aggregated_amount") is None:
            raise AwardDistrictError(f"district {code} has no obligated amount")
    return rows, (unassigned[0] if unassigned else None)


class AwardDistrictConnector:
    """10-stage Connector for USAspending district totals (one fiscal year per run)."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        fiscal_year: int = 2025,
        groups: tuple[str, ...] | None = None,
        scopes: tuple[str, ...] = ("place_of_performance",),
        retain_dir: Path | None = None,
        snapshot_date: date | None = None,
    ) -> None:
        years = approved_years()
        if fiscal_year not in years:
            raise ValueError(f"fiscal year {fiscal_year} is not approved; approved: {years.start}-{years.stop - 1}")
        self.groups = groups or tuple(provider.AWARD_GROUPS)
        bad = [g for g in self.groups if g not in provider.AWARD_GROUPS] + [s for s in scopes if s not in provider.SCOPES]
        if bad:
            raise ValueError(f"unknown award group or scope: {bad}")
        self.year, self.scopes = fiscal_year, scopes
        self.snapshot = snapshot_date or datetime.now(UTC).date()
        self.retain_dir = retain_dir or (Path(settings.data_root) / "awards" / "usaspending_districts" / str(fiscal_year))
        self._payloads: dict[tuple[str, str], tuple[bytes, str]] = {}
        self._artifacts: dict[tuple[str, str], str] = {}
        self._rows: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._unassigned: dict[tuple[str, str], dict[str, Any] | None] = {}
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def _key(self, group: str, scope: str) -> str:
        return f"usaspending-districts-fy{self.year}-{group}-{scope}-{self.snapshot.isoformat()}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (provider.URL,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        calls = len(self.groups) * len(self.scopes)
        preview = storage_preview(
            [RemoteObject(url=provider.URL, bytes=calls * provider.APPROX_BYTES_PER_CALL)],
            raw_path=self.retain_dir, stage_multiplier=0.0, database_multiplier=1.0, reserve_bytes=1 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        for group in self.groups:
            for scope in self.scopes:
                payload = provider.fetch(self.year, group, scope)
                self._payloads[(group, scope)] = (payload, hashlib.sha256(payload).hexdigest())
        ctx.checksums = tuple(c for _, c in self._payloads.values())
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        for (group, scope), (payload, checksum) in self._payloads.items():
            base = self.retain_dir / f"{self._key(group, scope)}.json"
            dest = retained_path(base, checksum)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                dest.write_bytes(payload)
            reg = register_artifact(
                SOURCE_ID, provider.URL, str(dest), self._key(group, scope), status="downloaded",
                checksum_sha256=checksum, bytes_downloaded=len(payload), content_type="application/json",
                metadata={"fiscal_year": self.year, "group": group, "scope": scope, "snapshot_date": self.snapshot.isoformat()},
            )
            self._artifacts[(group, scope)] = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        for key, (payload, _) in self._payloads.items():
            self._rows[key], self._unassigned[key] = parse_results(payload)
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        with connect() as conn:
            known = geo_repo.boundaries(conn, "congressional_district", BOUNDARY_VINTAGE)
        for key, rows in self._rows.items():
            missing = sorted({r["shape_code"] for r in rows} - set(known))
            if missing:
                raise AwardDistrictError(f"{key}: {len(missing)} district codes have no {BOUNDARY_VINTAGE} boundary (e.g. {missing[0]})")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"fiscal_year": self.year, "story": "10.11"})
        self._run.__enter__()
        parsed = inserted = 0
        with connect() as conn:
            known = geo_repo.boundaries(conn, "congressional_district", BOUNDARY_VINTAGE)
            for (group, scope), rows in self._rows.items():
                batch = []
                for row in rows:
                    geography_id, boundary_id = known[row["shape_code"]]
                    outlay = row.get("total_outlays")
                    batch.append((
                        self.year, group, self.snapshot, geography_id, boundary_id, scope, "awards",
                        Decimal(str(row["aggregated_amount"])), None if outlay is None else Decimal(str(outlay)),
                        "publisher_direct", self._artifacts[(group, scope)],
                    ))
                parsed += len(batch)
                got = repo.insert_rows(conn, batch)
                inserted += got
                self._run.record_target("fact.award_district_total", f"fy{self.year}:{group}:{scope}", parsed=len(batch), inserted=got)
            conn.commit()
        self.result = {
            "fiscal_year": self.year, "snapshot_date": self.snapshot.isoformat(), "groups": list(self.groups), "scopes": list(self.scopes),
            "parsed": parsed, "inserted": inserted, "existing": parsed - inserted,
            "unassigned_obligated": {f"{g}:{sc}": (u or {}).get("aggregated_amount") for (g, sc), u in self._unassigned.items()},
        }
        self._run.record_count = inserted
        return ctx

    def checkpoint(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._run is None:
            return ctx
        if ctx.error or not self.result:
            exc = RuntimeError(ctx.error or "interrupted before publish finished")
            self._run.__exit__(type(exc), exc, None)
        else:
            self._run.__exit__(None, None, None)
        self._run = None
        return ctx
