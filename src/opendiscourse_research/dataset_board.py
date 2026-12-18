"""Dataset board: one view of every planned dataset and what stops it loading.

Reads only the checked-in inventory (roadmap, sources, contracts); it never
touches the network or the database. A dataset is ``ready`` only when its
source is registered, an approved contract exists, and its roadmap gate is not
waiting on a person-join review. Nothing here authorizes a download.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DONE_STATUSES = frozenset({"loaded", "downloaded"})


@dataclass(frozen=True)
class BoardRow:
    """One dataset with its next blocking step."""

    dataset: str
    status: str
    gate: str
    priority: str
    stage: int
    has_source: bool
    contract: str
    state: str
    next_step: str


def _read(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text())
    return payload if isinstance(payload, dict) else {}


def _source_ids(sources: dict[str, Any]) -> set[str]:
    found: set[str] = set()
    for provider in sources.get("providers", []) or []:
        for dataset in provider.get("datasets", []) or []:
            if dataset.get("id"):
                found.add(str(dataset["id"]))
    return found


def _contract_approvals(contracts_dir: Path) -> dict[str, str]:
    """Map dataset id to its best contract approval (``approved`` beats the rest)."""
    best: dict[str, str] = {}
    for path in sorted(contracts_dir.glob("*.yaml")):
        for contract in _read(path).get("contracts", []) or []:
            dataset = contract.get("dataset")
            if not dataset or not contract.get("enabled", True):
                continue
            approval = str(contract.get("approval", "draft"))
            if best.get(str(dataset)) != "approved":
                best[str(dataset)] = approval
    return best


def classify(
    status: str, gate: str, has_source: bool, approval: str
) -> tuple[str, str]:
    """Return ``(state, next_step)`` for one dataset."""
    if status in DONE_STATUSES:
        return "done", "none: loaded"
    if status == "partial":
        return "partial", "extend the loaded slice within its contract"
    if not has_source:
        return "needs_source", "register the source and endpoint in sources.yaml"
    if approval != "approved":
        return "needs_contract", "write the contract (coverage, licence, size) and capacity preview"
    if gate == "person_join":
        return "gated", "wait for the reviewed person-join (identitygate)"
    return "ready", "build the Connector and load a trial slice"


def build_board(
    root: Path = ROOT,
) -> list[BoardRow]:
    """Combine roadmap, sources and contracts into one ordered board."""
    inventory = root / "inventory"
    roadmap = _read(inventory / "dataset-roadmap.yaml").get("datasets", []) or []
    sources = _source_ids(_read(inventory / "sources.yaml"))
    approvals = _contract_approvals(inventory / "contracts")
    rows: list[BoardRow] = []
    for item in roadmap:
        dataset = str(item["id"])
        approval = approvals.get(dataset) or approvals.get(str(item.get("existing", "")), "none")
        has_source = dataset in sources or str(item.get("existing", "")) in sources
        state, next_step = classify(
            str(item.get("status", "planned")), str(item.get("gate", "")), has_source, approval
        )
        rows.append(
            BoardRow(
                dataset=dataset,
                status=str(item.get("status", "planned")),
                gate=str(item.get("gate", "")),
                priority=str(item.get("priority", "")),
                stage=int(item.get("stage", 0)),
                has_source=has_source,
                contract=approval,
                state=state,
                next_step=next_step,
            )
        )
    rows.sort(key=lambda row: (row.priority, row.stage, row.dataset))
    return rows


def build_universe(root: Path = ROOT) -> list[dict[str, Any]]:
    """Every dataset the project knows about, so none is forgotten.

    Merges three layers: roadmap rows (``planned``/``partial``/``done``), datasets
    registered in ``sources.yaml`` that the roadmap does not list, and documented
    candidates. Policy exclusions are listed with their reason. Adding a row to any
    inventory file makes it appear here without further edits.
    """
    inventory = root / "inventory"
    board = {row.dataset: row for row in build_board(root)}
    rows: list[dict[str, Any]] = [
        {"id": r.dataset, "layer": "roadmap", "domain": r.dataset.split(".")[0], "state": r.state, "gate": r.gate}
        for r in board.values()
    ]
    registered = _source_ids(_read(inventory / "sources.yaml"))
    candidates = _read(inventory / "candidate-datasets.yaml")
    excluded = {str(item["id"]) for item in candidates.get("excluded", []) or []}
    for dataset in sorted(registered - set(board) - excluded):
        rows.append({"id": dataset, "layer": "registered", "domain": dataset.split(".")[0], "state": "registered", "gate": ""})
    for item in candidates.get("candidates", []) or []:
        rows.append(
            {
                "id": str(item["id"]),
                "layer": "candidate",
                "domain": str(item.get("domain", "")),
                "state": "candidate",
                "gate": str(item.get("gate", "")),
                "what": item.get("what", ""),
                "verify": item.get("verify", []),
            }
        )
    for item in candidates.get("excluded", []) or []:
        rows.append({"id": str(item["id"]), "layer": "excluded", "domain": "", "state": "excluded", "gate": "", "reason": item.get("reason", "")})
    return rows


def summarize(rows: list[BoardRow]) -> dict[str, int]:
    """Count datasets by state."""
    return dict(sorted(Counter(row.state for row in rows).items()))


def board_payload(rows: list[BoardRow], state: str | None = None) -> dict[str, Any]:
    """JSON-ready board, optionally filtered to one state."""
    shown = [row for row in rows if state is None or row.state == state]
    return {"summary": summarize(rows), "datasets": [asdict(row) for row in shown]}
