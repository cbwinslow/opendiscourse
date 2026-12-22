"""A new database gets the federal bodies that members and votes attach to."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import seed_federal_organizations
from opendiscourse_research.db import connect
from opendiscourse_research.repositories.people import congress_chamber_organizations


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        yield


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_seeding_creates_the_chambers_once() -> None:
    seed_federal_organizations()
    with connect() as conn:
        first = congress_chamber_organizations(conn)
    assert seed_federal_organizations() == 4
    with connect() as conn:
        assert congress_chamber_organizations(conn) == first
        count = conn.execute(
            "SELECT count(*) AS n FROM core.organization_identifier WHERE namespace = 'ocd' "
            "AND external_id = 'ocd-organization/24af4233-d9b5-5933-91b2-51d29f721037'"
        ).fetchone()["n"]
    assert count == 1
