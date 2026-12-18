"""Pack retained ACS 5-year Detailed Table files into ``fact.acs_table_row`` (Story 10.4).

Reads only artifacts already retained by the ACS bulk path (never downloads). For each
table it keeps the congressional-district rows (summary level 500) and stores one row per
release x district x table: estimates and margins of error as parallel arrays in the
catalog's field order. Suppressed or unavailable cells (the Census ``-555555555`` family,
blanks and symbols) become SQL NULL; the retained file keeps the original text.

Boundary vintage: a district row is stored only when its GEOID resolves to a boundary of
the release's vintage (2024 ACS -> the 2024 TIGER layer, 119th Congress). A district in the
file without such a boundary fails the table; nothing is guessed.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from ..db import connect
from ..repositories import acs_table_row as repo
from ..repositories.artifacts import current_artifacts
from .base import IngestionRun

DATASET_ID = "census.acs_5_bulk"
DISTRICT_PREFIX = b"5001900US"
SURVEY_WINDOW_YEARS = 5
_SENTINEL = re.compile(r"^-(\d)\1{7,}$")
_EST = re.compile(r"^([A-Z0-9]+)_E(\d+)$")
_MOE = re.compile(r"^([A-Z0-9]+)_M(\d+)$")


class PackError(ValueError):
    """A retained table cannot be packed safely."""


def clean_value(token: str) -> float | None:
    """Parse one cell; blanks, Census sentinel codes and symbols become None."""
    text = token.strip()
    if not text or _SENTINEL.match(text):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_header(header: str) -> list[tuple[str, int, int]]:
    """Return ``(estimate_id, estimate_column, margin_column)`` per field, in file order.

    Column positions come from the header itself, so both the interleaved layout
    (E001, M001, E002, M002 ...) and a block layout are read correctly. An estimate
    without a margin column, a margin without an estimate, a duplicate, or any other
    column is rejected.
    """
    names = header.rstrip("\r\n").lstrip("\ufeff").split("|")
    if not names or names[0] != "GEO_ID":
        raise PackError("first column is not GEO_ID")
    estimates: dict[tuple[str, str], tuple[str, int]] = {}
    moes: dict[tuple[str, str], int] = {}
    for position, name in enumerate(names[1:], start=1):
        if (m := _EST.match(name)) is not None:
            key = (m.group(1), m.group(2))
            if key in estimates:
                raise PackError(f"duplicate column {name}")
            estimates[key] = (name, position)
        elif (m := _MOE.match(name)) is not None:
            key = (m.group(1), m.group(2))
            if key in moes:
                raise PackError(f"duplicate column {name}")
            moes[key] = position
        else:
            raise PackError(f"unexpected column {name!r}")
    if set(estimates) != set(moes):
        raise PackError("estimate and margin of error columns do not pair up")
    return [(name, position, moes[key]) for key, (name, position) in estimates.items()]


def field_order_sha256(field_ids: list[str]) -> str:
    """Hash of the ordered estimate field ids a row was packed with."""
    return hashlib.sha256("\n".join(field_ids).encode()).hexdigest()


def pack_line(line: str, columns: list[tuple[int, int]]) -> tuple[str, list[float | None], list[float | None]]:
    """Split one data line into ``(geoid, estimates, margins)``.

    ``columns`` lists ``(estimate_column, margin_column)`` in catalog order.
    """
    cells = line.rstrip("\r\n").split("|")
    width = max(max(e, m) for e, m in columns) + 1
    if len(cells) != width:
        raise PackError(f"expected {width} cells, found {len(cells)}")
    geoid = cells[0].split("US", 1)[1] if "US" in cells[0] else ""
    return geoid, [clean_value(cells[e]) for e, _ in columns], [clean_value(cells[m]) for _, m in columns]


def _catalog_columns(layout: list[tuple[str, int, int]], catalog: list[str]) -> list[tuple[int, int]]:
    """Arrange the file's column pairs in catalog order; the field sets must be identical."""
    by_id = {name: (e, m) for name, e, m in layout}
    if sorted(by_id) != sorted(catalog):
        raise PackError("file estimate fields differ from the field catalog")
    return [by_id[name] for name in catalog]


def pack_table(
    conn: Any, artifact: dict[str, Any], table_id: str, release_year: int,
    districts: dict[str, tuple[Any, Any]], catalog_fields: list[str],
) -> tuple[int, int, int]:
    """Pack one retained table. Returns ``(parsed, inserted, existing)``."""
    path = Path(artifact["local_path"])
    if not path.is_file() or path.stat().st_size != int(artifact["bytes_downloaded"]):
        raise PackError(f"retained file missing or size changed: {path.name}")
    rows: list[tuple[Any, ...]] = []
    with path.open("rb") as handle:
        header = handle.readline().decode("utf-8-sig")
        columns = _catalog_columns(parse_header(header), catalog_fields)
        sha = field_order_sha256(catalog_fields)
        ordinal = 1
        for raw in handle:
            ordinal += 1
            if not raw.startswith(DISTRICT_PREFIX):
                continue
            geoid, est, moe = pack_line(raw.decode("utf-8"), columns)
            if geoid not in districts:
                raise PackError(f"district {geoid} has no {release_year} boundary")
            geography_id, boundary_id = districts[geoid]
            rows.append((
                release_year, date(release_year - SURVEY_WINDOW_YEARS + 1, 1, 1), date(release_year, 12, 31),
                SURVEY_WINDOW_YEARS, geography_id, boundary_id, table_id, len(catalog_fields), sha,
                est, moe, artifact["artifact_id"], ordinal,
            ))
    inserted = repo.insert_rows(conn, rows)
    return len(rows), inserted, len(rows) - inserted


def load_acs_packed(
    *, release_year: int = 2024, tables: list[str] | None = None, limit: int | None = None,
    report: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Pack every retained Detailed Table of one release for the release's congressional districts."""
    prefix = f"acs5-{release_year}-"
    with IngestionRun(DATASET_ID, {"release_year": release_year, "story": "10.4", "tables": tables or "all"}) as run:
        with connect() as conn:
            districts = repo.district_boundaries(conn, release_year)
            if not districts:
                raise PackError(f"no congressional-district boundaries for vintage {release_year}")
            catalog = repo.catalog_estimate_fields(conn, release_year)
            artifacts = {k: v for k, v in current_artifacts(DATASET_ID).items() if k.startswith(prefix)}
            wanted = sorted(artifacts) if tables is None else [f"{prefix}{t.lower()}" for t in tables]
            if limit:
                wanted = wanted[:limit]
            result: dict[str, Any] = {
                "release_year": release_year, "districts": len(districts), "tables": 0,
                "parsed": 0, "inserted": 0, "existing": 0, "no_artifact": [], "no_catalog": [], "failed": {},
            }
            for key in wanted:
                table_id = key[len(prefix):].upper()
                artifact = artifacts.get(key)
                if artifact is None:
                    result["no_artifact"].append(table_id)
                    continue
                if table_id not in catalog:
                    result["no_catalog"].append(table_id)
                    continue
                if report:
                    report(f"Packing {table_id}")
                try:
                    parsed, inserted, existing = pack_table(conn, artifact, table_id, release_year, districts, catalog[table_id])
                    conn.commit()
                except (PackError, OSError) as exc:
                    conn.rollback()
                    result["failed"][table_id] = str(exc)
                    continue
                result["tables"] += 1
                result["parsed"] += parsed
                result["inserted"] += inserted
                result["existing"] += existing
            result["stored"] = repo.count_rows(conn, release_year)
        run.record_target(
            "fact.acs_table_row", f"release={release_year}", inserted=result["inserted"],
            parsed=result["parsed"], existing=result["existing"], rejected=len(result["failed"]),
            status="succeeded" if not result["failed"] else "failed",
        )
        run.record_count = result["inserted"]
        if result["failed"] or result["no_artifact"]:
            run.mark_partial()
    return result
