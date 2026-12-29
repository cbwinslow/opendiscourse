"""Database contract for the indexes that voting and place lookups need."""

from __future__ import annotations

import pytest
from alembic import command
from db_cluster import cloned_database

from opendiscourse_research.db import _alembic_config, connect

pytestmark = [pytest.mark.db, pytest.mark.integration]

INDEXES = ("fact.member_vote_person_idx", "core.roll_call_bill_idx")


def _definitions() -> dict[str, tuple[bool, str]]:
    found = {}
    with connect() as conn:
        for name in INDEXES:
            row = conn.execute(
                "SELECT i.indisvalid AS valid, pg_get_indexdef(i.indexrelid) AS ddl "
                "FROM pg_index i WHERE i.indexrelid = to_regclass(%s)",
                (name,),
            ).fetchone()
            if row is not None:
                found[name] = (row["valid"], row["ddl"])
    return found


def test_both_indexes_exist_after_migrating_and_survive_a_downgrade_and_upgrade() -> None:
    with cloned_database():
        built = _definitions()
        assert set(built) == set(INDEXES) and all(valid for valid, _ in built.values())
        assert '(person_id, roll_call_id) INCLUDE ("position")' in built["fact.member_vote_person_idx"][1]
        assert "(bill_id)" in built["core.roll_call_bill_idx"][1]

        command.downgrade(_alembic_config(), "a1d4c8e6f372")
        assert _definitions() == {}
        command.upgrade(_alembic_config(), "head")
        assert _definitions() == built


PLACES = ("core.bill_document_document_idx", "fact.lodes_district_measure_geography_idx", "fact.lodes_district_flow_home_idx",
          "fact.lodes_district_flow_work_idx", "fact.business_pattern_geography_idx")


def _present(*names: str) -> list[bool]:
    with connect() as conn:
        return [bool(conn.execute("SELECT 1 FROM pg_index WHERE indexrelid = to_regclass(%s) AND indisvalid", (name,)).fetchone()) for name in names]


def test_place_indexes_replace_the_doubled_one_both_ways() -> None:
    with cloned_database():
        for _ in range(2):
            assert _present(*PLACES) == [True] * 5 and _present("core.roll_call_bill_id_idx") == [False]
            command.downgrade(_alembic_config(), "b7c4e9d2a618")
            assert _present(*PLACES) == [False] * 5 and _present("core.roll_call_bill_id_idx") == [True]
            command.upgrade(_alembic_config(), "head")


def test_an_interrupted_build_is_repaired() -> None:
    with cloned_database():
        command.downgrade(_alembic_config(), "b7c4e9d2a618")
        with connect() as conn:
            conn.execute("CREATE INDEX business_pattern_geography_idx ON fact.business_pattern (geography_id)")
            conn.execute("UPDATE pg_index SET indisvalid = false WHERE indexrelid = 'fact.business_pattern_geography_idx'::regclass")
            conn.commit()
        command.upgrade(_alembic_config(), "head")
        assert _present("fact.business_pattern_geography_idx") == [True]


def test_the_area_number_index_is_repaired_and_a_database_at_the_kept_merge_revision_upgrades() -> None:
    """The live warehouse recorded d4a9e1b7c302 before the repository had it, and its index build can be interrupted."""
    index = "fact.acs_area_level_area_no_idx"
    with cloned_database():
        assert _present(index) == [True]
        command.downgrade(_alembic_config(), "d4a9e1b7c302")
        assert _present(index) == [False]
        with connect() as conn:
            conn.execute("CREATE INDEX acs_area_level_area_no_idx ON fact.acs_area (release_year, window_years, sumlevel, component, area_no)")
            conn.execute("UPDATE pg_index SET indisvalid = false WHERE indexrelid = to_regclass(%s)", (index,))
            conn.commit()
        command.upgrade(_alembic_config(), "head")
        assert _present(index) == [True]


def test_the_index_of_sponsored_bills_is_repaired_and_answers_the_list_alone() -> None:
    index = "core.bill_sponsorship_sponsor_idx"
    with cloned_database():
        assert _present(index) == [True]
        command.downgrade(_alembic_config(), "a7d2e9c4b1f6")
        assert _present(index) == [False]
        with connect() as conn:
            conn.execute("CREATE INDEX bill_sponsorship_sponsor_idx ON core.bill_sponsorship (person_id, bill_id) WHERE role = 'sponsor'")
            conn.execute("UPDATE pg_index SET indisvalid = false WHERE indexrelid = to_regclass(%s)", (index,))
            conn.commit()
        command.upgrade(_alembic_config(), "head")
        assert _present(index) == [True]
        with connect() as conn:
            conn.execute("SET enable_seqscan = off")
            conn.execute("SET enable_bitmapscan = off")
            plan = conn.execute("EXPLAIN SELECT bill_id FROM core.bill_sponsorship WHERE person_id = gen_random_uuid() AND role = 'sponsor'").fetchall()
        assert "Index Only Scan using bill_sponsorship_sponsor_idx" in " ".join(row["QUERY PLAN"] for row in plan)
