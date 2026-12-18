"""Tests for the dataset board (inventory-only, no database)."""

from __future__ import annotations

from pathlib import Path

import yaml

from opendiscourse_research.dataset_board import board_payload, build_board, classify


def _tree(tmp_path: Path) -> Path:
    inv = tmp_path / "inventory"
    (inv / "contracts").mkdir(parents=True)
    (inv / "dataset-roadmap.yaml").write_text(
        yaml.safe_dump(
            {
                "datasets": [
                    {"id": "a.done", "status": "loaded", "gate": "slice_proven", "priority": "P0", "stage": 1},
                    {"id": "b.ready", "status": "planned", "gate": "slice_proven", "priority": "P0", "stage": 2},
                    {"id": "c.nosrc", "status": "planned", "gate": "slice_proven", "priority": "P1", "stage": 1},
                    {"id": "d.nocontract", "status": "planned", "gate": "slice_proven", "priority": "P1", "stage": 2},
                    {"id": "e.gated", "status": "planned", "gate": "person_join", "priority": "P1", "stage": 3},
                ]
            }
        )
    )
    (inv / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "providers": [
                    {"datasets": [{"id": "b.ready"}, {"id": "d.nocontract"}, {"id": "e.gated"}]}
                ]
            }
        )
    )
    (inv / "contracts" / "c.yaml").write_text(
        yaml.safe_dump(
            {
                "contracts": [
                    {"dataset": "b.ready", "approval": "approved", "enabled": True},
                    {"dataset": "e.gated", "approval": "approved", "enabled": True},
                    {"dataset": "d.nocontract", "approval": "draft", "enabled": True},
                ]
            }
        )
    )
    return tmp_path


def test_states_cover_every_blocker(tmp_path: Path) -> None:
    rows = {row.dataset: row.state for row in build_board(_tree(tmp_path))}
    assert rows == {
        "a.done": "done",
        "b.ready": "ready",
        "c.nosrc": "needs_source",
        "d.nocontract": "needs_contract",
        "e.gated": "gated",
    }


def test_payload_filters_and_summarizes(tmp_path: Path) -> None:
    payload = board_payload(build_board(_tree(tmp_path)), state="ready")
    assert [row["dataset"] for row in payload["datasets"]] == ["b.ready"]
    assert payload["summary"]["done"] == 1


def test_disabled_contract_does_not_count(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    (root / "inventory" / "contracts" / "c.yaml").write_text(
        yaml.safe_dump({"contracts": [{"dataset": "b.ready", "approval": "approved", "enabled": False}]})
    )
    rows = {row.dataset: row.state for row in build_board(root)}
    assert rows["b.ready"] == "needs_contract"


def test_partial_is_not_reported_as_done() -> None:
    assert classify("partial", "slice_proven", True, "approved")[0] == "partial"


def test_real_inventory_loads() -> None:
    rows = build_board()
    assert len(rows) >= 60
    assert all(row.next_step for row in rows)
