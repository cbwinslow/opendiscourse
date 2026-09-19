"""Delete the lake areas that inventory/lake_layout.yaml marks `prune`.

Dry run by default. It re-inventories the lake against the current layout (never a
saved report), refuses the whole run if any area holds a registered artifact or
cannot be fully read, and with --yes deletes area by area, appending a manifest
line for each under <lake>/meta/inventory/.

    uv run python scripts/ops/prune_lake.py          # list what would go
    uv run python scripts/ops/prune_lake.py --yes    # delete it
"""

from __future__ import annotations

import argparse

from opendiscourse_research.lake_prune import execute_prune, plan_prune
from opendiscourse_research.repositories.artifacts import registered_local_paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--yes", action="store_true", help="actually delete")
    args = parser.parse_args()
    plan = plan_prune(registered=registered_local_paths())
    for item in plan.items:
        size = (item["size_bytes"] or 0) / 1e9
        verb = "DELETE" if args.yes else "WOULD DELETE"
        print(f"{verb} {size:8.2f} GB  {item['root']}:{item['path']}")
    print(f"{len(plan.items)} areas, {plan.bytes_total / 1e9:.1f} GB")
    for refusal in plan.refusals:
        print(f"REFUSED: {refusal}")
    if plan.refusals:
        return 2
    if args.yes:
        result = execute_prune(plan, progress=print)
        print(result)
        return 1 if result["failed"] else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
