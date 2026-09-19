"""Lake registry: logical roots, path locators and per-directory dispositions.

Where data lives is configuration, not code. ``inventory/lake_layout.yaml``
names logical roots (``active``, ``legacy``, ``project``), *locations* (path
templates tried in order) and *areas* (every directory or file the inventory
should recognise, with a disposition). Roots are resolved from settings, so a
different machine, or a folder that moved, changes a setting or one YAML line.

The scan is read-only: it never hashes, never follows symlinks, and never
descends into ``hold`` (sensitive) areas. Deleting is a separate, explicit step
(:mod:`opendiscourse_research.lake_prune`).
"""

from __future__ import annotations

import fnmatch
import os
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import click
import yaml

from .config import PROJECT_ROOT, settings

DISPOSITIONS = ("adopt", "keep", "hold", "review", "prune")
KINDS = (
    "raw",
    "derived",
    "upstream_checkout",
    "code",
    "database",
    "scratch",
    "link",
)


class LakeError(click.ClickException):
    """A location could not be resolved; the message says how to fix it.

    A ``ClickException`` so any CLI command shows it as a clean message.
    """


class LayoutError(ValueError):
    """The layout file is malformed."""


@dataclass(frozen=True)
class Candidate:
    """One place a location may live: a root name and a relative path template."""

    root: str
    path: str


@dataclass(frozen=True)
class Location:
    """A named locator: the first existing candidate wins."""

    name: str
    dataset_id: str | None
    trust: str | None
    candidates: tuple[Candidate, ...]


@dataclass(frozen=True)
class Area:
    """A recognised directory or file (wildcards per path segment) and its disposition."""

    root: str
    path: str
    dataset_id: str | None
    kind: str
    disposition: str
    trust: str | None
    reason: str

    @property
    def segments(self) -> tuple[str, ...]:
        return tuple(self.path.split("/"))

    @property
    def wildcards(self) -> int:
        return sum(1 for s in self.segments if any(c in s for c in "*?["))


@dataclass(frozen=True)
class Layout:
    """The parsed, validated layout file."""

    roots: dict[str, str]
    locations: dict[str, Location]
    areas: tuple[Area, ...]


def layout_file() -> Path:
    """The layout file: ``LAKE_LAYOUT_FILE`` if set, else the checkout's."""
    if settings.lake_layout_file:
        return Path(settings.lake_layout_file)
    return PROJECT_ROOT / "inventory" / "lake_layout.yaml"


def _relative(path: object, where: str) -> str:
    """Reject absolute, escaping or empty-segment paths so the layout stays portable."""
    if not isinstance(path, str) or not path:
        raise LayoutError(f"{where}: path must be a non-empty string")
    parts = path.split("/")
    if (
        path.startswith(("/", "~"))
        or any(part in ("", ".", "..") for part in parts)
        or ":" in parts[0]
    ):
        raise LayoutError(f"{where}: path must be relative and inside its root: {path!r}")
    return path


def _pattern(segment: str) -> str:
    """A template segment like ``{congress}`` matches anything when comparing paths."""
    out: list[str] = []
    depth = 0
    for char in segment:
        if char == "{":
            if depth == 0:
                out.append("*")
            depth += 1
        elif char == "}":
            depth -= 1
        elif depth == 0:
            out.append(char)
    return "".join(out)


def _overlaps(a: Sequence[str], b: Sequence[str]) -> bool:
    """Whether one path (with wildcards/templates) is a prefix of the other."""
    return all(
        fnmatch.fnmatchcase(_pattern(x).replace("*", "a"), _pattern(y))
        or fnmatch.fnmatchcase(_pattern(y).replace("*", "a"), _pattern(x))
        for x, y in zip(a, b, strict=False)
    )


def _parse(source: Path, text: str) -> Layout:
    raw = yaml.safe_load(text)
    if not isinstance(raw, dict) or raw.get("version") != 1:
        raise LayoutError(f"{source}: expected a mapping with version: 1")
    roots = dict(raw.get("roots") or {})
    if not roots:
        raise LayoutError(f"{source}: no roots defined")
    locations: dict[str, Location] = {}
    for name, item in (raw.get("locations") or {}).items():
        item = item or {}
        candidates = []
        for candidate in item.get("candidates") or []:
            if not isinstance(candidate, dict) or candidate.get("root") not in roots:
                raise LayoutError(f"location {name}: candidate needs a known root")
            candidates.append(
                Candidate(candidate["root"], _relative(candidate.get("path"), f"location {name}"))
            )
        if not candidates:
            raise LayoutError(f"location {name}: no candidates")
        locations[name] = Location(
            name, item.get("dataset_id"), item.get("trust"), tuple(candidates)
        )
    areas: list[Area] = []
    seen: set[tuple[str, str]] = set()
    for item in raw.get("areas") or []:
        if not isinstance(item, dict):
            raise LayoutError(f"{source}: each area must be a mapping")
        where = f"area {item.get('root')}:{item.get('path')}"
        if item.get("root") not in roots:
            raise LayoutError(f"{where}: unknown root")
        if item.get("disposition") not in DISPOSITIONS:
            raise LayoutError(f"{where}: disposition must be one of {DISPOSITIONS}")
        if item.get("kind") not in KINDS:
            raise LayoutError(f"{where}: kind must be one of {KINDS}")
        if not item.get("reason"):
            raise LayoutError(f"{where}: a reason is required")
        key = (item["root"], _relative(item.get("path"), where))
        if key in seen:
            raise LayoutError(f"{where}: duplicate area")
        seen.add(key)
        areas.append(
            Area(
                item["root"],
                key[1],
                item.get("dataset_id"),
                item["kind"],
                item["disposition"],
                item.get("trust"),
                str(item["reason"]),
            )
        )
    for area in areas:
        if area.disposition != "prune":
            continue
        for location in locations.values():
            for candidate in location.candidates:
                if candidate.root == area.root and _overlaps(
                    area.segments, candidate.path.split("/")
                ):
                    raise LayoutError(
                        f"prune area {area.root}:{area.path} overlaps location "
                        f"{location.name!r}; pruning it would break that location"
                    )
    return Layout(roots, locations, tuple(areas))


@lru_cache(maxsize=8)
def _load_cached(path: str, mtime_ns: int) -> Layout:
    source = Path(path)
    return _parse(source, source.read_text())


def load_layout(path: Path | None = None) -> Layout:
    """Load and validate the layout file (cached until the file changes)."""
    source = Path(path or layout_file())
    try:
        return _load_cached(str(source), source.stat().st_mtime_ns)
    except FileNotFoundError:
        raise LayoutError(
            f"Lake layout file not found: {source}. Run from the project checkout or set "
            "LAKE_LAYOUT_FILE / OPENDISCOURSE_HOME."
        ) from None


def _optional(value: str | None) -> Path | None:
    return Path(value).expanduser().resolve() if value else None


def resolve_roots() -> dict[str, Path | None]:
    """Map logical root names to directories from settings; unset roots are None."""
    active = _optional(settings.lake_root) or Path(settings.data_root).expanduser().resolve().parent
    return {
        "active": active,
        "legacy": _optional(settings.legacy_lake_root),
        "project": _optional(settings.legacy_project_root),
    }


def meta_dir() -> Path:
    """Where inventory and coverage reports are written (never under raw/)."""
    return resolve_roots()["active"] / "meta"


def _safe_key(value: object) -> str:
    text = str(value)
    if not text or os.sep in text or text in (".", ".."):
        raise LakeError(f"Unsafe value for a path template: {value!r}")
    return text


def locate(
    name: str,
    *,
    roots: Mapping[str, Path | None] | None = None,
    layout: Layout | None = None,
    **keys: object,
) -> Path | None:
    """Return the first existing candidate of a named location, or None."""
    layout = layout or load_layout()
    roots = resolve_roots() if roots is None else roots
    try:
        location = layout.locations[name]
    except KeyError:
        raise LakeError(f"Unknown lake location {name!r}") from None
    safe = {key: _safe_key(value) for key, value in keys.items()}
    for candidate in location.candidates:
        base = roots.get(candidate.root)
        if base is None:
            continue
        try:
            relative = candidate.path.format(**safe)
        except KeyError as exc:
            raise LakeError(f"Location {name!r} needs a value for {exc}") from exc
        found = base / relative
        if found.exists() or found.is_symlink():
            return found
    return None


def require_location(name: str, **keys: object) -> Path:
    """Like :func:`locate` but raise an actionable error when nothing exists."""
    found = locate(name, **keys)
    if found is not None:
        return found
    layout = load_layout()
    tried = ", ".join(f"{c.root}:{c.path}" for c in layout.locations[name].candidates)
    raise LakeError(
        f"Lake location {name!r} not found (tried {tried}). Set LEGACY_LAKE_ROOT / "
        "LEGACY_PROJECT_ROOT, or edit inventory/lake_layout.yaml."
    )


def _segment_match(pattern: Sequence[str], parts: Sequence[str]) -> bool:
    return all(fnmatch.fnmatchcase(p, pat) for p, pat in zip(parts, pattern, strict=False))


def _exact(area: Area, parts: Sequence[str]) -> bool:
    return len(area.segments) == len(parts) and _segment_match(area.segments, parts)


def _could_contain(area: Area, parts: Sequence[str]) -> bool:
    return len(area.segments) > len(parts) and _segment_match(area.segments, parts)


def best_area(areas: Sequence[Area], parts: Sequence[str]) -> Area | None:
    """The matching area: ``hold`` first, then fewest wildcards, then file order."""
    matches = [(i, a) for i, a in enumerate(areas) if _exact(a, parts)]
    if not matches:
        return None
    return min(
        matches, key=lambda m: (m[1].disposition != "hold", m[1].wildcards, m[0])
    )[1]


def measure(path: Path) -> dict[str, Any]:
    """Size, file count and newest mtime of a file or tree; symlinks are not followed.

    ``unreadable`` counts entries that could not be read, so sizes are known to
    be lower bounds when it is non-zero.
    """
    size = files = unreadable = 0
    newest = 0.0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            info = current.lstat()
            if current.is_symlink() or not current.is_dir():
                size += info.st_size
                files += 1
                newest = max(newest, info.st_mtime)
                continue
            with os.scandir(current) as entries:
                stack.extend(Path(entry.path) for entry in entries)
        except OSError:
            unreadable += 1
    return {
        "size_bytes": size,
        "files": files,
        "newest_mtime": newest or None,
        "unreadable": unreadable,
    }


def _entry_kind(path: Path) -> str:
    if path.is_symlink():
        return "link"
    return "dir" if path.is_dir() else "file"


def normalize_registered(paths: Iterable[str]) -> tuple[list[str], list[str]]:
    """Split registry paths into canonical absolute paths and unusable relative ones."""
    real: list[str] = []
    relative: list[str] = []
    for item in paths:
        (real if os.path.isabs(item) else relative).append(
            os.path.realpath(item) if os.path.isabs(item) else item
        )
    return real, relative


def registered_under(path: Path, registered_real: Sequence[str]) -> int:
    """How many canonical registry paths are at or below ``path`` (symlinks resolved)."""
    target = os.path.realpath(path)
    prefix = target + os.sep
    return sum(1 for item in registered_real if item == target or item.startswith(prefix))


def scan_root(
    root_name: str,
    base: Path,
    layout: Layout,
    *,
    registered_real: Sequence[str] = (),
    measure_hold: bool = False,
    progress: Callable[[str], None] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Classify everything under one root; returns (areas, unclassified)."""
    areas = [a for a in layout.areas if a.root == root_name]
    found: list[dict[str, Any]] = []
    unclassified: list[dict[str, Any]] = []

    def record(parts: tuple[str, ...], area: Area | None) -> None:
        path = base.joinpath(*parts)
        kind = _entry_kind(path)
        held = area is not None and area.disposition == "hold" and not measure_hold
        if kind == "link" or held:
            stats: dict[str, Any] = {
                "size_bytes": None,
                "files": None,
                "newest_mtime": None,
                "unreadable": 0,
            }
        else:
            stats = measure(path)
        row = {
            "root": root_name,
            "path": "/".join(parts),
            "fs_kind": kind,
            "registered_artifacts": registered_under(path, registered_real),
            **stats,
        }
        if kind == "link":
            row["link_target"] = os.readlink(path)
        if progress:
            progress(f"Inventory {root_name}: {row['path']}")
        if area is None:
            unclassified.append(row)
        else:
            found.append(
                {
                    **row,
                    "disposition": area.disposition,
                    "kind": area.kind,
                    "dataset_id": area.dataset_id,
                    "trust": area.trust,
                    "reason": area.reason,
                }
            )

    def walk(parts: tuple[str, ...]) -> None:
        directory = base.joinpath(*parts)
        try:
            names = sorted(os.listdir(directory))
        except OSError as exc:
            unclassified.append(
                {
                    "root": root_name,
                    "path": "/".join(parts) or ".",
                    "fs_kind": "dir",
                    "size_bytes": None,
                    "files": None,
                    "unreadable": 1,
                    "registered_artifacts": 0,
                    "error": str(exc),
                }
            )
            return
        for name in names:
            child = (*parts, name)
            area = best_area(areas, child)
            path = base.joinpath(*child)
            real_dir = path.is_dir() and not path.is_symlink()
            held = area is not None and area.disposition == "hold"
            if real_dir and not held and any(_could_contain(a, child) for a in areas):
                walk(child)
            else:
                record(child, area)

    walk(())
    return found, unclassified


def inventory(
    *,
    layout: Layout | None = None,
    roots: Mapping[str, Path | None] | None = None,
    registered: Sequence[str] = (),
    measure_hold: bool = False,
    only_root: str | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Report every configured root against the layout, without changing anything."""
    layout = layout or load_layout()
    roots = resolve_roots() if roots is None else roots
    if only_root and only_root not in layout.roots:
        raise LakeError(f"Unknown root {only_root!r}; choose from {', '.join(layout.roots)}")
    registered_real, registered_relative = normalize_registered(registered)
    report_roots: dict[str, Any] = {}
    all_areas: list[dict[str, Any]] = []
    unclassified: list[dict[str, Any]] = []
    for name in layout.roots:
        if only_root and name != only_root:
            continue
        base = roots.get(name)
        if base is None:
            report_roots[name] = {"status": "not_configured", "path": None}
            continue
        if not base.is_dir():
            report_roots[name] = {"status": "missing", "path": str(base)}
            continue
        report_roots[name] = {"status": "present", "path": str(base)}
        areas, loose = scan_root(
            name,
            base,
            layout,
            registered_real=registered_real,
            measure_hold=measure_hold,
            progress=progress,
        )
        all_areas.extend(areas)
        unclassified.extend(loose)
    summary: dict[str, dict[str, int]] = defaultdict(lambda: {"areas": 0, "bytes": 0})
    for row in all_areas:
        bucket = summary[row["disposition"]]
        bucket["areas"] += 1
        bucket["bytes"] += row["size_bytes"] or 0
    conflicts = [
        row
        for row in all_areas
        if row["disposition"] == "prune" and row["registered_artifacts"]
    ]
    return {
        "schema": 2,
        "kind": "lake_inventory",
        "generated_at": datetime.now(UTC).isoformat(),
        "layout_file": str(layout_file()),
        "only_root": only_root,
        "roots": report_roots,
        "areas": sorted(all_areas, key=lambda r: (r["root"], r["path"])),
        "unclassified": unclassified,
        "summary": dict(summary),
        "prune_conflicts": conflicts,
        "registered_relative_paths": len(registered_relative),
    }


def _human(size: int | None) -> str:
    if size is None:
        return "-"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:,.0f} {unit}" if unit == "B" else f"{value:,.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def format_inventory(result: dict[str, Any], dispositions: Iterable[str] | None = None) -> str:
    """Render the inventory grouped by disposition, biggest first."""
    unknown = set(dispositions or ()) - set(DISPOSITIONS)
    if unknown:
        raise LakeError(f"Unknown disposition {', '.join(sorted(unknown))}; use {DISPOSITIONS}")
    lines = []
    for name, info in result["roots"].items():
        lines.append(f"root {name}: {info['status']} {info['path'] or ''}".rstrip())
    wanted = set(dispositions or DISPOSITIONS)
    for disposition in DISPOSITIONS:
        rows = [r for r in result["areas"] if r["disposition"] == disposition]
        if disposition not in wanted or not rows:
            continue
        bucket = result["summary"][disposition]
        lines.append(f"\n{disposition.upper()}  {bucket['areas']} areas, {_human(bucket['bytes'])}")
        for row in sorted(rows, key=lambda r: -(r["size_bytes"] or 0)):
            flag = f" [{row['registered_artifacts']} registered]" if row["registered_artifacts"] else ""
            if row.get("unreadable"):
                flag += f" [{row['unreadable']} unreadable: size is a lower bound]"
            files = row["files"] if row["files"] is not None else "-"
            lines.append(
                f"  {_human(row['size_bytes']):>10}  {files:>8} files  "
                f"{row['root']}:{row['path']}{flag}\n{'':>34}{row['reason']}"
            )
    if result["unclassified"]:
        lines.append(f"\nUNCLASSIFIED  {len(result['unclassified'])}")
        for row in sorted(result["unclassified"], key=lambda r: -(r["size_bytes"] or 0)):
            note = f"  ({row['error']})" if row.get("error") else ""
            lines.append(f"  {_human(row['size_bytes']):>10}  {row['root']}:{row['path']}{note}")
    if result["prune_conflicts"]:
        lines.append("\nPRUNE CONFLICTS (contain registered artifacts; do not delete):")
        for row in result["prune_conflicts"]:
            lines.append(f"  {row['root']}:{row['path']} ({row['registered_artifacts']})")
    if result.get("registered_relative_paths"):
        lines.append(
            f"\n{result['registered_relative_paths']} registered artifact paths are relative "
            "and cannot be matched; resolve them before pruning."
        )
    return "\n".join(lines)
