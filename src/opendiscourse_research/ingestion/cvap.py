"""Census CVAP special tabulation Connector (``census.cvap``, Story 10.7).

Downloads the official 2020-2024 5-year ACS CVAP zip into ``DATA_ROOT``, retains it with its
checksum, and loads the congressional-district (119th Congress), state-senate and state-house
(2024 plan) files into ``fact.cvap_estimate``: 13 race/ethnicity lines per district with
total, voting-age, citizen and citizen-voting-age estimates and margins of error.

Each district GEOID must resolve to a 2024 boundary; a missing boundary, a missing line or a
non-numeric cell fails the load. Block-group, tract, place, county and state files in the zip
are retained as evidence but not loaded in this story.
"""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers import cvap as provider
from ..repositories import cvap as repo
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "census.cvap"
LAYERS = (("CD.csv", "congressional_district"), ("SLDUC.csv", "sldu"), ("SLDLC.csv", "sldl"))
LINES = 13
PERIOD_START, PERIOD_END = date(2020, 1, 1), date(2024, 12, 31)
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


def read_layer(archive: zipfile.ZipFile, member: str) -> list[dict[str, Any]]:
    """Parse one CSV member into row dicts with ``geoid``, ``line``, ``title``, values and ordinal."""
    rows = []
    with archive.open(member) as raw:
        for ordinal, row in enumerate(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")), start=2):
            if "US" not in row["geoid"]:
                raise CvapError(f"{member}: unexpected geoid {row['geoid']!r}")
            line = int(row["lnnumber"])
            if not 1 <= line <= LINES:
                raise CvapError(f"{member}: line {line} outside 1..{LINES}")
            values: list[float | None] = []
            for measure in _MEASURES:
                values += [number(row[f"{measure}_est"]), number(row[f"{measure}_moe"])]
            rows.append({"geoid": row["geoid"].split("US", 1)[1], "line": line, "title": row["lntitle"], "values": values, "ordinal": ordinal})
    return rows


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
        self._layers: dict[str, list[dict[str, Any]]] = {}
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
        with zipfile.ZipFile(self._zip_path) as archive:
            for member, _ in LAYERS:
                rows = read_layer(archive, member)
                check_complete(member, rows)
                self._layers[member] = rows
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        with connect() as conn:
            for member, geography_type in LAYERS:
                known = repo.boundaries(conn, geography_type, self.release)
                missing = sorted({r["geoid"] for r in self._layers[member]} - set(known))
                if missing:
                    raise CvapError(f"{member}: {len(missing)} geoids have no {self.release} boundary (e.g. {missing[0]})")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"release": self.release, "story": "10.7"})
        self._run.__enter__()
        parsed = inserted = 0
        with connect() as conn:
            for member, geography_type in LAYERS:
                known = repo.boundaries(conn, geography_type, self.release)
                batch = []
                for row in self._layers[member][: self.rows_limit]:
                    geography_id, boundary_id = known[row["geoid"]]
                    batch.append((self.release, PERIOD_START, PERIOD_END, geography_id, boundary_id, row["line"], row["title"], *row["values"], self._artifact_id, member, row["ordinal"]))
                parsed += len(batch)
                layer_inserted = repo.insert_rows(conn, batch)
                inserted += layer_inserted
                self._run.record_target("fact.cvap_estimate", f"{geography_type}:{self.release}", parsed=len(batch), inserted=layer_inserted, existing=len(batch) - layer_inserted)
            conn.commit()
            stored = repo.count_rows(conn, self.release)
        self.result = {"release": self.release, "parsed": parsed, "inserted": inserted, "existing": parsed - inserted, "stored": stored, "artifact_id": self._artifact_id}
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
