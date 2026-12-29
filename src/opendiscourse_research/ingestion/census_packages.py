"""One-step loads for Census boundary, population and district-crosswalk packages.

Each function names a reviewed package directly, so nothing has to be picked in the catalog
browser first. The plan file, size check and artifact registry are the same ones the separate
``ingest ...-bulk-*`` commands use, and a rerun resumes from the last finished phase.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from . import (
    census_crosswalk,
    connecticut_regions,
    pep_bulk,
    pep_load,
    tiger_bulk,
    tiger_load,
)
from .bulk import run_plan
from .connector import run_connector

#: These packages are at most a few GB, so they need less headroom than the 100 GiB bulk default.
RESERVE_GIB = 10
BOUNDARY_PACKAGES = ("districts", "core", "small-areas", "local-areas")
Update = Callable[[str], None] | None


def _with_reserve(path: Path) -> Path:
    """Lower the free-space reserve of a fresh plan; an already approved plan is left alone."""
    plan = yaml.safe_load(path.read_text()) or {}
    if plan.get("state") == "draft" and plan["storage"].get("reserve_gib") != RESERVE_GIB:
        plan["storage"]["reserve_gib"] = RESERVE_GIB
        path.write_text(yaml.safe_dump(plan, sort_keys=False))
    return path


def _boundary_selection(package: str, year: int) -> tuple[str, str]:
    """Return ``(plan name, catalog resource key)`` for one package and year."""
    if package == "districts":
        return f"district-{year}", f"political:{year}:cd119-sld{year}"
    if package == "core":
        return f"tiger{year}", f"national:{year}:core-boundaries"
    if package == "small-areas":
        return f"small-areas-{year}", f"small-areas:{year}:tract-bg-puma-place"
    if package == "local-areas":
        return f"local-areas-{year}", f"local-areas:{year}:town-school-urban-tribal-voting"
    raise ValueError(f"unknown boundary package {package!r}; choose one of {', '.join(BOUNDARY_PACKAGES)}")


def load_boundaries(package: str, year: int, update: Update = None) -> dict[str, Any]:
    """Download and load one TIGER/Line boundary package for one vintage."""
    name, key = _boundary_selection(package, year)
    path = tiger_bulk._root() / f"tiger-{name}.yaml"
    if not path.is_file():
        tiger_bulk.write_tiger_bulk_plan(name, [{"dataset_id": "census.tiger", "resource_key": key}])
    layers = (yaml.safe_load(path.read_text()) or {})["selection"]["layers"]
    return run_plan(
        _with_reserve(path), {"layers": layers}, preview=tiger_bulk.preview_tiger_bulk_plan,
        stage=tiger_load.stage_tiger, load=tiger_load.load_tiger, update=update, workers=4,
    )


def load_population(series: str, update: Update = None) -> dict[str, Any]:
    """Download and load one Census population-estimate series for the nation, states and counties."""
    if series not in pep_bulk.VINTAGE_SERIES:
        raise ValueError(f"unknown series {series!r}; choose one of {', '.join(pep_bulk.VINTAGE_SERIES)}")
    path = pep_bulk._root() / f"pep-pep{series}.yaml"
    if not path.is_file():
        pep_bulk.write_pep_bulk_plan(f"pep{series}", [{
            "dataset_id": "census.population_estimates",
            "resource_type": "National, state, and county totals",
            "resource_key": f"vintage:{series}",
        }])
    return run_plan(
        _with_reserve(path), {"geography_levels": ["nation", "state", "county"]},
        preview=pep_bulk.preview_pep_bulk_plan, stage=pep_load.stage_pep, load=pep_load.load_pep, update=update,
    )


def load_district_crosswalk(update: Update = None) -> dict[str, Any]:
    """Load how districts overlap other areas, and how Connecticut's old areas became its new ones, into ``core.geography_crosswalk``."""
    dataset = census_crosswalk.RELATIONSHIP_DATASET
    path = census_crosswalk._root() / f"{dataset.replace('.', '-')}.yaml"
    if not path.is_file():
        written = census_crosswalk.write_crosswalk_plan(dataset)
        if written != path:
            raise RuntimeError(f"crosswalk plan was written to {written}, expected {path}")
    result = run_plan(
        _with_reserve(path), {"families": list(census_crosswalk.FAMILIES)},
        preview=census_crosswalk.preview_crosswalk_plan,
        stage=lambda plan, note: sum(census_crosswalk.stage_crosswalk(plan, note).values()),
        load=lambda plan, note: sum(r["stored"] for r in census_crosswalk.load_crosswalk(plan, note).values()),
        update=update, workers=2,
    )
    regions = connecticut_regions.ConnecticutRegionsConnector()
    run_connector(regions)
    return {**result, "connecticut_regions": regions.result}
