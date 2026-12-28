"""Offline unit tests for the CBO Open Data connector."""

from __future__ import annotations

from opendiscourse_research.ingestion.cbo_open_data import (
    parse_catalog_distributions,
    parse_float,
    parse_period_year,
)


def test_parse_catalog_distributions_filters_csv_only() -> None:
    catalog = {
        "datasets": [
            {
                "identifier": "spending_detail",
                "publication_id": "51142",
                "distribution": [
                    {
                        "format": "CSV",
                        "title": "spending_2026-02.csv",
                        "downloadURL": "data/budget/spending_detail/spending_2026-02.csv",
                        "vintage": "2026-02",
                    },
                    {
                        "format": "JSON",
                        "title": "schema.json",
                        "downloadURL": "data/budget/spending_detail/schema.json",
                        "vintage": "2026-02",
                    },
                ],
            }
        ]
    }
    dists = parse_catalog_distributions(catalog)
    assert len(dists) == 1
    assert dists[0].dataset_identifier == "spending_detail"
    assert dists[0].publication_id == "51142"
    assert dists[0].vintage == "2026-02"
    assert dists[0].download_url.endswith(
        "/data/budget/spending_detail/spending_2026-02.csv"
    )


def test_parse_period_year_handles_fy_and_quarters() -> None:
    assert parse_period_year("FY2026") == 2026
    assert parse_period_year("2025-Q3") == 2025
    assert parse_period_year("1962") == 1962
    assert parse_period_year("") is None
    assert parse_period_year("unknown") is None


def test_parse_float_handles_commas_and_missing_markers() -> None:
    assert parse_float("1,234.56") == 1234.56
    assert parse_float("-42.0") == -42.0
    assert parse_float("") is None
    assert parse_float("N/A") is None
    assert parse_float(".") is None
    assert parse_float(None) is None


def test_parse_period_year_handles_demographic_year_column() -> None:
    assert parse_period_year("2023") == 2023
    assert parse_period_year("2056") == 2056
