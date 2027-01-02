"""Unit tests for Phase 2 polymorphic provider catalog adapters."""

from __future__ import annotations

from opendiscourse_research.web import datasets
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


def test_default_adapters_include_provider_catalog() -> None:
    browsed = datasets.browse_datasets(None, kind="provider_catalog", limit=20)
    assert browsed["total"] >= 250
    assert browsed["facets"]["kinds"]["provider_catalog"] == browsed["total"]
    assert browsed["warnings"] == []
