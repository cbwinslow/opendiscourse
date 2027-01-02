"""The tables that are empty on purpose say so in the database."""

from __future__ import annotations

import pytest
from alembic import command
from db_cluster import cloned_database

from opendiscourse_research.db import _alembic_config, connect

pytestmark = [pytest.mark.db, pytest.mark.integration]

TABLES = ("core.embedding", "core.housing_archive_release", "core.housing_microdata_projection",
          "core.instrument", "core.instrument_symbol", "fact.market_bar")


def _explained() -> list[bool]:
    with connect() as conn:
        rows = [conn.execute("SELECT obj_description(%s::regclass, 'pg_class') AS note", (table,)).fetchone()["note"] for table in TABLES]
    return [(note or "").startswith("Empty on purpose: ") for note in rows]


def test_empty_tables_say_what_they_wait_for_both_ways() -> None:
    with cloned_database():
        assert all(_explained())
        command.downgrade(_alembic_config(), "c3f9a6d1e284")
        assert not any(_explained())
        command.upgrade(_alembic_config(), "head")
        assert all(_explained())
