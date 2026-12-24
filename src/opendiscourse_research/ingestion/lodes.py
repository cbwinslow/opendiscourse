"""LEHD LODES Connector (``census.lodes``, Story 10.10): jobs by congressional district.

Per state and year it downloads four LEHD files into ``DATA_ROOT`` (block crosswalk, workplace
area characteristics WAC, residence area characteristics RAC, origin-destination OD), retains
each with its checksum, assigns every census block to the 119th-Congress district named in the
crosswalk, and loads:

* ``fact.lodes_district_measure``: workplace-side and residence-side job counts per district
  for every WAC/RAC measure (total, age, earnings, 20 industries, race, ethnicity, education,
  sex, and for workplaces firm age and size);
* ``fact.lodes_district_flow``: home-district to work-district commute pairs (OD main file:
  jobs whose home and workplace are both inside the state).

LODES block counts carry synthetic noise added by the Census Bureau, so a single block is not
reliable; district sums are the intended use. A block missing from the crosswalk, a district with
no 2024 boundary, or a duplicate block row fails the load.
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..files import members
from ..providers import lodes as provider
from ..repositories import cvap as geo_repo
from ..repositories import lodes as repo
from ..repositories.artifacts import get_current_artifact
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext, run_connector
from .division_boundary import STATE_FIPS

SOURCE_ID = "census.lehd_lodes"
STATES = frozenset(["al", "ak", "az", "ar", "ca", "co", "ct", "de", "dc", "fl", "ga", "hi", "id", "il", "in", "ia", "ks", "ky", "la", "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok", "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy"])
FILE_KINDS = ("xwalk", "wac", "rac", "od")


NO_DISTRICT = "9999"  # the crosswalk's code for a block in no district: open water and a few edge blocks (CT, IL, NH)
MAX_OUTSIDE = 0.005


class LodesError(ValueError):
    """A LODES file does not match its documented shape."""


@contextmanager
def read_gz(path: Path) -> Iterator[csv.DictReader]:
    """CSV reader over a gzip file; a file that is cut short fails instead of ending early."""
    [member] = members(path)
    with member.open() as raw:
        yield csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))


def read_crosswalk(path: Path) -> dict[str, str]:
    """Map 2020 block id to the 119th-Congress district id (``stcd119``)."""
    blocks: dict[str, str] = {}
    with read_gz(path) as reader:
        for row in reader:
            block, district = row["tabblk2020"], row["stcd119"]
            if block in blocks:
                raise LodesError(f"duplicate crosswalk block {block}")
            blocks[block] = district
    if not blocks:
        raise LodesError("empty crosswalk")
    return blocks


def aggregate_area(path: Path, key: str, blocks: dict[str, str]) -> dict[tuple[str, str], list[int]]:
    """Sum a WAC/RAC file to ``(district, measure) -> [jobs, blocks with a non-zero count for that measure]``."""
    totals: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    seen: set[str] = set()
    with read_gz(path) as reader:
        measures = [c for c in (reader.fieldnames or []) if c not in (key, "createdate")]
        if "C000" not in measures:
            raise LodesError(f"{path.name}: no C000 total column")
        for row in reader:
            block = row[key]
            if block in seen:
                raise LodesError(f"{path.name}: duplicate block {block}")
            seen.add(block)
            if block not in blocks:
                raise LodesError(f"{path.name}: block {block} is not in the crosswalk")
            district = blocks[block]
            for measure in measures:
                value = int(row[measure])
                if value < 0:
                    raise LodesError(f"{path.name}: negative count")
                cell = totals[(district, measure)]
                cell[0] += value
                if value > 0:
                    cell[1] += 1  # blocks with a non-zero count for this measure
    return totals


def aggregate_od(path: Path, blocks: dict[str, str]) -> dict[tuple[str, str, str], int]:
    """Sum the OD file to ``(home district, work district, measure) -> jobs``."""
    flows: dict[tuple[str, str, str], int] = defaultdict(int)
    with read_gz(path) as reader:
        measures = [c for c in (reader.fieldnames or []) if c not in ("w_geocode", "h_geocode", "createdate")]
        for row in reader:
            for side in ("w_geocode", "h_geocode"):
                if row[side] not in blocks:
                    raise LodesError(f"{path.name}: block {row[side]} is not in the crosswalk")
            home, work = blocks[row["h_geocode"]], blocks[row["w_geocode"]]
            for measure in measures:
                flows[(home, work, measure)] += int(row[measure])
    return flows


class LodesConnector:
    """10-stage Connector for LODES district aggregates (one state per run)."""

    source_id = SOURCE_ID

    def __init__(self, *, state: str = "al", year: int = 2022, retain_dir: Path | None = None) -> None:
        state = state.lower()
        if state not in STATES:
            raise ValueError(f"unknown state code {state!r}")
        if year not in provider.RELEASES:
            raise ValueError(f"LODES year {year} is not approved; known: {sorted(provider.RELEASES)}")
        self.state, self.year = state, year
        self.release = provider.RELEASES[year]
        self.urls = provider.file_urls(state, year)
        self.retain_dir = retain_dir or (Path(settings.data_root) / "census" / "lodes" / str(year) / state)
        self._files: dict[str, tuple[Path, str, int]] = {}
        self._artifacts: dict[str, str] = {}
        self._crosswalk: dict[str, str] = {}
        self._outside: dict[str, int] = {}
        self._measures: dict[tuple[str, tuple[str, str]], list[int]] = {}
        self._flows: dict[tuple[str, str, str], int] = {}
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def _key(self, kind: str) -> str:
        if kind == "xwalk":
            return f"lodes8-{self.state}-xwalk"  # one crosswalk serves every year
        return f"lodes8-{self.year}-{self.state}-{kind}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = tuple(self.urls.values())
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(url=u, bytes=provider.BYTES_PER_STATE_TRIAL // 4) for u in self.urls.values()],
            raw_path=self.retain_dir, stage_multiplier=0.0, database_multiplier=0.2, reserve_bytes=2 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        for kind in FILE_KINDS:
            existing = get_current_artifact(self._key(kind), dataset_id=SOURCE_ID)
            if existing is not None:
                path, checksum, size = Path(existing["local_path"]), existing["checksum_sha256"], int(existing["bytes_downloaded"])
                if not path.is_file() or path.stat().st_size != size:
                    raise RuntimeError(f"retained LODES {kind} file is missing or changed: {path}")
            else:
                tmp = self.retain_dir / f"{self._key(kind)}.part"
                size, checksum = provider.download(self.urls[kind], tmp)
                path = retained_path(self.retain_dir / f"{self._key(kind)}.csv.gz", checksum)
                if path.exists():
                    tmp.unlink()
                else:
                    tmp.rename(path)
            self._files[kind] = (path, checksum, size)
        ctx.checksums = tuple(c for _, c, _ in self._files.values())
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        for kind, (path, checksum, size) in self._files.items():
            reg = register_artifact(
                SOURCE_ID, self.urls[kind], str(path), self._key(kind), status="downloaded",
                checksum_sha256=checksum, bytes_downloaded=size, content_type="application/gzip",
                metadata={"state": self.state, "year": self.year, "kind": kind},
            )
            self._artifacts[kind] = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        self._crosswalk = read_crosswalk(self._files["xwalk"][0])
        for side, kind, key in (("workplace", "wac", "w_geocode"), ("residence", "rac", "h_geocode")):
            for (district, measure), value in aggregate_area(self._files[kind][0], key, self._crosswalk).items():
                self._measures[(side, (district, measure))] = value
        self._flows = aggregate_od(self._files["od"][0], self._crosswalk)
        self._outside = self._drop_blocks_without_district()
        return ctx

    def _drop_blocks_without_district(self) -> dict[str, int]:
        """Take out blocks that belong to no district and return the jobs left out; more than a trace is an error."""
        outside: dict[str, int] = {}
        for side in ("workplace", "residence"):
            jobs = {d: v[0] for (s, (d, m)), v in self._measures.items() if s == side and m == "C000"}
            outside[side] = jobs.get(NO_DISTRICT, 0)
            if outside[side] > MAX_OUTSIDE * sum(jobs.values()):
                raise LodesError(f"{outside[side]} of {sum(jobs.values())} jobs by {side} are in no district")
        self._crosswalk = {b: d for b, d in self._crosswalk.items() if d != NO_DISTRICT}
        self._measures = {k: v for k, v in self._measures.items() if k[1][0] != NO_DISTRICT}
        self._flows = {k: v for k, v in self._flows.items() if NO_DISTRICT not in k[:2]}
        return outside

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        with connect() as conn:
            known = geo_repo.boundaries(conn, "congressional_district", int(self.release["boundary_vintage"]))
        districts = set(self._crosswalk.values())
        missing = sorted(d for d in districts if d not in known)
        if missing:
            raise LodesError(f"{len(missing)} crosswalk districts have no {self.release['boundary_vintage']} boundary (e.g. {missing[0]})")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"state": self.state, "year": self.year, "story": "10.10"})
        self._run.__enter__()
        block_counts: dict[str, int] = defaultdict(int)
        for district in self._crosswalk.values():
            block_counts[district] += 1
        with connect() as conn:
            known = geo_repo.boundaries(conn, "congressional_district", int(self.release["boundary_vintage"]))
            measure_rows = [
                (self.year, known[d][0], known[d][1], side, m, v[0], v[1], self._artifacts["wac" if side == "workplace" else "rac"])
                for (side, (d, m)), v in sorted(self._measures.items())
            ]
            flow_rows = [
                (self.year, known[h][0], known[w][0], m, jobs, self._artifacts["od"])
                for (h, w, m), jobs in sorted(self._flows.items())
            ]
            inserted_m = repo.insert_measures(conn, measure_rows)
            inserted_f = repo.insert_flows(conn, flow_rows)
            conn.commit()
        self.result = {
            "state": self.state, "year": self.year, "districts": len(set(self._crosswalk.values())),
            "measure_rows": len(measure_rows), "measure_inserted": inserted_m,
            "flow_rows": len(flow_rows), "flow_inserted": inserted_f, "jobs_in_no_district": self._outside,
            "jobs_workplace": sum(v[0] for (s, (_, m)), v in self._measures.items() if s == "workplace" and m == "C000"),
            "jobs_residence": sum(v[0] for (s, (_, m)), v in self._measures.items() if s == "residence" and m == "C000"),
        }
        self._run.record_count = inserted_m + inserted_f
        self._run.record_target("fact.lodes_district_measure", f"{self.state}:{self.year}", parsed=len(measure_rows), inserted=inserted_m)
        self._run.record_target("fact.lodes_district_flow", f"{self.state}:{self.year}", parsed=len(flow_rows), inserted=inserted_f)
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


def backfill(states: list[str] | None = None, *, report: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Load every published year of each state, newest first; state-years already held are skipped.

    One failing state-year is reported and the rest continue; a rerun tries it again.
    """
    loaded = skipped = 0
    failed: dict[str, str] = {}
    for state in states or sorted(STATES):
        try:
            years = provider.available_years(state)
        except httpx.HTTPError as exc:
            failed[state] = str(exc)
            continue
        with connect() as conn:
            have = repo.loaded_years(conn, STATE_FIPS[state])
        skipped += len(have & set(years))
        for year in sorted(set(years) - have, reverse=True):
            try:
                run_connector(LodesConnector(state=state, year=year))
            except (OSError, RuntimeError, ValueError, httpx.HTTPError) as exc:
                failed[f"{state}-{year}"] = str(exc)
                continue
            loaded += 1
        if report:
            report(f"{state}: {len(years)} years published, {loaded} state-years loaded so far")
    return {"loaded": loaded, "skipped": skipped, "failed": failed}
