"""Unit tests for the OpenStates FDW field-disposition & drift gate (Story #100, CAP-2)."""

from __future__ import annotations

from opendiscourse_research.ingestion.openstates_audit import (
    compare_fdw_columns,
    load_openstates_field_inventory,
)


def test_checked_in_openstates_field_inventory_is_valid_and_complete() -> None:
    inventory = load_openstates_field_inventory()
    assert len(inventory) == 13
    assert sum(len(cols) for cols in inventory.values()) == 133


def test_drift_gate_fails_closed_on_unmapped_column_or_table() -> None:
    inventory = {"opencivicdata_bill": {"id", "title"}}
    clean = compare_fdw_columns({"opencivicdata_bill": {"id", "title"}}, inventory)
    assert clean["passed"] is True

    extra_col = compare_fdw_columns(
        {"opencivicdata_bill": {"id", "title", "new_field"}}, inventory
    )
    assert extra_col["passed"] is False
    assert extra_col["unmapped_columns"] == ["opencivicdata_bill.new_field"]

    extra_tbl = compare_fdw_columns(
        {"opencivicdata_bill": {"id", "title"}, "opencivicdata_event": {"id"}}, inventory
    )
    assert extra_tbl["passed"] is False
    assert extra_tbl["unmapped_tables"] == ["opencivicdata_event"]
