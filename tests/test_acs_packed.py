"""Packed ACS district facts: pure parsing rules and the database contract (Story 10.4)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import acs_packed as packed
from opendiscourse_research.repositories.legislation import register_artifact

HEADER = "GEO_ID|B99001_E001|B99001_M001|B99001_E002|B99001_M002"
BLOCK_HEADER = "GEO_ID|B99001_E001|B99001_E002|B99001_M001|B99001_M002"


def test_sentinels_and_symbols_become_null() -> None:
    assert packed.clean_value("-555555555") is None
    assert packed.clean_value("-666666666") is None
    assert packed.clean_value("-222222222") is None
    assert packed.clean_value("") is None
    assert packed.clean_value("(X)") is None
    assert packed.clean_value("-5") == -5.0  # a real negative value is kept
    assert packed.clean_value("1234.5") == 1234.5


def test_header_pairs_interleaved_columns_by_position() -> None:
    assert packed.parse_header(HEADER) == [("B99001_E001", 1, 2), ("B99001_E002", 3, 4)]


def test_header_pairs_block_layout_by_position() -> None:
    assert packed.parse_header(BLOCK_HEADER) == [("B99001_E001", 1, 3), ("B99001_E002", 2, 4)]


@pytest.mark.parametrize(
    "header",
    ["GEO_ID|B99001_E001", "GEO_ID|B99001_E001|B99001_M002", "NAME|B99001_E001|B99001_M001",
     "GEO_ID|B99001_E001|B99001_M001|X_Z001", "GEO_ID|B99001_E001|B99001_E001|B99001_M001"],
)
def test_bad_headers_are_rejected(header: str) -> None:
    with pytest.raises(packed.PackError):
        packed.parse_header(header)


def test_pack_line_follows_header_positions_not_assumed_blocks() -> None:
    columns = [(c[1], c[2]) for c in packed.parse_header(HEADER)]
    geoid, est, moe = packed.pack_line("5001900US0101|10|1|20|2\n", columns)
    assert (geoid, est, moe) == ("0101", [10.0, 20.0], [1.0, 2.0])


def test_pack_line_reorders_to_catalog_and_nulls_suppressed() -> None:
    layout = packed.parse_header(HEADER)
    columns = packed._catalog_columns(layout, ["B99001_E002", "B99001_E001"])
    geoid, est, moe = packed.pack_line("5001900US0101|10|-222222222|-555555555|3\n", columns)
    assert geoid == "0101" and est == [None, 10.0] and moe == [3.0, None]


def test_pack_line_wrong_width_is_rejected() -> None:
    with pytest.raises(packed.PackError):
        packed.pack_line("5001900US0101|1|2|3\n", [(1, 2), (3, 4)])


def test_field_order_hash_depends_on_order() -> None:
    assert packed.field_order_sha256(["a", "b"]) != packed.field_order_sha256(["b", "a"])


pytestmark_db = pytest.mark.db
TABLE = "B99001"


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


def _seed(tmp_path: Path, rows: list[str], header: str = HEADER, vintage: int = 2024) -> None:
    data = (header + "\n" + "".join(rows)).encode()
    path = tmp_path / "acsdt5y2024-b99001.dat"
    path.write_bytes(data)
    register_artifact(
        packed.DATASET_ID, "https://example.invalid/b99001.dat", str(path), "acs5-2024-b99001",
        bytes_downloaded=len(data), content_type="text/plain",
    )
    with connect() as conn:
        geo = conn.execute(
            "INSERT INTO core.geography (geography_type, geoid) VALUES ('congressional_district', '9901') "
            "ON CONFLICT DO NOTHING RETURNING geography_id"
        ).fetchone()
        if geo is None:
            geo = conn.execute("SELECT geography_id FROM core.geography WHERE geoid='9901' AND geography_type='congressional_district'").fetchone()
        art = conn.execute("SELECT artifact_id FROM ingest.artifact WHERE artifact_key='acs5-2024-b99001' LIMIT 1").fetchone()
        conn.execute(
            "INSERT INTO core.geography_boundary (geography_id, boundary_vintage, geom, source_artifact_id) "
            "VALUES (%s, %s, ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 0))', 4326), %s)",
            (geo["geography_id"], vintage, art["artifact_id"]),
        )
        for fid in ("B99001_E001", "B99001_E002", "B99001_M001", "B99001_M002"):
            conn.execute(
                "INSERT INTO catalog.dataset_field (dataset_id, field_id, valid_from, metadata) "
                "VALUES (%s, %s, '2024-01-01', %s::jsonb) ON CONFLICT DO NOTHING",
                (packed.DATASET_ID, fid, '{"table_id": "B99001"}'),
            )
        conn.commit()


@pytest.fixture(autouse=True)
def _clean(request: pytest.FixtureRequest) -> Iterator[None]:
    """Clean database rows after db tests only; the pure parsing tests need no database."""
    if request.node.get_closest_marker("db") is None:
        yield
        return
    request.getfixturevalue("database")
    yield
    with connect() as conn:
        conn.execute("DELETE FROM fact.acs_table_row WHERE table_id = %s", (TABLE,))
        conn.execute("DELETE FROM core.geography_boundary WHERE geography_id IN (SELECT geography_id FROM core.geography WHERE geoid='9901')")
        conn.execute("DELETE FROM core.geography WHERE geoid='9901'")
        conn.execute("DELETE FROM catalog.dataset_field WHERE field_id LIKE 'B99001_%'")
        conn.execute("DELETE FROM ingest.artifact WHERE artifact_key = 'acs5-2024-b99001'")
        conn.commit()


@pytest.mark.db
def test_loads_districts_only_with_provenance_and_is_idempotent(tmp_path: Path) -> None:
    _seed(tmp_path, ["5001900US9901|10|1|20|2\n", "0400000US01|99|9|99|9\n"])
    first = packed.load_acs_packed(tables=[TABLE])
    assert (first["parsed"], first["inserted"], first["failed"]) == (1, 1, {})
    again = packed.load_acs_packed(tables=[TABLE])
    assert (again["inserted"], again["existing"]) == (0, 1)
    with connect() as conn:
        row = conn.execute(
            "SELECT estimates, margins_of_error, period_start, period_end, boundary_id, source_ordinal, field_order_sha256 "
            "FROM fact.acs_table_row WHERE table_id = %s", (TABLE,)
        ).fetchone()
        view = conn.execute(
            "SELECT estimate_field_id, estimate, margin_of_error FROM fact.acs_table_row_field WHERE table_id=%s ORDER BY field_ordinal", (TABLE,)
        ).fetchall()
    assert row["estimates"] == [10.0, 20.0] and row["margins_of_error"] == [1.0, 2.0]
    assert str(row["period_start"]) == "2020-01-01" and str(row["period_end"]) == "2024-12-31"
    assert row["boundary_id"] is not None and row["source_ordinal"] == 2
    assert row["field_order_sha256"] == packed.field_order_sha256(["B99001_E001", "B99001_E002"])
    assert [(v["estimate_field_id"], v["estimate"]) for v in view] == [("B99001_E001", 10.0), ("B99001_E002", 20.0)]


@pytest.mark.db
def test_district_without_boundary_fails_the_table(tmp_path: Path) -> None:
    _seed(tmp_path, ["5001900US9901|10|1|20|2\n", "5001900US9902|1|3|2|4\n"])
    result = packed.load_acs_packed(tables=[TABLE])
    assert TABLE in result["failed"] and result["inserted"] == 0
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.acs_table_row WHERE table_id=%s", (TABLE,)).fetchone()["n"] == 0


@pytest.mark.db
def test_wrong_boundary_vintage_is_not_used(tmp_path: Path) -> None:
    _seed(tmp_path, ["5001900US9901|10|1|20|2\n"], vintage=2023)
    with pytest.raises(packed.PackError):
        packed.load_acs_packed(tables=[TABLE])


@pytest.mark.db
def test_suppressed_cells_are_null_not_numbers(tmp_path: Path) -> None:
    _seed(tmp_path, ["5001900US9901|-555555555|-222222222|20|2\n"])
    packed.load_acs_packed(tables=[TABLE])
    with connect() as conn:
        row = conn.execute("SELECT estimates, margins_of_error FROM fact.acs_table_row WHERE table_id=%s", (TABLE,)).fetchone()
    assert row["estimates"] == [None, 20.0] and row["margins_of_error"] == [None, 2.0]
