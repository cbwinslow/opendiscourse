"""Unit tests for the OpenStates FDW field-disposition & drift gate (Story #100, CAP-2)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from sqlmodel import SQLModel

import opendiscourse_research.models.core  # noqa: F401  (declares the tables)
import opendiscourse_research.models.openstates  # noqa: F401
from opendiscourse_research.ingestion.openstates_audit import (
    DEFAULT_INVENTORY_PATH,
    compare_fdw_columns,
    load_openstates_field_inventory,
    load_unlinked_tables,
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


def test_every_table_of_the_copy_is_named_once(tmp_path: Path) -> None:
    waiting, empty = load_unlinked_tables()
    assert (len(waiting), len(empty)) == (25, 46), "with the 13 linked ones, the 84 tables of the copy of 2026-12"
    twice = tmp_path / "fields.yaml"
    twice.write_text("tables: {a: []}\nempty_tables: [a]\n")
    with pytest.raises(ValueError, match="a more than once"):
        load_unlinked_tables(twice)


def test_the_places_named_for_stored_fields_exist() -> None:
    """17 of them did not, and nobody noticed that the fields were not stored."""
    listed = yaml.safe_load(DEFAULT_INVENTORY_PATH.read_text())
    for table, entries in (listed["tables"] | listed["kept_tables"]).items():
        for entry in entries:
            if entry["status"] == "not_stored":
                assert "where" not in entry
                continue
            places = re.findall(r"\b((?:core|fact)\.\w+)(?:\.(\w+))?", entry["where"])
            assert places, f"{table}.{entry['column']} names no place"
            for name, column in places:
                assert name in SQLModel.metadata.tables, f"{table}.{entry['column']}: there is no {name}"
                assert not column or column in SQLModel.metadata.tables[name].c, f"{table}.{entry['column']}: there is no {name}.{column}"
