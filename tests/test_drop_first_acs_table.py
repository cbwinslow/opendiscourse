"""The first ACS table is removed only when the area tables hold each of its tables."""

from __future__ import annotations

import pytest
from alembic import command
from db_cluster import cloned_database

from opendiscourse_research.censushealth import _fact_count
from opendiscourse_research.db import _alembic_config, connect

pytestmark = [pytest.mark.db, pytest.mark.integration]


def _exists() -> bool:
    with connect() as conn:
        return conn.execute("SELECT to_regclass('fact.acs_bulk_estimate') IS NOT NULL AS held").fetchone()["held"]


def _artifact(conn, key: str):
    return conn.execute(
        "INSERT INTO ingest.artifact (dataset_id, artifact_key, remote_url, local_path, status) "
        "VALUES ('census.acs_5_bulk', %s, 'https://example.test/x', %s, 'loaded') RETURNING artifact_id",
        (key, f"virtual://{key}"),
    ).fetchone()["artifact_id"]


def _area_table(conn, artifact, key: int, table: str) -> None:
    conn.execute(
        "INSERT INTO fact.acs_area_table (table_key, release_year, window_years, table_id, title, source_member, field_count, has_margins, area_count, source_artifact_id) "
        "VALUES (%s, 2024, 5, %s, 'Housing units', 'x.dat', 1, true, 1, %s)",
        (key, table, artifact),
    )


def test_the_table_goes_only_when_every_table_it_holds_is_in_the_area_tables() -> None:
    with cloned_database():
        assert not _exists()
        command.downgrade(_alembic_config(), "d2f7a4c9e518")
        assert _exists()
        with connect() as conn:
            conn.execute("INSERT INTO catalog.provider (provider_id, name) VALUES ('census', 'Census Bureau') ON CONFLICT DO NOTHING")
            conn.execute("INSERT INTO catalog.dataset (dataset_id, provider_id, title) VALUES ('census.acs_5_bulk', 'census', 'ACS') ON CONFLICT DO NOTHING")
            place = conn.execute("INSERT INTO core.geography (geography_type, geoid) VALUES ('state', '99') RETURNING geography_id").fetchone()["geography_id"]
            for table in ("B25001", "B25002"):
                conn.execute(
                    "INSERT INTO fact.acs_bulk_estimate (release_year, geography_id, table_id, field_id, measure, value, source_artifact_id, source_ordinal) "
                    "VALUES (2024, %s, %s, %s, 'estimate', 7, %s, 1)",
                    (place, table, f"{table}_E001", _artifact(conn, f"test-{table}")),
                )
            _area_table(conn, _artifact(conn, "test-release"), 202450001, "B25001")
        with pytest.raises(Exception, match="lack: 2024 B25002. Load them first with the code from before this change"):
            command.upgrade(_alembic_config(), "head")
        assert _exists()
        with connect() as conn:
            _area_table(conn, _artifact(conn, "test-release-2"), 202450002, "B25002")
        command.upgrade(_alembic_config(), "head")
        assert not _exists()

        plan = {"dataset": "census.acs_5_bulk", "artifacts": [{"kind": "detailed_table", "release_year": 2024, "table_id": t} for t in ("B25001", "B25003")]}
        assert _fact_count(plan, ["any"]) == 1
