"""Unit tests for Phase 2 polymorphic provider catalog adapters."""

from __future__ import annotations

from opendiscourse_research.web import catalog_adapters, datasets
from opendiscourse_research.web.catalog_adapters import ProviderCatalogAdapter


def test_provider_catalog_adapter_covers_missing_federal_sites() -> None:
    adapter = ProviderCatalogAdapter()
    cards, warnings = adapter.list_cards(None)
    groups = {c.source_group for c in cards}

    assert warnings == []
    assert {"congress.gov", "govinfo", "cbo", "fbi.cde", "bea", "fred", "bls", "treasury"}.issubset(groups)
    assert len(cards) >= 250


def test_provider_catalog_filters_by_group_and_query() -> None:
    adapter = ProviderCatalogAdapter()
    fred_cards, _ = adapter.list_cards(None, catalog="fred", q="unemployment")
    assert any(c.id == "fred/UNRATE" for c in fred_cards)

    crime_cards, _ = adapter.list_cards(None, catalog="fbi.cde", q="nibrs")
    assert any(c.id == "fbi.cde/nibrs" for c in crime_cards)


def test_provider_catalog_detail_includes_treasury_columns() -> None:
    adapter = ProviderCatalogAdapter()
    cards, _ = adapter.list_cards(None, catalog="treasury")
    with_fields = next((c for c in cards if c.field_count > 0), None)
    assert with_fields is not None

    detail = adapter.get_detail(None, with_fields.id)
    assert detail is not None
    assert detail["kind"] == "provider_catalog"
    assert len(detail["fields"]) == with_fields.field_count


def test_catalog_admits_what_it_does_not_know() -> None:
    adapter = ProviderCatalogAdapter()
    detail = adapter.get_detail(None, "fred/UNRATE")
    assert "not recorded" in detail["licence"]
    assert "selection" in detail["status_label"]
    assert all(card.years == "" for card in adapter.list_cards(None, catalog="treasury")[0])


def test_manifests_are_read_again_only_after_a_change(tmp_path) -> None:
    import os

    manifest = tmp_path / "inventory" / "core_fred_series.yaml"
    manifest.parent.mkdir()
    manifest.write_text("series: [{series_id: A}]")
    first = catalog_adapters._load_records(tmp_path)
    assert catalog_adapters._load_records(tmp_path) is first
    manifest.write_text("series: [{series_id: A}, {series_id: B}]")
    os.utime(manifest, ns=(1, 1))
    assert len(catalog_adapters._load_records(tmp_path)) == len(first) + 1


def test_default_adapters_include_provider_catalog() -> None:
    browsed = datasets.browse_datasets(None, kind="provider_catalog", limit=20)
    assert browsed["total"] >= 250
    assert browsed["facets"]["kinds"]["provider_catalog"] == browsed["total"]
    assert browsed["warnings"] == []
