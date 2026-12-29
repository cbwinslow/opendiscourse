"""CI guard ensuring inventory/sources.yaml has no duplicate provider or dataset IDs."""

from __future__ import annotations

import collections
from pathlib import Path

import yaml

SOURCES_YAML = Path(__file__).resolve().parent.parent / "inventory" / "sources.yaml"


def test_sources_yaml_has_unique_provider_and_dataset_ids() -> None:
    data = yaml.safe_load(SOURCES_YAML.read_text(encoding="utf-8"))
    providers = data.get("providers") or []
    provider_ids = [p["id"] for p in providers if isinstance(p, dict) and "id" in p]
    dup_providers = [k for k, v in collections.Counter(provider_ids).items() if v > 1]
    assert not dup_providers, f"Duplicate provider IDs in inventory/sources.yaml: {dup_providers}"

    dataset_ids = [
        ds["id"]
        for p in providers
        if isinstance(p, dict)
        for ds in (p.get("datasets") or [])
        if isinstance(ds, dict) and "id" in ds
    ]
    dup_datasets = [k for k, v in collections.Counter(dataset_ids).items() if v > 1]
    assert not dup_datasets, f"Duplicate dataset IDs in inventory/sources.yaml: {dup_datasets}"
