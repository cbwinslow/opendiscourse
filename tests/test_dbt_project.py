"""The dbt project stays parseable and internally consistent without a database.

Model tests that read data still require `research-db build-marts` against a loaded
database and the optional `marts` extra. These checks catch broken YAML, missing
documentation for a model, and dangling ref()/source() names in the fast lane.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1] / "dbt"
MODELS = ROOT / "models"
REF = re.compile(r"ref\(\s*['\"]([^'\"]+)['\"]\s*\)")
SOURCE = re.compile(r"source\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]\s*\)")


def _yaml(path: Path) -> dict:
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    assert isinstance(payload, dict), path
    return payload


def test_every_dbt_yaml_file_parses() -> None:
    files = sorted(ROOT.rglob("*.yml")) + sorted(ROOT.rglob("*.yaml"))
    assert files
    for path in files:
        _yaml(path)


def test_every_model_is_documented_once() -> None:
    documented: dict[str, str] = {}
    for path in sorted(MODELS.rglob("*.yml")):
        for model in _yaml(path).get("models", []) or []:
            name = model["name"]
            assert name not in documented, f"{name} documented in {documented[name]} and {path}"
            documented[name] = str(path)
    sql = {path.stem: path for path in sorted(MODELS.rglob("*.sql"))}
    assert set(documented) == set(sql), (
        f"undocumented: {sorted(set(sql) - set(documented))}; "
        f"missing SQL: {sorted(set(documented) - set(sql))}"
    )


def test_every_ref_and_source_resolves() -> None:
    models = {path.stem for path in MODELS.rglob("*.sql")}
    sources = {
        (source["name"], table["name"])
        for source in _yaml(MODELS / "staging" / "_sources.yml").get("sources", [])
        for table in source.get("tables", [])
    }
    for path in sorted(MODELS.rglob("*.sql")):
        text = path.read_text(encoding="utf-8")
        for name in REF.findall(text):
            assert name in models, f"{path}: ref({name!r}) has no model"
        for schema, table in SOURCE.findall(text):
            assert (schema, table) in sources, f"{path}: source({schema!r}, {table!r}) is not declared"
