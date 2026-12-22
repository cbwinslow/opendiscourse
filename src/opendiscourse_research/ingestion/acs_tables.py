"""Load chosen ACS 5-year tables for every release since 2009 into ``fact.acs_table_row``.

One run is one release: the nation, states, counties and congressional districts for the tables in
``inventory/acs_core_tables.yaml``. The unedited responses are kept together in one zip file. Each
district row is tied to the map of the Congress the Census Bureau names in it. Withheld or
unavailable cells load as empty. Overlapping five-year windows are not independent yearly readings.
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import PROJECT_ROOT, settings
from ..db import connect
from ..providers import census_acs as provider
from ..repositories import acs_table_row as repo
from ..repositories.artifacts import get_current_artifact
from ..repositories.legislation import register_artifact
from .acs_packed import SURVEY_WINDOW_YEARS, clean_value, field_order_sha256
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "census.acs_5"
TABLES_FILE = PROJECT_ROOT / "inventory" / "acs_core_tables.yaml"
EXPECTED_BYTES = 60 * 1024 * 1024
WORKERS = 4
_FIELD = re.compile(r"^([BC]\d{5}[A-Z]*)_(\d{3})E$")
_CONGRESS = re.compile(r"\((\d+)(?:st|nd|rd|th) Congress\)")


class AcsTableError(ValueError):
    """A response does not have the documented shape."""


def core_tables(path: Path = TABLES_FILE) -> list[str]:
    """The table ids chosen for loading."""
    return list(yaml.safe_load(path.read_text(encoding="utf-8"))["tables"])


def boundary_vintage(congress: int) -> int:
    """Historical maps are keyed by the Congress's first year; the 119th is the Census 2024 set."""
    return 2024 if congress == 119 else 1789 + 2 * (congress - 1)


def table_fields(content: bytes, table: str) -> dict[str, str]:
    """Estimate field ids in the warehouse's form (``B19013_E001``) with their labels."""
    fields = {}
    for name, detail in json.loads(content)["variables"].items():
        match = _FIELD.fullmatch(name)
        if match and match.group(1) == table:
            fields[f"{table}_E{match.group(2)}"] = str(detail.get("label", ""))
    if not fields:
        raise AcsTableError(f"{table}: the field list holds no estimates")
    return dict(sorted(fields.items()))


def _number(cell: Any) -> float | None:
    return None if cell is None else clean_value(str(cell))


def parse_rows(content: bytes, table: str, fields: list[str], geography: str) -> list[dict[str, Any]]:
    """Rows as ``geoid``, ``name``, ``congress`` (districts only), estimates and margins in field order."""
    header, *body = json.loads(content)
    position = {name: i for i, name in enumerate(header)}
    numbers = [field.rsplit("_E", 1)[1] for field in fields]
    try:
        estimates = [position[f"{table}_{n}E"] for n in numbers]
        margins = [position[f"{table}_{n}M"] for n in numbers]
        geo_id, name = position["GEO_ID"], position["NAME"]
    except KeyError as exc:
        raise AcsTableError(f"{table} {geography}: column {exc} is missing") from None
    extra = {c for c in header if re.fullmatch(rf"{table}_\d{{3}}E", c)} - {f"{table}_{n}E" for n in numbers}
    if extra:
        raise AcsTableError(f"{table} {geography}: columns not in the field list: {sorted(extra)[:3]}")
    rows = []
    for ordinal, cells in enumerate(body, start=1):
        congress = None
        geoid = "us" if geography == "nation" else str(cells[geo_id]).split("US", 1)[-1]
        if geography == "congressional_district":
            match = _CONGRESS.search(str(cells[name]))
            if geoid.endswith("ZZ"):  # water and other land in no district
                continue
            if not match:
                raise AcsTableError(f"{table}: district {geoid} names no Congress: {cells[name]!r}")
            congress = int(match.group(1))
        rows.append({
            "geoid": geoid, "name": cells[name], "congress": congress, "ordinal": ordinal,
            "estimates": [_number(cells[i]) for i in estimates], "margins": [_number(cells[i]) for i in margins],
        })
    if not rows:
        raise AcsTableError(f"{table} {geography}: no rows")
    if len({r["geoid"] for r in rows}) != len(rows):
        raise AcsTableError(f"{table} {geography}: repeated geography")
    return rows


class AcsTablesConnector:
    """10-stage Connector for one ACS 5-year release."""

    source_id = SOURCE_ID

    def __init__(
        self, *, year: int, tables: list[str] | None = None, retain_dir: Path | None = None,
        client: provider.AcsClient | None = None, report: Callable[[str], None] | None = None,
    ) -> None:
        if year < provider.FIRST_YEAR:
            raise ValueError(f"the first ACS 5-year release is {provider.FIRST_YEAR}")
        if client is None and not settings.census_api_key:
            raise ValueError("CENSUS_API_KEY is not set in .env; a key is free at https://api.census.gov/data/key_signup.html")
        self.year = year
        self.tables = tables or core_tables()
        self.retain_dir = retain_dir or (Path(settings.data_root) / "census" / "acs_5_api" / str(year))
        self._client = client
        self._report = report or (lambda text: None)
        self._path: Path | None = None
        self._checksum = ""
        self._size = 0
        self._artifact_id = ""
        self._published: list[str] = []
        self._fields: dict[str, dict[str, str]] = {}
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    @property
    def _key(self) -> str:
        """Changes with the table list, so adding a table downloads the release again."""
        return f"acs5-api-{self.year}-{hashlib.sha256(' '.join(sorted(self.tables)).encode()).hexdigest()[:8]}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (f"{provider.BASE}/{self.year}/acs/acs5",)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(
            [RemoteObject(url=ctx.artifact_urls[0], bytes=EXPECTED_BYTES)],
            raw_path=self.retain_dir, stage_multiplier=0.0, database_multiplier=5.0, reserve_bytes=2 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def _download(self, target: Path) -> None:
        api = self._client or provider.AcsClient(str(settings.census_api_key))
        try:
            groups = api.groups(self.year)
            published = {g["name"] for g in json.loads(groups)["groups"]}
            wanted = [t for t in self.tables if t in published]
            if not wanted:
                raise AcsTableError(f"none of the chosen tables is published for {self.year}")
            jobs = [(f"{t}/fields.json", api.variables, (self.year, t)) for t in wanted]
            jobs += [(f"{t}/{g}.json", api.rows, (self.year, t, g)) for t in wanted for g in provider.GEOGRAPHIES]
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive, ThreadPoolExecutor(WORKERS) as pool:
                archive.writestr("groups.json", groups)
                results = pool.map(lambda job: job[1](*job[2]), jobs)
                for done, ((member, _, _), content) in enumerate(zip(jobs, results, strict=True), start=1):
                    archive.writestr(member, content)
                    if done % 25 == 0:
                        self._report(f"ACS {self.year}: {done} of {len(jobs)} files")
        finally:
            if self._client is None:
                api.close()

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        existing = get_current_artifact(self._key, dataset_id=SOURCE_ID)
        if existing is not None:
            self._path, self._checksum, self._size = Path(existing["local_path"]), existing["checksum_sha256"], int(existing["bytes_downloaded"])
            if not self._path.is_file() or self._path.stat().st_size != self._size:
                raise RuntimeError(f"retained ACS file is missing or changed: {self._path}")
        else:
            self.retain_dir.mkdir(parents=True, exist_ok=True)
            tmp = self.retain_dir / f"{self._key}.part"
            self._download(tmp)
            self._checksum, self._size = hashlib.sha256(tmp.read_bytes()).hexdigest(), tmp.stat().st_size
            final = retained_path(self.retain_dir / f"{self._key}.zip", self._checksum)
            tmp.replace(final)
            self._path = final
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        reg = register_artifact(
            SOURCE_ID, f"{provider.BASE}/{self.year}/acs/acs5", str(self._path), self._key, status="downloaded",
            checksum_sha256=self._checksum, bytes_downloaded=self._size, content_type="application/zip",
            metadata={"release_year": self.year, "tables": self.tables, "request": provider.table_url(self.year, "{table}", "county")},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._path is not None
        with zipfile.ZipFile(self._path) as archive:
            self._published = [t for t in self.tables if f"{t}/fields.json" in archive.namelist()]
            self._fields = {t: table_fields(archive.read(f"{t}/fields.json"), t) for t in self._published}
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        """A release already in the field catalog must describe each table the same way."""
        with connect() as conn:
            catalog = repo.catalog_estimate_fields(conn, self.year)
        for table, fields in self._fields.items():
            if table in catalog and catalog[table] != list(fields):
                raise AcsTableError(f"{table}: fields differ from the {self.year} field catalog")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._path is not None
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"release_year": self.year, "tables": len(self._published)})
        self._run.__enter__()
        parsed = inserted = 0
        no_map: set[str] = set()
        with connect() as conn, zipfile.ZipFile(self._path) as archive:
            repo.add_catalog_fields(conn, self.year, self._fields, self._artifact_id)
            places = repo.PlaceResolver(conn)
            for table in self._published:
                fields = list(self._fields[table])
                sha = field_order_sha256(fields)
                batch = []
                for geography in provider.GEOGRAPHIES:
                    for row in parse_rows(archive.read(f"{table}/{geography}.json"), table, fields, geography):
                        vintage = boundary_vintage(row["congress"]) if row["congress"] else self.year
                        geography_id, boundary_id = places.resolve(geography, row["geoid"], row["name"], vintage)
                        if row["congress"] and boundary_id is None:
                            no_map.add(row["geoid"])
                        batch.append((
                            self.year, date(self.year - SURVEY_WINDOW_YEARS + 1, 1, 1), date(self.year, 12, 31),
                            SURVEY_WINDOW_YEARS, geography_id, boundary_id, table, len(fields), sha,
                            row["estimates"], row["margins"], self._artifact_id, row["ordinal"],
                        ))
                inserted += repo.copy_rows(conn, batch)
                parsed += len(batch)
                self._report(f"ACS {self.year}: loaded {table}")
            conn.commit()
        self.result = {
            "release_year": self.year, "tables": len(self._published), "parsed": parsed, "inserted": inserted,
            "existing": parsed - inserted, "not_published": sorted(set(self.tables) - set(self._published)),
            "districts_without_a_map": sorted(no_map), "artifact_id": self._artifact_id,
        }
        self._run.record_count = inserted
        self._run.record_target(
            "fact.acs_table_row", f"release={self.year}", parsed=parsed, inserted=inserted, existing=parsed - inserted,
        )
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
