"""TIGER/Line boundary-package planning utilities."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from ..capacity import GiB, remote_size, storage_preview
from ..config import settings
from ..providers.census import census_directory_links
from .base import client

LAYER_DIRS = (
    ("STATE", "state"),
    ("COUNTY", "county"),
    ("CBSA", "cbsa"),
)

_ZCTA_CUTOVER_YEAR = 2020

# Story 10.2 is intentionally one verified political-boundary vintage. Each
# future political vintage must be checked against Census before admission.
_POLITICAL_PACKAGES: dict[int, dict[str, int | str]] = {
    2024: {
        "congress": 119,
        "legislative_year": 2024,
        "valid_from": "2024-01-01",
    }
}
_POLITICAL_DIRECTORIES = (
    ("CD", "cd119"),
    ("SLDU", "sldu"),
    ("SLDL", "sldl"),
)

# Verified against the frozen official TIGER2024 publisher indexes on
# 2026-10-05. These are package completeness checks, not guessed jurisdiction
# lists: discovery still reads the Census directory, but a partial response
# may not silently become an approved manifest.
_POLITICAL_EXPECTED_MEMBER_COUNTS = {
    2024: {"cd119": 56, "sldu": 52, "sldl": 50},
}


def _zcta_layer(year: int) -> str:
    if year < _ZCTA_CUTOVER_YEAR:
        return f"ZCTA5/tl_{year}_us_zcta510.zip"
    return f"ZCTA520/tl_{year}_us_zcta520.zip"


# 2020 state-partitioned small-area layers: (Census directory, layer name used in
# stage/core, file suffix). Member counts were read from the frozen official
# TIGER2020 directory indexes on 2026-12-20 (50 states, DC and territories).
_SMALL_AREA_PACKAGES: dict[int, dict[str, int | str]] = {
    2020: {"valid_from": "2020-01-01"}
}
_SMALL_AREA_DIRECTORIES = (
    ("TRACT", "tract", "tract"),
    ("BG", "block_group", "bg"),
    ("PUMA20", "puma", "puma20"),
    ("PLACE", "place", "place"),
)
_SMALL_AREA_EXPECTED_MEMBER_COUNTS = {
    2020: {"tract": 56, "block_group": 56, "puma": 53, "place": 56},
}


# Areas of 2020 that are not in the small-area package: (directory below tiger/, layer, name pattern, reviewed file count).
# Counts read from the directory indexes on 2026-12-29. Elementary and secondary districts exist only where a state has them.
# California, Hawaii and Oregon have no 2020 voting-district file. Urban areas have a corrected file that replaces the first one.
_LOCAL_AREA_DIRECTORIES: dict[int, tuple[tuple[str, str, str, int], ...]] = {
    2020: (
        ("TIGER2020/COUSUB", "county_subdivision", r"tl_2020_(?P<state>[0-9]{2})_cousub", 56),
        ("TIGER2020/UNSD", "unsd", r"tl_2020_(?P<state>[0-9]{2})_unsd", 56),
        ("TIGER2020/ELSD", "elsd", r"tl_2020_(?P<state>[0-9]{2})_elsd", 26),
        ("TIGER2020/SCSD", "scsd", r"tl_2020_(?P<state>[0-9]{2})_scsd", 20),
        ("TIGER2020/UAC", "urban_area", r"tl_2020_(?P<state>us)_uac20_corrected", 1),
        ("TIGER2020/AIANNH", "aiannh", r"tl_2020_(?P<state>us)_aiannh", 1),
        ("TIGER2020PL/LAYER/VTD/2020", "vtd", r"tl_2020_(?P<state>[0-9]{2})_vtd20", 49),
    )
}


_MISSING_LAYERS: dict[int, frozenset[str]] = {2022: frozenset({"cbsa"})}


def tiger_layers(year: int) -> tuple[str, ...]:
    """Return the small national core-boundary members for one TIGER vintage."""
    missing = _MISSING_LAYERS.get(year, frozenset())
    core = tuple(
        f"{directory}/tl_{year}_us_{layer}.zip"
        for directory, layer in LAYER_DIRS
        if layer not in missing
    )
    return core + (_zcta_layer(year),)


def _root() -> Path:
    root = Path(settings.data_root).resolve().parent / "meta" / "bulk-plans"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _selection(resource: dict[str, Any]) -> tuple[int, str] | None:
    """Return the reviewed vintage and package for one TIGER catalog resource."""
    if resource.get("dataset_id") != "census.tiger":
        return None
    parts = str(resource.get("resource_key", "")).split(":")
    if len(parts) == 3 and parts[0] == "national" and parts[2] == "core-boundaries":
        try:
            return int(parts[1]), "national_core_boundaries"
        except ValueError:
            return None
    if len(parts) == 3 and parts[0] == "political" and parts[2] == "cd119-sld2024":
        try:
            return int(parts[1]), "political_district_boundaries"
        except ValueError:
            return None
    if (
        len(parts) == 3
        and parts[0] == "small-areas"
        and parts[2] == "tract-bg-puma-place"
    ):
        try:
            return int(parts[1]), "small_area_boundaries"
        except ValueError:
            return None
    if len(parts) == 3 and parts[0] == "local-areas" and parts[2] == "town-school-urban-tribal-voting":
        try:
            return int(parts[1]), "local_area_boundaries"
        except ValueError:
            return None
    return None


def _national_core_artifacts(year: int) -> list[dict[str, Any]]:
    base = f"https://www2.census.gov/geo/tiger/TIGER{year}"
    return [
        {
            "artifact_key": f"tiger-{year}-{path.split('/')[-1][:-4]}",
            "kind": path.split("/")[-1].removesuffix(".zip").split("_us_", 1)[1],
            "url": f"{base}/{path}",
            "filename": path.split("/")[-1],
            "boundary_vintage": year,
        }
        for path in tiger_layers(year)
    ]


def _require_political_member_count(
    year: int, kind: str, count: int, index_url: str
) -> None:
    """Fail closed when a reviewed frozen publisher index is incomplete."""
    expected = _POLITICAL_EXPECTED_MEMBER_COUNTS.get(year, {}).get(kind)
    if expected is None:
        raise ValueError(
            f"No reviewed TIGER member-count contract exists for {year} {kind}"
        )
    if count != expected:
        raise ValueError(
            f"Census {year} {kind} manifest at {index_url} returned {count} "
            f"ZIP members; expected reviewed publisher count {expected}"
        )


def discover_political_tiger_artifacts(year: int) -> list[dict[str, Any]]:
    """Enumerate exactly the political ZIPs Census publishes for one reviewed vintage.

    Census publishes 2024 CD/SLD TIGER/Line files state-by-state. Discovery uses
    the provider directory indexes instead of a hand-maintained state list, so
    missing chambers are represented by publisher absence rather than guessed 404s.
    """
    if year not in _POLITICAL_PACKAGES:
        raise ValueError(
            f"No reviewed TIGER political-boundary package is defined for {year}"
        )
    base = f"https://www2.census.gov/geo/tiger/TIGER{year}"
    artifacts: list[dict[str, Any]] = []
    with client() as http:
        for directory, kind in _POLITICAL_DIRECTORIES:
            index_url = f"{base}/{directory}/"
            response = http.get(index_url)
            response.raise_for_status()
            pattern = re.compile(
                rf"^tl_{year}_(?P<state>[0-9]{{2}})_{re.escape(kind)}[.]zip$"
            )
            matches = []
            for url in census_directory_links(index_url, response.text):
                filename = url.rsplit("/", 1)[-1]
                match = pattern.fullmatch(filename)
                if match:
                    matches.append((url, filename, match.group("state")))
            _require_political_member_count(
                year, kind, len(matches), index_url
            )
            for url, filename, state_fips in sorted(matches):
                artifacts.append(
                    {
                        "artifact_key": f"tiger-{year}-{kind}-{state_fips}",
                        "kind": kind,
                        "url": url,
                        "filename": filename,
                        "boundary_vintage": year,
                        "state_fips": state_fips,
                    }
                )
    natural_keys = {(item["kind"], item["state_fips"]) for item in artifacts}
    if len(natural_keys) != len(artifacts):
        raise ValueError("Census political TIGER discovery produced duplicate members")
    return artifacts


def discover_small_area_artifacts(year: int) -> list[dict[str, Any]]:
    """Enumerate the per-state tract, block group, PUMA and place ZIPs for one vintage.

    Discovery reads the Census directory indexes; a member count that differs
    from the reviewed publisher count fails closed instead of loading a partial
    layer.
    """
    if year not in _SMALL_AREA_PACKAGES:
        raise ValueError(f"No reviewed TIGER small-area package is defined for {year}")
    base = f"https://www2.census.gov/geo/tiger/TIGER{year}"
    artifacts: list[dict[str, Any]] = []
    with client() as http:
        for directory, kind, suffix in _SMALL_AREA_DIRECTORIES:
            index_url = f"{base}/{directory}/"
            response = http.get(index_url)
            response.raise_for_status()
            pattern = re.compile(
                rf"^tl_{year}_(?P<state>[0-9]{{2}})_{re.escape(suffix)}[.]zip$"
            )
            matches = []
            for url in census_directory_links(index_url, response.text):
                filename = url.rsplit("/", 1)[-1]
                match = pattern.fullmatch(filename)
                if match:
                    matches.append((url, filename, match.group("state")))
            expected = _SMALL_AREA_EXPECTED_MEMBER_COUNTS[year][kind]
            if len(matches) != expected:
                raise ValueError(
                    f"Census {year} {kind} manifest at {index_url} returned "
                    f"{len(matches)} ZIP members; expected reviewed publisher "
                    f"count {expected}"
                )
            for url, filename, state_fips in sorted(matches):
                artifacts.append(
                    {
                        "artifact_key": f"tiger-{year}-{kind}-{state_fips}",
                        "kind": kind,
                        "url": url,
                        "filename": filename,
                        "boundary_vintage": year,
                        "state_fips": state_fips,
                    }
                )
    natural_keys = {(item["kind"], item["state_fips"]) for item in artifacts}
    if len(natural_keys) != len(artifacts):
        raise ValueError("Census small-area TIGER discovery produced duplicate members")
    return artifacts


def discover_local_area_artifacts(year: int) -> list[dict[str, Any]]:
    """List the files of towns, school districts, urban areas, tribal areas and voting districts of one vintage.

    A folder that lists another number of files than reviewed stops the plan: part of a layer is never loaded.
    """
    if year not in _LOCAL_AREA_DIRECTORIES:
        raise ValueError(f"No reviewed TIGER local-area package is defined for {year}")
    artifacts: list[dict[str, Any]] = []
    with client() as http:
        for directory, kind, name, expected in _LOCAL_AREA_DIRECTORIES[year]:
            index_url = f"https://www2.census.gov/geo/tiger/{directory}/"
            response = http.get(index_url)
            response.raise_for_status()
            pattern = re.compile(name + "[.]zip")
            links = {url.rsplit("/", 1)[-1]: url for url in census_directory_links(index_url, response.text)}
            found = [(match.group("state"), filename, links[filename]) for filename in sorted(links) if (match := pattern.fullmatch(filename))]
            if len(found) != expected:
                raise ValueError(f"Census {year} {kind} manifest at {index_url} returned {len(found)} ZIP members; expected reviewed publisher count {expected}")
            artifacts += [{"artifact_key": f"tiger-{year}-{kind}-{state}", "kind": kind, "url": url, "filename": filename, "boundary_vintage": year,
                           **({} if state == "us" else {"state_fips": state})} for state, filename, url in found]
    return artifacts


def build_tiger_bulk_plan(
    basket_name: str, resources: list[dict[str, Any]]
) -> dict[str, Any]:
    """Create a review-only plan for one exact TIGER boundary package."""
    selections = sorted(
        {
            selected
            for resource in resources
            if (selected := _selection(resource)) is not None
        }
    )
    if len(selections) != 1:
        raise ValueError("Select exactly one TIGER boundary package.")
    year, package = selections[0]

    if package == "national_core_boundaries":
        artifacts = _national_core_artifacts(year)
        selection: dict[str, Any] = {
            "boundary_vintage": year,
            "package": package,
            "layers": [item["kind"] for item in artifacts],
        }
        source_pages = [f"https://www2.census.gov/geo/tiger/TIGER{year}/"]
    elif package == "small_area_boundaries":
        artifacts = discover_small_area_artifacts(year)
        selection = {
            "boundary_vintage": year,
            "package": package,
            "layers": [kind for _, kind, _ in _SMALL_AREA_DIRECTORIES],
            "valid_from": str(_SMALL_AREA_PACKAGES[year]["valid_from"]),
        }
        base = f"https://www2.census.gov/geo/tiger/TIGER{year}"
        source_pages = [f"{base}/{d}/" for d, _, _ in _SMALL_AREA_DIRECTORIES]
    elif package == "local_area_boundaries":
        artifacts = discover_local_area_artifacts(year)
        layers = _LOCAL_AREA_DIRECTORIES[year]
        selection = {"boundary_vintage": year, "package": package, "layers": [kind for _, kind, _, _ in layers], "valid_from": f"{year}-01-01"}
        source_pages = [f"https://www2.census.gov/geo/tiger/{directory}/" for directory, _, _, _ in layers]
    else:
        political = _POLITICAL_PACKAGES[year]
        artifacts = discover_political_tiger_artifacts(year)
        selection = {
            "boundary_vintage": year,
            "package": package,
            "layers": ["cd119", "sldu", "sldl"],
            "congress": int(political["congress"]),
            "legislative_year": int(political["legislative_year"]),
            "valid_from": str(political["valid_from"]),
        }
        base = f"https://www2.census.gov/geo/tiger/TIGER{year}"
        source_pages = [f"{base}/CD/", f"{base}/SLDU/", f"{base}/SLDL/"]

    return {
        "version": 1,
        "state": "draft",
        "provider": "census",
        "dataset": "census.tiger",
        "format": "TIGER/Line Shapefile ZIP",
        "created_at": datetime.now(UTC).isoformat(),
        "basket": basket_name,
        "selection": selection,
        "canonical_load_scope": (
            "not approved; select boundary layers after storage preview"
        ),
        "artifacts": artifacts,
        "storage": {
            "state": "unpreviewed",
            "stage_multiplier": 3.0,
            "database_multiplier": 2.0,
            "reserve_gib": 100,
        },
        "provenance": {
            "source_pages": source_pages,
            "note": (
                "Each Census ZIP remains immutable. Canonical boundaries retain "
                "boundary vintage, reviewed validity, and artifact lineage."
            ),
        },
    }


def write_tiger_bulk_plan(basket_name: str, resources: list[dict[str, Any]]) -> Path:
    path = _root() / f"tiger-{basket_name}.yaml"
    temp = path.with_suffix(".yaml.part")
    temp.write_text(
        yaml.safe_dump(build_tiger_bulk_plan(basket_name, resources), sort_keys=False)
    )
    temp.replace(path)
    return path


def preview_tiger_bulk_plan(
    path: Path, update: Callable[[str], None] | None = None
) -> dict[str, Any]:
    """Measure TIGER archive sizes without downloading them."""
    plan = yaml.safe_load(path.read_text()) or {}
    if plan.get("format") != "TIGER/Line Shapefile ZIP":
        raise ValueError(f"{path} is not a TIGER bulk plan")
    objects = []
    for artifact in plan["artifacts"]:
        if update:
            update(f"Sizing {artifact['artifact_key']}")
        objects.append(remote_size(artifact["url"]))
    s = plan["storage"]
    report = storage_preview(
        objects,
        stage_multiplier=float(s["stage_multiplier"]),
        database_multiplier=float(s["database_multiplier"]),
        reserve_bytes=int(s["reserve_gib"]) * GiB,
    )
    report.update(
        {
            "state": "preview",
            "plan": str(path),
            "artifact_count": len(plan["artifacts"]),
            "generated_at": datetime.now(UTC).isoformat(),
        }
    )
    out = path.with_suffix(".preview.json")
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    report["report"] = str(out)
    return report
