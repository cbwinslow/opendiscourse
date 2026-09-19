"""Delete lake areas marked ``prune``: fresh inventory, full preflight, per-area record.

Deletion is irreversible, so this never trusts a saved report: it re-inventories
against the current layout, refuses the whole run if any prune area holds a
registered artifact (compared by canonical path), cannot be fully read, or
escapes its root, and only then deletes, appending one manifest line per area as
it goes so an interruption never loses the record of what is already gone.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .lake import LakeError, Layout, inventory, meta_dir


@dataclass
class PrunePlan:
    """What a prune run would delete, and why it may not be allowed to."""

    items: list[dict[str, Any]] = field(default_factory=list)
    refusals: list[str] = field(default_factory=list)
    bytes_total: int = 0


def plan_prune(
    *,
    layout: Layout | None = None,
    roots: Mapping[str, Path | None] | None = None,
    registered: Sequence[str] = (),
    progress: Callable[[str], None] | None = None,
) -> PrunePlan:
    """Inventory now and list every prune area, with every safety check applied."""
    report = inventory(layout=layout, roots=roots, registered=registered, progress=progress)
    resolved = {name: Path(info["path"]) for name, info in report["roots"].items() if info["path"]}
    plan = PrunePlan()
    if report["registered_relative_paths"]:
        plan.refusals.append(
            f"{report['registered_relative_paths']} registered artifact paths are relative "
            "and cannot be matched against the lake; resolve them first"
        )
    for area in (a for a in report["areas"] if a["disposition"] == "prune"):
        base = resolved[area["root"]]
        path = base / area["path"]
        label = f"{area['root']}:{area['path']}"
        if not (path.exists() or path.is_symlink()):
            continue
        if area["registered_artifacts"]:
            plan.refusals.append(f"{label} contains {area['registered_artifacts']} registered artifacts")
        if area.get("unreadable"):
            plan.refusals.append(f"{label} has {area['unreadable']} unreadable entries (size unknown)")
        if not path.is_symlink() and not Path(os.path.realpath(path)).is_relative_to(
            os.path.realpath(base)
        ):
            plan.refusals.append(f"{label} resolves outside its root")
        plan.items.append({**area, "abs_path": str(path)})
        plan.bytes_total += area["size_bytes"] or 0
    return plan


def _manifest_path() -> Path:
    directory = meta_dir() / "inventory"
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    candidate = directory / f"pruned-{stamp}.jsonl"
    counter = 1
    while candidate.exists():
        counter += 1
        candidate = directory / f"pruned-{stamp}-{counter}.jsonl"
    return candidate


def execute_prune(
    plan: PrunePlan,
    *,
    manifest: Path | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Delete every planned area; one manifest line per area, errors recorded not fatal."""
    if plan.refusals:
        raise LakeError("Refusing to prune:\n  " + "\n  ".join(plan.refusals))
    manifest = manifest or _manifest_path()
    deleted = failed = 0
    with manifest.open("a") as record:
        for item in plan.items:
            path = Path(item["abs_path"])
            entry = {
                k: item[k] for k in ("root", "path", "size_bytes", "files", "reason")
            }
            try:
                if path.is_symlink() or path.is_file():
                    path.unlink()
                elif path.exists():
                    shutil.rmtree(path)
                entry["status"] = "deleted"
                deleted += 1
            except OSError as exc:
                entry.update(status="error", error=str(exc))
                failed += 1
            entry["at"] = datetime.now(UTC).isoformat()
            record.write(json.dumps(entry) + "\n")
            record.flush()
            if progress:
                progress(f"{entry['status']}: {item['root']}:{item['path']}")
    return {"deleted": deleted, "failed": failed, "manifest": str(manifest)}
