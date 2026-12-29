"""Unit tests for scripts/reconcile_artifacts.py (no live DB required)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "reconcile_artifacts.py"
_SPEC = importlib.util.spec_from_file_location("reconcile_artifacts", _SCRIPT_PATH)
assert _SPEC and _SPEC.loader
reconcile_artifacts = importlib.util.module_from_spec(_SPEC)
sys.modules["reconcile_artifacts"] = reconcile_artifacts
_SPEC.loader.exec_module(reconcile_artifacts)


def test_evaluate_rule_passes_when_verified() -> None:
    rule = reconcile_artifacts.ReconciliationRule(
        dataset_id="cbo.open_data",
        target_table="fact.cbo_open_data_observation",
        min_rows=900_000,
        required_passing_checks=("cbo-open-data-complete",),
    )
    ok, reason = reconcile_artifacts.evaluate_rule(
        rule,
        downloaded_count=83,
        target_rows=941_426,
        check_statuses={"cbo-open-data-complete": "pass"},
    )
    assert ok is True
    assert "verified" in reason


def test_evaluate_rule_skips_when_check_not_passing() -> None:
    rule = reconcile_artifacts.ReconciliationRule(
        dataset_id="epa.tri",
        target_table="fact.epa_tri_record",
        min_rows=500_000,
        required_passing_checks=("epa-tri-complete",),
    )
    ok, reason = reconcile_artifacts.evaluate_rule(
        rule,
        downloaded_count=1,
        target_rows=523_578,
        check_statuses={"epa-tri-complete": "fail"},
    )
    assert ok is False
    assert "epa-tri-complete=fail" in reason


def test_evaluate_rule_skips_when_rows_below_min() -> None:
    rule = reconcile_artifacts.ReconciliationRule(
        dataset_id="epa.sdwa",
        target_table="fact.epa_sdwa_violation",
        min_rows=15_000_000,
        required_passing_checks=("epa-sdwa-complete",),
    )
    ok, reason = reconcile_artifacts.evaluate_rule(
        rule,
        downloaded_count=10,
        target_rows=100,
        check_statuses={"epa-sdwa-complete": "pass"},
    )
    assert ok is False
    assert "below" in reason or "< required" in reason
