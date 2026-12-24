"""IRS SOI congressional-district Connector (``irs.soi_congressional``, Story 10.9).

Downloads the IRS district CSV and its documentation guide for one tax year into ``DATA_ROOT``,
retains both with checksums, and loads every published numeric cell into
``fact.irs_soi_district_value`` (one row per state, district code, AGI bracket and variable).

Boundary basis: the IRS states which Congress its districts use (118th for tax year 2023). The
release table records that, the load refuses a guide that says otherwise, and the rows are NOT
linked to the warehouse's 119th-Congress districts. District codes follow the IRS file: ``00``
with other districts in the state is the state total; a state whose only code is ``00`` has one
at-large district; state ``00`` is the national total.

Disclosure semantics: the IRS excludes items with fewer than 20 returns for a district. The file
publishes those as 0, so a 0 may be a true zero or an excluded cell; it is loaded as published.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..files import members
from ..providers import irs_soi as provider
from ..repositories import irs_soi as repo
from ..repositories.artifacts import get_current_artifact
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "irs.soi_congressional"
KEY_COLUMNS = ("STATEFIPS", "STATE", "CONG_DISTRICT", "agi_stub")
VARIABLE = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
BATCH = 20_000


class SoiError(ValueError):
    """The IRS file or guide does not match its documented shape."""


def guide_congress(path: Path) -> int:
    """The Congress the IRS guide says its district boundaries are based on."""
    found = members(path, "word/document.xml")
    if len(found) != 1:
        raise SoiError(f"{path.name}: the IRS guide is not a Word document")
    with found[0].open() as raw:
        xml = raw.read().decode("utf-8", "ignore")
    text = re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", xml))  # the guide splits digits across runs
    match = re.search(r"boundariesarebasedonthe(\d+)(?:st|nd|rd|th)Congress", text)
    if not match:
        raise SoiError("the IRS guide does not state which Congress its district boundaries use")
    return int(match.group(1))


def read_csv(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse the district CSV into ``(variables, rows)``; any non-numeric cell is an error."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        if tuple(header[:4]) != KEY_COLUMNS:
            raise SoiError(f"unexpected leading columns {header[:4]}")
        variables = header[4:]
        if len(set(variables)) != len(variables) or not all(VARIABLE.fullmatch(v) for v in variables):
            raise SoiError("duplicate or malformed variable names")
        rows = []
        for ordinal, record in enumerate(reader, start=2):
            if len(record) != len(header):
                raise SoiError(f"row {ordinal}: {len(record)} cells, expected {len(header)}")
            try:
                values = [float(cell) for cell in record[4:]]
                stub = int(record[3])
            except ValueError:
                raise SoiError(f"row {ordinal}: non-numeric cell") from None
            rows.append({"state": record[0], "code": record[2], "stub": stub, "values": values, "ordinal": ordinal})
    if not rows:
        raise SoiError("file holds no data rows")
    return variables, rows


def classify(rows: list[dict[str, Any]]) -> None:
    """Tag each row national, state_total or district; reject duplicate keys."""
    codes: dict[str, set[str]] = {}
    for row in rows:
        codes.setdefault(row["state"], set()).add(row["code"])
    seen: set[tuple[str, str, int]] = set()
    for row in rows:
        key = (row["state"], row["code"], row["stub"])
        if key in seen:
            raise SoiError(f"duplicate row {key}")
        seen.add(key)
        if row["state"] == "00":
            row["kind"] = "national"
        elif row["code"] == "00" and len(codes[row["state"]]) > 1:
            row["kind"] = "state_total"
        else:
            row["kind"] = "district"
        if not 0 <= row["stub"] <= 10:
            raise SoiError(f"AGI bracket {row['stub']} outside 0..10")


class IrsSoiConnector:
    """10-stage Connector for the IRS SOI congressional-district file."""

    source_id = SOURCE_ID

    def __init__(self, *, tax_year: int = 2023, retain_dir: Path | None = None) -> None:
        if tax_year not in provider.RELEASES:
            raise ValueError(f"IRS SOI release {tax_year} is not approved; known: {sorted(provider.RELEASES)}")
        self.year = tax_year
        self.release = provider.RELEASES[tax_year]
        self.retain_dir = retain_dir or (Path(settings.data_root) / "irs" / "soi_congressional" / str(tax_year))
        self._files: dict[str, tuple[Path, str, int]] = {}
        self._artifacts: dict[str, str] = {}
        self._variables: list[str] = []
        self._rows: list[dict[str, Any]] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def _key(self, kind: str) -> str:
        return f"irs-soi-congressional-{self.year}-{kind}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (str(self.release["csv"]), str(self.release["guide"]))
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(url=str(self.release["csv"]), bytes=provider.EXPECTED_BYTES)],
            raw_path=self.retain_dir, stage_multiplier=0.0, database_multiplier=8.0, reserve_bytes=1 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        for kind, ext in (("csv", "csv"), ("guide", "docx")):
            existing = get_current_artifact(self._key(kind), dataset_id=SOURCE_ID)
            if existing is not None:
                path, checksum, size = Path(existing["local_path"]), existing["checksum_sha256"], int(existing["bytes_downloaded"])
                if not path.is_file() or path.stat().st_size != size:
                    raise RuntimeError(f"retained IRS {kind} is missing or changed: {path}")
            else:
                tmp = self.retain_dir / f"{self._key(kind)}.part"
                size, checksum = provider.download(str(self.release[kind]), tmp, kind=ext)
                path = retained_path(self.retain_dir / f"{self._key(kind)}.{ext}", checksum)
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
                SOURCE_ID, str(self.release[kind]), str(path), self._key(kind), status="downloaded",
                checksum_sha256=checksum, bytes_downloaded=size,
                content_type="text/csv" if kind == "csv" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                metadata={"tax_year": self.year, "page": self.release["page"]},
            )
            self._artifacts[kind] = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        stated = guide_congress(self._files["guide"][0])
        if stated != self.release["congress"]:
            raise SoiError(f"the IRS guide says the {stated}th Congress, release table says {self.release['congress']}")
        self._variables, self._rows = read_csv(self._files["csv"][0])
        classify(self._rows)
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        districts = {(r["state"], r["code"]) for r in self._rows if r["kind"] == "district"}
        if len(districts) != 436:  # 435 voting districts plus the District of Columbia delegate
            raise SoiError(f"expected 436 districts (435 plus DC), found {len(districts)}")
        stubs = {r["stub"] for r in self._rows}
        if 0 not in stubs:
            raise SoiError("no all-brackets (agi_stub 0) rows")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"tax_year": self.year, "story": "10.9"})
        self._run.__enter__()
        parsed = inserted = 0
        artifact = self._artifacts["csv"]
        with connect() as conn:
            batch: list[tuple[Any, ...]] = []

            def flush() -> None:
                nonlocal inserted
                if batch:
                    inserted += repo.insert_rows(conn, batch)
                    batch.clear()

            for row in self._rows:
                for name, value in zip(self._variables, row["values"], strict=True):
                    batch.append((self.year, self.release["congress"], row["state"], row["code"], row["kind"], row["stub"], name, value, artifact, row["ordinal"]))
                    parsed += 1
                if len(batch) >= BATCH:
                    flush()
            flush()
            conn.commit()
            stored = repo.count_rows(conn, self.year)
        districts = len({(r["state"], r["code"]) for r in self._rows if r["kind"] == "district"})
        self.result = {"tax_year": self.year, "congress": self.release["congress"], "districts": districts, "variables": len(self._variables),
                       "parsed": parsed, "inserted": inserted, "existing": parsed - inserted, "stored": stored, "artifact_id": artifact}
        self._run.record_count = inserted
        self._run.record_target("fact.irs_soi_district_value", f"tax_year={self.year}", parsed=parsed, inserted=inserted, existing=parsed - inserted)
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
