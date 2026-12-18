"""Curated district metrics over packed ACS facts (Story 10.5).

The registry (``inventory/district-metrics.yaml``) selects and combines ACS fields; raw
tables stay whole. This module validates the registry against the field catalog and
evaluates a metric with the Census margin-of-error rules. Values are descriptive only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REGISTRY_PATH = Path(__file__).resolve().parents[2] / "inventory" / "district-metrics.yaml"
KINDS = frozenset({"estimate", "sum", "proportion"})
UNITS = frozenset({"count", "dollars", "years", "percent"})
Fact = tuple["float | None", "float | None"]


def load_registry(path: Path = REGISTRY_PATH) -> dict[str, Any]:
    """Read the registry file."""
    return yaml.safe_load(path.read_text())


def validate_registry(registry: dict[str, Any], labels: dict[str, str] | None = None) -> list[str]:
    """Return every problem found; empty means valid. ``labels`` maps field id to catalog label."""
    problems: list[str] = []
    seen: set[str] = set()
    for metric in registry.get("metrics", []):
        mid = str(metric.get("id", "?"))
        if mid in seen:
            problems.append(f"{mid}: duplicate id")
        seen.add(mid)
        kind = metric.get("kind")
        num, den = metric.get("numerator") or [], metric.get("denominator") or []
        if kind not in KINDS:
            problems.append(f"{mid}: unknown kind {kind!r}")
        if metric.get("unit") not in UNITS:
            problems.append(f"{mid}: unknown unit {metric.get('unit')!r}")
        if not num:
            problems.append(f"{mid}: no numerator fields")
        if kind == "estimate" and (len(num) != 1 or den):
            problems.append(f"{mid}: an estimate metric is one field with no denominator")
        if kind == "sum" and den:
            problems.append(f"{mid}: a sum has no denominator")
        if kind == "proportion" and not den:
            problems.append(f"{mid}: a proportion needs a denominator")
        if set(num) & set(den):
            problems.append(f"{mid}: numerator and denominator share fields")
        for field in [*num, *den]:
            if not field.startswith(str(metric.get("table", "")) + "_E"):
                problems.append(f"{mid}: {field} is not an estimate field of table {metric.get('table')}")
        if labels is not None:
            for field, needle in (metric.get("labels") or {}).items():
                if field not in labels:
                    problems.append(f"{mid}: {field} is not in the field catalog")
                elif needle.lower() not in labels[field].lower():
                    problems.append(f"{mid}: {field} label {labels[field]!r} does not contain {needle!r}")
            for field in [*num, *den]:
                if field not in labels:
                    problems.append(f"{mid}: {field} is not in the field catalog")
    return problems


@dataclass(frozen=True)
class MetricValue:
    """One evaluated metric for one district."""

    metric_id: str
    value: float | None
    margin_of_error: float | None
    status: str
    cv: float | None


def _combine(fields: list[str], facts: dict[str, Fact]) -> tuple[float | None, float | None]:
    """Sum estimates; margin is the root of summed squares. None if any estimate is missing."""
    total = 0.0
    squares = 0.0
    margin_known = True
    for field in fields:
        est, moe = facts.get(field, (None, None))
        if est is None:
            return None, None
        total += est
        if moe is None:
            margin_known = False
        else:
            squares += moe * moe
    return total, (math.sqrt(squares) if margin_known else None)


def evaluate(metric: dict[str, Any], facts: dict[str, Fact], z: float = 1.645) -> MetricValue:
    """Evaluate one metric from ``{field_id: (estimate, margin_of_error)}``."""
    mid = str(metric["id"])
    num, num_moe = _combine(metric["numerator"], facts)
    if num is None:
        return MetricValue(mid, None, None, "missing", None)
    if metric["kind"] != "proportion":
        value, moe = num, num_moe
    else:
        den, den_moe = _combine(metric["denominator"], facts)
        if den is None:
            return MetricValue(mid, None, None, "missing", None)
        if den == 0:
            return MetricValue(mid, None, None, "zero_denominator", None)
        value = num / den
        moe = None
        if num_moe is not None and den_moe is not None:
            radicand = num_moe**2 - (value**2) * (den_moe**2)
            if radicand < 0:
                radicand = num_moe**2 + (value**2) * (den_moe**2)
            moe = math.sqrt(radicand) / den
    cv = None
    if moe is not None and value:
        cv = (moe / z) / abs(value)
    return MetricValue(mid, value, moe, "ok", cv)


def precision_band(cv: float | None, registry: dict[str, Any]) -> str:
    """Display band from the coefficient of variation (project convention)."""
    if cv is None:
        return "unknown"
    bands = registry["precision_bands"]
    if cv <= bands["high_max_cv"]:
        return "high"
    return "medium" if cv <= bands["medium_max_cv"] else "low"


BEGIN_MARK = "-- BEGIN GENERATED COMPONENTS"
END_MARK = "-- END GENERATED COMPONENTS"


def render_components_sql(registry: dict[str, Any]) -> str:
    """The ``values`` rows of the dbt metric model, generated from the registry."""
    rows = []
    for metric in registry["metrics"]:
        for role, key in (("num", "numerator"), ("den", "denominator")):
            for field in metric.get(key) or []:
                rows.append(
                    f"        ('{metric['id']}', '{metric['kind']}', '{metric['unit']}', '{role}', '{field}', '{metric['table']}')"
                )
    return ",\n".join(rows)


def generated_block(model_sql: str) -> str:
    """The text currently between the generation markers of a model file."""
    start = model_sql.index(BEGIN_MARK) + len(BEGIN_MARK)
    return model_sql[start : model_sql.index(END_MARK)].strip("\n")
