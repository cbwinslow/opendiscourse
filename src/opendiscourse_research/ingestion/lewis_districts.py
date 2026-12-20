"""Historical congressional district boundaries Connector (``ucla.lewis_districts``, Wave 1).

Downloads the Lewis/DeVine/Pitcher/Martis shapefile for each Congress (``districtsNNN.zip``), retains each zip
byte for byte in ``DATA_ROOT`` with its SHA-256, and loads one ``core.geography_boundary`` per district per
Congress. A district's key is ``state FIPS + two-digit district number`` (the Census GEOID scheme); the same key
repeats across Congresses, so the boundary carries the Congress it belongs to:

* ``boundary_vintage`` is the first calendar year of the Congress (the 118th is 2023);
* ``valid_from`` is the first day of the Congress, ``valid_to`` the first day of the next one;
* the 119th Congress is skipped by default: the official Census TIGER 2024 set is already loaded.

Unknown or duplicate district keys fail the whole Congress before anything is written. Source attributes stay
whole inside the retained shapefile. No people are identified.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers import lewis_districts as provider
from ..repositories.artifacts import get_current_artifact
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "ucla.lewis_districts"
FIRST, LAST = 1, 118
GEOGRAPHY_TYPE = "congressional_district"


class DistrictFileError(ValueError):
    """A shapefile does not match the documented layout."""


def congress_start(congress: int) -> date:
    """First day of a Congress (March 4 through the 73rd, January 3 from the 74th)."""
    year = 1789 + 2 * (congress - 1)
    return date(year, 3, 4) if congress <= 73 else date(year, 1, 3)


def district_key(state_fips: object, district: object) -> str:
    """State FIPS plus two-digit district number; ``0`` is at-large; ``-1`` (early Congresses, meaning not
    documented in the repository README, UNVERIFIED) becomes ``n1``."""
    state = str(state_fips or "").strip()
    try:
        number = int(float(str(district)))
    except (TypeError, ValueError) as exc:
        raise DistrictFileError(f"bad district number {district!r}") from exc
    if len(state) != 2 or not state.isdigit() or not -9 <= number <= 99:
        raise DistrictFileError(f"bad district key state={state!r} district={number}")
    return f"{state}{number:02d}" if number >= 0 else f"{state}n{-number}"


def state_fips_of(feature: Any) -> str:
    """State FIPS from the publisher ID (first three digits, zero padded); STATEFP, when present, must agree."""
    identifier = str(feature["ID"]).strip()
    if len(identifier) != 12 or not identifier[:9].isdigit():
        raise DistrictFileError(f"bad district ID {identifier!r}")
    fips = identifier[1:3]
    given = feature.get("STATEFP")
    if given not in (None, "") and str(given).strip() not in ("", "nan") and str(given).strip() != fips:
        raise DistrictFileError(f"ID state {fips} disagrees with STATEFP {given}")
    return fips


def read_districts(path: Path) -> list[dict[str, Any]]:
    """Read one Congress's shapefile into ``{geoid, state_fips, state_name, wkb}`` rows (source CRS NAD83)."""
    import pyogrio

    frame = pyogrio.read_dataframe(f"zip://{path}")
    missing = {"ID", "DISTRICT", "STATENAME"} - set(frame.columns)
    if missing:
        raise DistrictFileError(f"{path.name}: missing columns {sorted(missing)}")
    rows, seen = [], set()
    for ordinal, (_, feature) in enumerate(frame.iterrows(), start=1):
        geometry = feature.geometry
        if geometry is None or geometry.is_empty:
            raise DistrictFileError(f"{path.name} row {ordinal}: empty geometry")
        geoid = district_key(state_fips_of(feature), feature["DISTRICT"])
        if geoid in seen:
            raise DistrictFileError(f"{path.name}: duplicate district key {geoid}")
        seen.add(geoid)
        rows.append({"geoid": geoid, "state_fips": geoid[:2], "state_name": feature["STATENAME"], "wkb": bytes(geometry.wkb)})
    if not rows:
        raise DistrictFileError(f"{path.name}: no districts")
    return rows


class LewisDistrictsConnector:
    """10-stage Connector for the historical district boundaries."""

    source_id = SOURCE_ID

    def __init__(self, *, congresses: list[int] | None = None, retain_dir: Path | None = None, download_only: bool = False) -> None:
        wanted = sorted(set(congresses)) if congresses else list(range(FIRST, LAST + 1))
        bad = [c for c in wanted if not FIRST <= c <= LAST]
        if bad:
            raise ValueError(f"Congresses must be {FIRST}-{LAST} (the 119th is the Census TIGER set): {bad}")
        self.congresses, self.download_only = wanted, download_only
        self.retain_dir = retain_dir or (Path(settings.data_root) / "boundaries" / "lewis")
        self._assets: dict[int, dict[str, object]] = {}
        self._files: dict[int, tuple[Path, str, int]] = {}
        self._artifacts: dict[int, str] = {}
        self._rows: dict[int, list[dict[str, Any]]] = {}
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    @staticmethod
    def _key(congress: int) -> str:
        return f"lewis-districts-{congress:03d}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._assets = provider.list_assets()
        missing = [c for c in self.congresses if c not in self._assets]
        if missing:
            raise ValueError(f"the release has no file for Congresses {missing}")
        ctx.artifact_urls = tuple(str(self._assets[c]["url"]) for c in self.congresses)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = tuple(str(c) for c in self.congresses)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(url=str(self._assets[c]["url"]), bytes=int(self._assets[c]["size"])) for c in self.congresses],  # type: ignore[call-overload]
            raw_path=self.retain_dir, stage_multiplier=0.0, database_multiplier=1.5, reserve_bytes=20 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        for congress in self.congresses:
            asset = self._assets[congress]
            size = int(asset["size"])  # type: ignore[call-overload]
            current = get_current_artifact(self._key(congress), dataset_id=SOURCE_ID)
            if current and current.get("local_path") and Path(current["local_path"]).is_file() and Path(current["local_path"]).stat().st_size == size:
                self._files[congress] = (Path(current["local_path"]), str(current["checksum_sha256"]), size)  # resume: keep retained bytes
                continue
            tmp = self.retain_dir / f".{asset['name']}.part"
            got, checksum = provider.download(str(asset["url"]), tmp)
            dest = retained_path(self.retain_dir / str(asset["name"]), checksum)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                tmp.unlink()
            else:
                tmp.replace(dest)
            self._files[congress] = (dest, checksum, got)
        ctx.checksums = tuple(self._files[c][1] for c in self.congresses)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        for congress, (path, checksum, size) in self._files.items():
            reg = register_artifact(
                SOURCE_ID, str(self._assets[congress]["url"]), str(path), self._key(congress), status="downloaded",
                checksum_sha256=checksum, bytes_downloaded=size, content_type="application/zip",
                metadata={"congress": congress, "citation": provider.CITATION, "licence": "MIT"},
            )
            self._artifacts[congress] = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        if self.download_only:
            return ctx
        for congress in self.congresses:
            self._rows[congress] = read_districts(self._files[congress][0])
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"congresses": [self.congresses[0], self.congresses[-1]], "download_only": self.download_only})
        self._run.__enter__()
        per: dict[int, dict[str, int]] = {}
        if not self.download_only:
            with connect() as conn:
                for congress, rows in self._rows.items():
                    start, end = congress_start(congress), congress_start(congress + 1)
                    vintage = start.year
                    new_geo = new_bounds = 0
                    for row in rows:
                        got = conn.execute(
                            "INSERT INTO core.geography (geography_type, geoid, state_fips, parent_geoid) VALUES (%s,%s,%s,%s) "
                            "ON CONFLICT (geography_type, geoid) DO NOTHING RETURNING geography_id",
                            (GEOGRAPHY_TYPE, row["geoid"], row["state_fips"], row["state_fips"]),
                        ).fetchone()
                        new_geo += 1 if got else 0
                        geography_id = got["geography_id"] if got else conn.execute(
                            "SELECT geography_id FROM core.geography WHERE geography_type=%s AND geoid=%s", (GEOGRAPHY_TYPE, row["geoid"])
                        ).fetchone()["geography_id"]
                        inserted = conn.execute(
                            "INSERT INTO core.geography_boundary (geography_id, boundary_vintage, valid_from, valid_to, geom, source_artifact_id) "
                            "SELECT %s, %s, %s, %s, "
                            "CASE WHEN ST_IsValid(g) THEN g ELSE ST_CollectionExtract(ST_MakeValid(g), 3) END, %s "
                            "FROM (SELECT ST_Transform(ST_GeomFromWKB(%s, 4269), 4326) AS g) s "
                            "ON CONFLICT (geography_id, boundary_vintage) DO NOTHING",
                            (geography_id, vintage, start, end, self._artifacts[congress], row["wkb"]),
                        ).rowcount
                        new_bounds += inserted
                    per[congress] = {"districts": len(rows), "geographies_created": new_geo, "boundaries_inserted": new_bounds}
                    self._run.record_target("core.geography_boundary", f"lewis:{congress}", parsed=len(rows), inserted=new_bounds)
                    conn.commit()
                for congress in self._rows:
                    path, checksum, size = self._files[congress]
                    register_artifact(SOURCE_ID, str(self._assets[congress]["url"]), str(path), self._key(congress), status="loaded",
                                      checksum_sha256=checksum, bytes_downloaded=size, content_type="application/zip",
                                      metadata={"congress": congress, "citation": provider.CITATION, "licence": "MIT"}, conn=conn)
                conn.commit()
        self.result = {
            "congresses": [self.congresses[0], self.congresses[-1]], "files": len(self._files), "download_only": self.download_only,
            "bytes": sum(f[2] for f in self._files.values()), "per_congress": per,
            "boundaries_inserted": sum(v["boundaries_inserted"] for v in per.values()),
        }
        self._run.record_count = self.result["boundaries_inserted"]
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


__all__ = ["GEOGRAPHY_TYPE", "LewisDistrictsConnector", "congress_start", "district_key", "hashlib", "read_districts"]
