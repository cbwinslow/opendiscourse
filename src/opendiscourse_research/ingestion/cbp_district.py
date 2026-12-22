"""County Business Patterns congressional-district Connector (``census.cbp_district``, Story 10.8).

Downloads the Census workbook ``cbp<yy>cd.xlsx`` (establishments, employment and payroll by
2-digit NAICS sector for each congressional district), retains it with its checksum in
``DATA_ROOT`` and loads it into ``fact.cbp_district_estimate``.

Vintage rules: the workbook's own column header names the Congress and NAICS vintage; the load
fails unless they match the release table (119th Congress, 2017 NAICS for reference year 2023).
Values are noise-infused counts with data flags G, H and J (noise bands), not suppressed cells,
and the footnote says statewide employers are in no district. A district id with no matching
warehouse boundary fails the load. District ``00`` is the at-large district; DC and Puerto Rico
at-large rows map to the Census ``98`` delegate district.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers import cbp_district as provider
from ..repositories import cbp_district as repo
from ..repositories import cvap as cvap_repo
from ..repositories.artifacts import get_current_artifact
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "census.cbp_district"
FLAGS = frozenset({"G", "H", "J"})
EXPECTED_HEADER = (
    "State FIPS", "State", None, None, "NAICS Description", "Number of Establishments", "Employment",
    "Employment Noise Flag", "1st Quarter Payroll ($1,000)", "1st Quarter Payroll Noise Flag",
    "Annual Payroll ($1,000)", "Annual Payroll Noise Flag",
)


class CbpError(ValueError):
    """The workbook does not match its documented shape."""


def read_workbook(path: Path) -> tuple[int, int, list[dict[str, Any]]]:
    """Return ``(congress, naics_vintage, rows)`` from the workbook; rows carry the source ordinal."""
    import openpyxl

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.worksheets[0]
    iterator = sheet.iter_rows(values_only=True)
    header = next(iterator)
    congress_match = re.fullmatch(r"(\d+)(?:st|nd|rd|th) Congressional District", str(header[2]))
    naics_match = re.fullmatch(r"(\d{4}) NAICS Code", str(header[3]))
    if not congress_match or not naics_match:
        raise CbpError(f"unexpected district or NAICS header: {header[2]!r}, {header[3]!r}")
    for position, expected in enumerate(EXPECTED_HEADER):
        if expected is not None and header[position] != expected:
            raise CbpError(f"column {position + 1} is {header[position]!r}, expected {expected!r}")
    rows: list[dict[str, Any]] = []
    for ordinal, row in enumerate(iterator, start=2):
        if row[5] is None:  # first blank-metric row starts the footnotes
            break
        flags = (row[7], row[9], row[11])
        if any(flag not in FLAGS for flag in flags):
            raise CbpError(f"row {ordinal}: unknown noise flag in {flags}")
        counts = (row[5], row[6], row[8], row[10])
        if any(not isinstance(value, int) or value < 0 for value in counts):
            raise CbpError(f"row {ordinal}: non-integer or negative count in {counts}")
        rows.append({
            "state": str(row[0]), "district": str(row[2]), "naics": str(row[3]), "description": str(row[4]),
            "establishments": row[5], "employment": row[6], "employment_flag": row[7],
            "q1": row[8], "q1_flag": row[9], "annual": row[10], "annual_flag": row[11], "ordinal": ordinal,
        })
    if not rows:
        raise CbpError("workbook holds no data rows")
    keys = [(r["state"], r["district"], r["naics"]) for r in rows]
    if len(set(keys)) != len(keys):
        raise CbpError("duplicate state, district and NAICS rows")
    return int(congress_match.group(1)), int(naics_match.group(1)), rows


def district_geoid(state: str, district: str, known: set[str]) -> str:
    """Warehouse GEOID for a state and district; at-large ``00`` may be the ``98`` delegate district."""
    candidates = [state + district]
    if district == "00":
        candidates.append(state + "98")
    for candidate in candidates:
        if candidate in known:
            return candidate
    raise CbpError(f"no congressional-district geography for state {state} district {district}")


class CbpDistrictConnector:
    """10-stage Connector for the CBP congressional-district workbook."""

    source_id = SOURCE_ID

    def __init__(self, *, reference_year: int = 2023, retain_dir: Path | None = None) -> None:
        if reference_year not in provider.RELEASES:
            raise ValueError(f"CBP district release {reference_year} is not approved; known: {sorted(provider.RELEASES)}")
        self.year = reference_year
        self.release = provider.RELEASES[reference_year]
        self.retain_dir = retain_dir or (Path(settings.data_root) / "census" / "cbp_district" / str(reference_year))
        self._path: Path | None = None
        self._checksum = ""
        self._size = 0
        self._artifact_id = ""
        self._rows: list[dict[str, Any]] = []
        self._naics_vintage = 0
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    @property
    def _key(self) -> str:
        return f"cbp-district-{self.year}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (str(self.release["url"]),)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(url=str(self.release["url"]), bytes=provider.EXPECTED_BYTES)],
            raw_path=self.retain_dir, stage_multiplier=0.0, database_multiplier=1.0, reserve_bytes=1 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        existing = get_current_artifact(self._key, dataset_id=SOURCE_ID)
        if existing is not None:
            self._path, self._checksum, self._size = Path(existing["local_path"]), existing["checksum_sha256"], int(existing["bytes_downloaded"])
            if not self._path.is_file() or self._path.stat().st_size != self._size:
                raise RuntimeError(f"retained CBP workbook is missing or changed: {self._path}")
        else:
            tmp = self.retain_dir / f"{self._key}.part"
            self._size, self._checksum = provider.download(str(self.release["url"]), tmp)
            final = retained_path(self.retain_dir / f"{self._key}.xlsx", self._checksum)
            if final.exists():
                tmp.unlink()
            else:
                tmp.rename(final)
            self._path = final
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._path is not None
        reg = register_artifact(
            SOURCE_ID, str(self.release["url"]), str(self._path), self._key, status="downloaded",
            checksum_sha256=self._checksum, bytes_downloaded=self._size,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            metadata={"reference_year": self.year, "page": self.release["page"]},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._path is not None
        congress, self._naics_vintage, self._rows = read_workbook(self._path)
        if congress != self.release["congress"]:
            raise CbpError(f"workbook is tabulated on the {congress}th Congress, release table says {self.release['congress']}")
        return ctx

    def _districts(self, conn: Any) -> dict[str, tuple[Any, Any]]:
        """GEOID to ``(geography_id, boundary_id)``; Puerto Rico has no historical shape, so no boundary."""
        shaped = cvap_repo.boundaries(conn, "congressional_district", int(self.release["boundary_vintage"]))
        if not shaped:
            raise CbpError(f"no congressional-district geography for {self.release['boundary_vintage']} is loaded; load the boundaries first")
        delegate = {g: (gid, None) for g, gid in cvap_repo.geographies(conn, "congressional_district").items() if g == "7298"}
        return delegate | shaped

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        with connect() as conn:
            known = self._districts(conn)
        for state, district in sorted({(r["state"], r["district"]) for r in self._rows}):
            district_geoid(state, district, set(known))
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"reference_year": self.year, "story": "10.8"})
        self._run.__enter__()
        with connect() as conn:
            known = self._districts(conn)
            batch = []
            for row in self._rows:
                geography_id, boundary_id = known[district_geoid(row["state"], row["district"], set(known))]
                batch.append((
                    self.year, self.release["congress"], geography_id, boundary_id, row["naics"], self._naics_vintage,
                    row["description"], row["establishments"], row["employment"], row["employment_flag"], row["q1"],
                    row["q1_flag"], row["annual"], row["annual_flag"], self._artifact_id, row["ordinal"],
                ))
            inserted = repo.insert_rows(conn, batch)
            conn.commit()
            stored = repo.count_rows(conn, self.year)
        self.result = {
            "reference_year": self.year, "congress": self.release["congress"], "districts": len({r["district"] + r["state"] for r in self._rows}),
            "parsed": len(batch), "inserted": inserted, "existing": len(batch) - inserted, "stored": stored, "artifact_id": self._artifact_id,
        }
        self._run.record_count = inserted
        self._run.record_target("fact.cbp_district_estimate", f"year={self.year}", parsed=len(batch), inserted=inserted, existing=len(batch) - inserted)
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
