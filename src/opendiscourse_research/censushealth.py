"""Read-only health reporting for Census bulk packages and canonical lineage."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import func, select

from .config import settings
from .db import session
from .models.acs_area import fact_acs_area_table
from .models.catalog import Resource
from .models.core import (
    business_pattern_table,
    decennial_dhc_value_table,
    geography_boundary_table,
    population_estimate_table,
)
from .repositories.artifacts import report_artifacts

FAMILIES = {
    "census.acs_5_bulk": {
        "name": "ACS 5-year bulk",
        "fact_table": "fact.acs_area_table",
    },
    "census.business_patterns": {
        "name": "County Business Patterns",
        "fact_table": "fact.business_pattern",
    },
    "census.population_estimates": {
        "name": "Population Estimates Program",
        "fact_table": "fact.population_estimate",
    },
    "census.decennial": {
        "name": "2020 Decennial DHC",
        "fact_table": "fact.decennial_dhc_value",
    },
    "census.tiger": {"name": "TIGER/Line", "fact_table": "core.geography_boundary"},
}

FACT_TABLES = {
    "census.acs_5_bulk": fact_acs_area_table,
    "census.business_patterns": business_pattern_table(),
    "census.population_estimates": population_estimate_table(),
    "census.decennial": decennial_dhc_value_table(),
    "census.tiger": geography_boundary_table(),
}


def plan_files() -> list[tuple[Path, dict[str, Any]]]:
    """Return readable Census bulk plans without changing their lifecycle state."""
    root = (
        Path(settings.data_root).expanduser().resolve().parent / "meta" / "bulk-plans"
    )
    result = []
    for path in sorted(root.glob("*.yaml")) if root.is_dir() else []:
        payload = yaml.safe_load(path.read_text()) or {}
        if payload.get("dataset") in FAMILIES:
            result.append((path, payload))
    return result


def classify_plan(
    plan: dict[str, Any], artifacts: list[dict[str, Any]], fact_count: int, *, tables_held: bool = False
) -> tuple[str, list[str]]:
    """Classify one plan from immutable artifact and canonical lineage evidence."""
    if tables_held:  # load-area-tables does not change the plan's state
        return "healthy", []
    state = str(plan.get("state", "draft"))
    expected = {str(item.get("artifact_key")) for item in plan.get("artifacts", [])}
    by_key = {str(row.get("artifact_key")): row for row in artifacts}
    missing = sorted(expected - set(by_key))
    errors = [f"missing artifact: {key}" for key in missing]
    errors.extend(
        f"artifact failed: {row['artifact_key']}"
        for row in artifacts
        if row.get("status") == "failed"
    )
    if state == "loaded" and errors:
        return "failed", errors
    if state == "loaded" and fact_count == 0:
        return "failed", ["loaded plan has no canonical artifact-linked rows"]
    if state == "loaded":
        return "healthy", []
    if state in {"draft", "approved", "downloaded", "staged"}:
        return "attention", []
    return "failed", [f"unknown plan lifecycle state: {state}"]


def _artifacts(keys: list[str]) -> list[dict[str, Any]]:
    """Read immutable artifact evidence through the shared typed reference."""
    return report_artifacts(keys)


def _acs_tables(plan: dict[str, Any]) -> set[tuple[int, str]]:
    """The (release, table) pairs that an ACS plan asks for; none for a complete release or another source."""
    if plan["dataset"] != "census.acs_5_bulk":
        return set()
    return {(int(item["release_year"]), str(item["table_id"])) for item in plan.get("artifacts", []) if item.get("kind") == "detailed_table"}


def _fact_count(plan: dict[str, Any], artifact_ids: list[str]) -> int:
    """Count the plan's canonical rows: by source file, or for ACS the loaded tables of its releases."""
    dataset_id = plan["dataset"]
    table = FACT_TABLES[dataset_id]
    if dataset_id == "census.acs_5_bulk":  # load-area-tables reads one file per release, not the plan's file per table
        wanted = _acs_tables(plan)
        with session() as active_session:
            held = active_session.execute(
                select(table.c.release_year, table.c.table_id).where(table.c.window_years == 5, table.c.release_year.in_({year for year, _ in wanted}))
            ).all()
        return len(wanted & {(int(year), str(name)) for year, name in held})
    if not artifact_ids:
        return 0
    with session() as active_session:
        return int(
            active_session.execute(
                select(func.count())
                .select_from(table)
                .where(table.c.source_artifact_id.in_(artifact_ids))
            ).scalar_one()
        )


def census_health() -> dict[str, Any]:
    """Persist a source-aware Census health report without loading provider data."""
    plans = plan_files()
    groups: dict[str, list[dict[str, Any]]] = {dataset: [] for dataset in FAMILIES}
    with session() as active_session:
        packages = {
            row["dataset_id"]: int(row["package_count"])
            for row in active_session.execute(
                select(Resource.dataset_id, func.count().label("package_count"))
                .where(Resource.dataset_id.in_(FAMILIES))
                .group_by(Resource.dataset_id)
            ).mappings()
        }
    for path, plan in plans:
        keys = [
            str(item["artifact_key"])
            for item in plan.get("artifacts", [])
            if item.get("artifact_key")
        ]
        artifacts = _artifacts(keys)
        facts = _fact_count(plan, [str(row["artifact_id"]) for row in artifacts])
        status, issues = classify_plan(plan, artifacts, facts, tables_held=0 < len(_acs_tables(plan)) == facts)
        groups[plan["dataset"]].append(
            {
                "path": str(path),
                "state": plan.get("state"),
                "scope": plan.get("canonical_load_scope"),
                "artifacts": artifacts,
                "canonical_rows": facts,
                "status": status,
                "issues": issues,
            }
        )
    families = []
    for dataset_id, meta in FAMILIES.items():
        entries = groups[dataset_id]
        status = (
            "unknown"
            if not entries
            else "failed"
            if any(item["status"] == "failed" for item in entries)
            else "attention"
            if any(item["status"] == "attention" for item in entries)
            else "healthy"
        )
        families.append(
            {
                "dataset_id": dataset_id,
                "name": meta["name"],
                "catalog_packages": packages.get(dataset_id, 0),
                "status": status,
                "plans": entries,
            }
        )
    result = {
        "schema": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "families": families,
    }
    result["status"] = (
        "failed"
        if any(row["status"] == "failed" for row in families)
        else "attention"
        if any(row["status"] in {"attention", "unknown"} for row in families)
        else "healthy"
    )
    target = (
        Path(settings.data_root).expanduser().resolve().parent
        / "meta"
        / "health"
        / "census.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, sort_keys=True, default=str) + "\n")
    result["report"] = str(target)
    return result
