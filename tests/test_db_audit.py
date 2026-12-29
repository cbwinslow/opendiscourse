"""Unit tests for scripts/db_audit.py (no live database required)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "db_audit.py"
_SPEC = importlib.util.spec_from_file_location("db_audit", _SCRIPT_PATH)
assert _SPEC and _SPEC.loader
db_audit = importlib.util.module_from_spec(_SPEC)
sys.modules["db_audit"] = db_audit
_SPEC.loader.exec_module(db_audit)


def test_classify_numeric_code_columns_respects_allowlist() -> None:
    rows = [
        ("core", "voteview_member", "district_code", "integer"),
        ("fact", "cps_voting_person", "gestfips", "smallint"),
        ("fact", "epa_tri_record", "reporting_year", "smallint"),
        ("fact", "lodes_district_measure", "blocks", "integer"),
        ("core", "bill", "bill_number", "text"),
    ]
    flagged = db_audit.classify_numeric_code_columns(rows)
    names = [(r["schema"], r["table"], r["column"]) for r in flagged]
    assert ("core", "voteview_member", "district_code") in names
    assert ("fact", "cps_voting_person", "gestfips") in names
    assert ("fact", "epa_tri_record", "reporting_year") not in names
    assert ("fact", "lodes_district_measure", "blocks") not in names


def test_classify_text_date_columns_respects_allowlist() -> None:
    rows = [
        ("fact", "cbo_open_data_snapshot", "catalog_generated_at", "text"),
        ("fact", "fbi_crime_agency", "nibrs_start_date", "text"),
        ("fact", "fec_individual_item", "transaction_date_text", "text"),
        ("core", "bill", "title", "text"),
    ]
    flagged = db_audit.classify_text_date_columns(rows)
    names = [(r["schema"], r["table"], r["column"]) for r in flagged]
    assert ("fact", "cbo_open_data_snapshot", "catalog_generated_at") in names
    assert ("fact", "fbi_crime_agency", "nibrs_start_date") in names
    assert ("fact", "fec_individual_item", "transaction_date_text") not in names
    assert ("core", "bill", "title") not in names


def test_find_missing_preload_libraries() -> None:
    assert db_audit.find_missing_preload_libraries("timescaledb") == [
        "pg_stat_statements"
    ]
    assert (
        db_audit.find_missing_preload_libraries("timescaledb, pg_stat_statements") == []
    )
    assert db_audit.find_missing_preload_libraries("") == [
        "timescaledb",
        "pg_stat_statements",
    ]


def test_format_report_text_includes_key_sections() -> None:
    report = db_audit.AuditReport(
        database_size="749 GB",
        shared_preload_libraries=["timescaledb"],
        missing_preload_extensions=["pg_stat_statements"],
        installed_extensions=[{"name": "timescaledb", "version": "2.32.3"}],
        hypertables=[
            {
                "schema": "fact",
                "table": "acs_area_value",
                "num_chunks": 2856,
                "compression_enabled": True,
            }
        ],
        missing_pks_warehouse=[{"schema": "fact", "table": "decennial_value"}],
        missing_pks_treasury_count=186,
        unindexed_fk_count=293,
        varchar_or_char_column_count=0,
        artifact_status_counts={"loaded": 1549584, "downloaded": 30744},
        data_check_summary={"pass": 66, "fail": 7},
        top_slow_queries=[
            {
                "calls": 10,
                "total_ms": 420.5,
                "mean_ms": 42.1,
                "query": "SELECT * FROM core.bill",
            }
        ],
    )
    text = db_audit.format_report_text(report)
    assert "749 GB" in text
    assert "pg_stat_statements" in text
    assert "fact.acs_area_value" in text
    assert "fact.decennial_value" in text
    assert "Unindexed FKs (warehouse): 293" in text
    assert "Top slow queries (pg_stat_statements): 1" in text
    assert report.has_actionable_issues() is True
