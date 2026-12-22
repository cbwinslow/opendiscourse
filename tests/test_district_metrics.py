"""Registry validity and margin-of-error rules for district metrics (Story 10.5)."""

from __future__ import annotations

import math

import pytest

from opendiscourse_research.district_metrics import (
    evaluate,
    load_registry,
    precision_band,
    validate_registry,
)

REG = load_registry()
BY_ID = {m["id"]: m for m in REG["metrics"]}


def test_registry_is_structurally_valid() -> None:
    assert validate_registry(REG) == []
    assert REG["period"]["release_year"] == 2024


def test_registry_rejects_bad_definitions() -> None:
    bad = {"metrics": [
        {"id": "a", "kind": "proportion", "unit": "percent", "table": "B1", "numerator": ["B1_E001"]},
        {"id": "a", "kind": "estimate", "unit": "count", "table": "B1", "numerator": ["B1_E001", "B1_E002"]},
        {"id": "c", "kind": "sum", "unit": "count", "table": "B1", "numerator": ["B1_E001"], "denominator": ["B1_E001"]},
        {"id": "d", "kind": "estimate", "unit": "bogus", "table": "B1", "numerator": ["B2_E001"]},
    ]}
    problems = " | ".join(validate_registry(bad))
    for needle in ("needs a denominator", "duplicate id", "one field", "no denominator", "share fields", "unknown unit", "not an estimate field"):
        assert needle in problems


def test_label_drift_is_caught() -> None:
    labels = {"B17001_E002": "Something else", "B17001_E001": "Total:"}
    problems = validate_registry({"metrics": [BY_ID["poverty_rate"]]}, labels)
    assert any("does not contain" in p for p in problems)
    assert validate_registry({"metrics": [BY_ID["poverty_rate"]]}, {"B17001_E002": "Income below poverty level:", "B17001_E001": "Total:"}) == []


def test_proportion_margin_uses_census_formula() -> None:
    facts = {"B17001_E002": (100.0, 20.0), "B17001_E001": (1000.0, 50.0)}
    got = evaluate(BY_ID["poverty_rate"], facts)
    p = 0.1
    assert got.value == pytest.approx(p)
    assert got.margin_of_error == pytest.approx(math.sqrt(20**2 - p**2 * 50**2) / 1000)


def test_negative_radicand_falls_back_to_ratio_formula() -> None:
    facts = {"B17001_E002": (900.0, 10.0), "B17001_E001": (1000.0, 500.0)}
    got = evaluate(BY_ID["poverty_rate"], facts)
    assert got.margin_of_error == pytest.approx(math.sqrt(10**2 + 0.9**2 * 500**2) / 1000)


def test_sum_margin_is_root_sum_of_squares() -> None:
    fields = BY_ID["population_65_plus"]["numerator"]
    facts = {f: (10.0, 3.0) for f in fields}
    got = evaluate(BY_ID["population_65_plus"], facts)
    assert got.value == 120.0 and got.margin_of_error == pytest.approx(math.sqrt(12 * 9))


def test_missing_component_gives_null_not_zero() -> None:
    facts = {"B17001_E002": (None, None), "B17001_E001": (1000.0, 50.0)}
    got = evaluate(BY_ID["poverty_rate"], facts)
    assert (got.value, got.status) == (None, "missing")


def test_zero_denominator_is_flagged() -> None:
    facts = {"B17001_E002": (0.0, 0.0), "B17001_E001": (0.0, 0.0)}
    assert evaluate(BY_ID["poverty_rate"], facts).status == "zero_denominator"


def test_null_margin_keeps_value() -> None:
    got = evaluate(BY_ID["median_age"], {"B01002_E001": (38.2, None)})
    assert got.value == 38.2 and got.margin_of_error is None and got.cv is None


def test_precision_bands() -> None:
    assert precision_band(0.05, REG) == "high"
    assert precision_band(0.2, REG) == "medium"
    assert precision_band(0.5, REG) == "low"
    assert precision_band(None, REG) == "unknown"


def test_dbt_model_components_match_the_registry() -> None:
    from pathlib import Path

    from opendiscourse_research.district_metrics import generated_block, render_components_sql

    model = (Path(__file__).resolve().parents[1] / "dbt/models/marts/mart_district_metric_history.sql").read_text()
    block = "\n".join(line for line in generated_block(model).splitlines() if not line.strip().startswith("--"))
    assert block.strip() == render_components_sql(REG).strip(), "regenerate the model's component rows from the registry"
