"""Census CVAP special tabulation Connector (``census.cvap``, Story 10.7).

Downloads one official 5-year ACS CVAP zip (releases 2016-2024) into ``DATA_ROOT``, retains it with its
checksum, and loads the congressional-district (119th Congress), state-senate and state-house
(2024 plan) files into ``fact.cvap_estimate``: 13 race/ethnicity lines per district with
total, voting-age, citizen and citizen-voting-age estimates and margins of error.

Releases before 2024 load congressional districts only, tied to the boundaries of the Congress the
file itself names: the warehouse holds state-legislative boundaries for the 2024 plan alone. In those
releases a district without a historical shape (Puerto Rico) keeps its geography with no boundary, and
"ZZ" codes (areas in no district, all water) with no geography are counted as skipped.

For 2024, each district GEOID must resolve to a 2024 boundary; a missing boundary, a missing line or a
non-numeric cell fails the load. Block-group, tract, place, county and state files in the zip
are retained as evidence but not loaded in this story.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..files import Member, members
from ..providers import cvap as provider
from ..repositories import cvap as repo
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "census.cvap"
LAYERS = (("CD.csv", "congressional_district"), ("SLDUC.csv", "sldu"), ("SLDLC.csv", "sldl"))
LINES = 13
LATEST = 2024  # the release whose three layers match the loaded 2024 boundaries
CONGRESS = re.compile(r"\((\d+)(?:st|nd|rd|th) Congress\)")
_MEASURES = ("tot", "adu", "cit", "cvap")


class CvapError(ValueError):
    """The CVAP file does not match its documented shape."""


def number(token: str) -> float | None:
    """Parse one cell; blank is NULL, anything else non-numeric is an error."""
    text = token.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        raise CvapError(f"non-numeric cell {token!r}") from None


def read_layer(member: Member) -> list[dict[str, Any]]:
    """Parse one CSV member into row dicts with ``geoid``, ``line``, ``title``, values and ordinal."""
    rows = []
    with member.open() as raw:
        for ordinal, source in enumerate(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")), start=2):
            row = {name.lower(): cell for name, cell in source.items()}  # headers are upper case before 2020
            if "US" not in row["geoid"]:
                raise CvapError(f"{member.name}: unexpected geoid {row['geoid']!r}")
            line = int(row["lnnumber"])
            if not 1 <= line <= LINES:
                raise CvapError(f"{member.name}: line {line} outside 1..{LINES}")
            values: list[float | None] = []
            for measure in _MEASURES:
                values += [number(row[f"{measure}_est"]), number(row[f"{measure}_moe"])]
            rows.append({"geoid": row["geoid"].split("US", 1)[1], "line": line, "title": row["lntitle"], "name": row["geoname"], "values": values, "ordinal": ordinal})
    return rows


def stated_congress(member: str, rows: list[dict[str, Any]]) -> int:
    """The one Congress every district name in the file states, e.g. ``(116th Congress)``."""
    found = {match.group(1) if (match := CONGRESS.search(row["name"])) else None for row in rows}
    if len(found) != 1 or None in found:
        raise CvapError(f"{member}: district names do not all state one Congress: {sorted(map(str, found))}")
    return int(found.pop() or 0)


def check_complete(member: str, rows: list[dict[str, Any]]) -> None:
    """Every geography must carry each of the 13 lines exactly once, with a stable title."""
    seen: dict[str, set[int]] = {}
    titles: dict[int, str] = {}
    for row in rows:
        lines = seen.setdefault(row["geoid"], set())
        if row["line"] in lines:
            raise CvapError(f"{member}: duplicate line {row['line']} for {row['geoid']}")
        lines.add(row["line"])
        if titles.setdefault(row["line"], row["title"]) != row["title"]:
            raise CvapError(f"{member}: line {row['line']} has two titles")
    short = [g for g, lines in seen.items() if lines != set(range(1, LINES + 1))]
    if short:
        raise CvapError(f"{member}: {len(short)} geographies lack some of the {LINES} lines (e.g. {short[0]})")


class CvapConnector:
    """10-stage Connector for the CVAP special tabulation."""

    source_id = SOURCE_ID

    def __init__(self, *, release: int = 2024, retain_dir: Path | None = None, rows_limit: int | None = None) -> None:
        if release not in provider.RELEASES:
            raise ValueError(f"CVAP release {release} is not approved; known: {sorted(provider.RELEASES)}")
        self.release = release
        self.retain_dir = retain_dir or (Path(settings.data_root) / "census" / "cvap" / str(release))
        self.rows_limit = rows_limit
        self._zip_path: Path | None = None
        self._checksum = ""
        self._size = 0
        self._artifact_id = ""
        self.layers = LAYERS if release == LATEST else LAYERS[:1]
        self.boundary_vintage = LATEST
        self._layers: dict[str, list[dict[str, Any]]] = {}
        self._known: dict[str, dict[str, tuple[Any, Any]]] = {}
        self.skipped: list[str] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    @property
    def _key(self) -> str:
        return f"cvap-{self.release}-csv"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (provider.RELEASES[self.release]["url"],)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(url=provider.RELEASES[self.release]["url"], bytes=provider.EXPECTED_BYTES)],
            raw_path=self.retain_dir,
            stage_multiplier=0.0,
            database_multiplier=0.1,
            reserve_bytes=1 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        url = provider.RELEASES[self.release]["url"]
        existing = register_artifact_lookup(self._key)
        if existing is not None:
            self._zip_path, self._checksum, self._size = Path(existing["local_path"]), existing["checksum_sha256"], int(existing["bytes_downloaded"])
            if not self._zip_path.is_file() or self._zip_path.stat().st_size != self._size:
                raise RuntimeError(f"retained CVAP zip is missing or changed: {self._zip_path}")
        else:
            tmp = self.retain_dir / f"{self._key}.part"
            self._size, self._checksum = provider.download(url, tmp)
            final = retained_path(self.retain_dir / f"{self._key}.zip", self._checksum)
            if final.exists():
                tmp.unlink()
            else:
                tmp.rename(final)
            self._zip_path = final
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._zip_path is not None
        reg = register_artifact(
            SOURCE_ID, provider.RELEASES[self.release]["url"], str(self._zip_path), self._key,
            status="downloaded", checksum_sha256=self._checksum, bytes_downloaded=self._size,
            content_type="application/zip", metadata={"release": self.release, "documentation": provider.RELEASES[self.release]["documentation"]},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._zip_path is not None
        published = {member.name: member for member in members(self._zip_path)}
        for name, _ in self.layers:
            if name not in published:
                raise CvapError(f"{self._zip_path.name} holds no {name}")
            rows = read_layer(published[name])
            check_complete(name, rows)
            self._layers[name] = rows
        if self.release != LATEST:
            congress = stated_congress("CD.csv", self._layers["CD.csv"])
            self.boundary_vintage = 1789 + 2 * (congress - 1)  # historical shapes are keyed by the Congress's first year
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        with connect() as conn:
            for member, geography_type in self.layers:
                known = repo.boundaries(conn, geography_type, self.boundary_vintage)
                if not known:
                    raise CvapError(f"{member}: no {self.boundary_vintage} boundary is loaded for this layer; load the boundaries first")
                geoids = {r["geoid"] for r in self._layers[member]}
                if self.release != LATEST:
                    shapeless = {g: (gid, None) for g, gid in repo.geographies(conn, geography_type).items() if g.endswith("ZZ") or g[:2] == "72"}
                    known = shapeless | known
                    self.skipped = sorted(g for g in geoids - set(known) if g.endswith("ZZ"))
                missing = sorted(geoids - set(known) - set(self.skipped))
                if missing:
                    raise CvapError(f"{member}: {len(missing)} geoids have no {self.boundary_vintage} boundary (e.g. {missing[0]})")
                self._known[member] = known
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"release": self.release, "story": "10.7"})
        self._run.__enter__()
        parsed = inserted = 0
        with connect() as conn:
            for member, geography_type in self.layers:
                known = self._known[member]
                batch = []
                for row in self._layers[member][: self.rows_limit]:
                    if row["geoid"] in self.skipped:
                        continue
                    geography_id, boundary_id = known[row["geoid"]]
                    batch.append((self.release, date(self.release - 4, 1, 1), date(self.release, 12, 31), geography_id, boundary_id, row["line"], row["title"], *row["values"], self._artifact_id, member, row["ordinal"]))
                parsed += len(batch)
                layer_inserted = repo.insert_rows(conn, batch)
                inserted += layer_inserted
                self._run.record_target("fact.cvap_estimate", f"{geography_type}:{self.release}", parsed=len(batch), inserted=layer_inserted, existing=len(batch) - layer_inserted)
            conn.commit()
            stored = repo.count_rows(conn, self.release)
        self.result = {"release": self.release, "boundary_vintage": self.boundary_vintage, "skipped_no_district": self.skipped, "parsed": parsed, "inserted": inserted, "existing": parsed - inserted, "stored": stored, "artifact_id": self._artifact_id}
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


def register_artifact_lookup(key: str) -> dict[str, Any] | None:
    """The current usable retained zip for ``key``, if one exists (never downloads twice)."""
    from ..repositories.artifacts import get_current_artifact

    return get_current_artifact(key, dataset_id=SOURCE_ID)
