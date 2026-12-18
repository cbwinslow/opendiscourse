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


def test_universe_never_drops_a_registered_or_roadmap_dataset() -> None:
    from opendiscourse_research.dataset_board import build_universe

    ids = {row["id"] for row in build_universe()}
    roadmap = {r["id"] for r in yaml.safe_load((Path(__file__).resolve().parents[1] / "inventory/dataset-roadmap.yaml").read_text())["datasets"]}
    sources = yaml.safe_load((Path(__file__).resolve().parents[1] / "inventory/sources.yaml").read_text())
    registered = {d["id"] for p in sources["providers"] for d in p.get("datasets", []) or []}
    assert roadmap <= ids
    assert registered <= ids


def test_candidates_are_unverified_and_never_loaded() -> None:
    from opendiscourse_research.dataset_board import build_universe

    candidates = [row for row in build_universe() if row["layer"] == "candidate"]
    assert candidates
    assert all(row["verify"] for row in candidates)
    assert {row["id"] for row in build_universe() if row["layer"] == "excluded"} >= {"markets.prices"}


def test_universe_picks_up_a_new_candidate(tmp_path: Path) -> None:
    from opendiscourse_research.dataset_board import build_universe

    root = _tree(tmp_path)
    (root / "inventory" / "candidate-datasets.yaml").write_text(
        yaml.safe_dump({"candidates": [{"id": "x.new", "domain": "x", "verify": ["licence"]}]})
    )
    assert "x.new" in {row["id"] for row in build_universe(root)}
