"""Unit and DB tests for the OpenStates state promotion pipeline (Phase 3, Issues #101-#102)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.openstates_promote import (
    drop_older_openstates_months,
    jurisdiction_code_from_ocd,
    normalize_openstates_vote_option,
    parse_state_bill_identifier,
    promote_openstates_batch,
    promote_openstates_jurisdiction,
)
from opendiscourse_research.repositories.legislation import register_artifact

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("HB 123", ("hb", "123")),
        ("S.B. 45", ("sb", "45")),
        ("SCR 7A", ("scr", "7a")),
        ("WeirdLabel", ("other", "weirdlabel")),
    ],
)
def test_parse_state_bill_identifier(raw: str, expected: tuple[str, str]) -> None:
    assert parse_state_bill_identifier(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("yes", "yes"),
        ("Yea", "yes"),
        ("no", "no"),
        ("Nay", "no"),
        ("absent", "not voting"),
        ("not voting", "not voting"),
        ("excused", "not voting"),
        ("present", "other"),
    ],
)
def test_normalize_openstates_vote_option(raw: str, expected: str) -> None:
    assert normalize_openstates_vote_option(raw) == expected


def test_jurisdiction_code_from_ocd() -> None:
    assert jurisdiction_code_from_ocd("ocd-jurisdiction/country:us/state:de/government") == "de"
    assert jurisdiction_code_from_ocd("ocd-jurisdiction/country:us/territory:vi/government") == "vi"
    assert jurisdiction_code_from_ocd("ocd-jurisdiction/country:us/district:dc/government") == "dc"


def test_refuses_federal_jurisdiction() -> None:
    with pytest.raises(ValueError, match="official federal sources"):
        promote_openstates_jurisdiction("ocd-jurisdiction/country:us/government")


@pytest.fixture(scope="module")
def os_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_promote_openstates_jurisdiction_end_to_end_and_idempotent(os_db: None) -> None:
    jur_id = "ocd-jurisdiction/country:us/state:zz/government"
    sess_uuid = str(uuid4())
    schema = "test_openstates_fdw"
    register_artifact(
        "openstates.dump",
        "https://data.openstates.org/postgres/monthly/2026-07-public.pgdump",
        "virtual://openstates/2026-07-public.pgdump",
        "data-2026-07",
        status="downloaded",
        checksum_sha256="a" * 64,
        bytes_downloaded=1024,
    )
    with connect() as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        conn.execute(f"CREATE SCHEMA {schema}")
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_jurisdiction ("
            "id text, name text, url text, classification text, division_id text, "
            "extras jsonb, latest_bill_update timestamptz, latest_people_update timestamptz)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_legislativesession ("
            "id uuid, identifier text, name text, classification text, "
            "start_date text, end_date text, jurisdiction_id text, active boolean)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_organization ("
            "id text, name text, classification text, jurisdiction_id text, "
            "extras jsonb, links jsonb, sources jsonb, other_names jsonb)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_person ("
            "id text, name text, given_name text, family_name text, gender text, "
            "birth_date text, death_date text, image text, biography text, primary_party text, "
            "current_jurisdiction_id text, \"current_role\" jsonb, email text, extras jsonb)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_personidentifier ("
            "id uuid, identifier text, scheme text, person_id text)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_bill ("
            "id text, identifier text, title text, classification text[], subject text[], "
            "from_organization_id text, legislative_session_id uuid, first_action_date text, "
            "latest_action_date text, latest_action_description text, latest_passage_date text, "
            "citations jsonb, extras jsonb)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_voteevent ("
            "id text, identifier text, motion_text text, motion_classification text[], "
            "start_date text, result text, bill_id text, legislative_session_id uuid, "
            "organization_id text, \"order\" int, dedupe_key text, extras jsonb)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_personvote ("
            "id uuid, option text, voter_name text, note text, vote_event_id text, voter_id text)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_billaction ("
            "id uuid, description text, date text, classification text[], "
            "\"order\" int, bill_id text, organization_id text)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_billsponsorship ("
            "id uuid, name text, entity_type text, \"primary\" boolean, "
            "classification text, bill_id text, organization_id text, person_id text)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_division ("
            "id text, name text, country text, subtype1 text, subid1 text, "
            "subtype2 text, subid2 text, redirect_id text)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_post ("
            "id text, label text, role text, division_id text, organization_id text, "
            "maximum_memberships int, extras jsonb)"
        )
        conn.execute(
            f"CREATE TABLE {schema}.opencivicdata_billdocument ("
            "id uuid, bill_id text, note text, date text, classification text, extras jsonb)"
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_jurisdiction VALUES "
            "(%s, 'Test State', 'https://zz.gov', 'state', 'ocd-division/country:us/state:zz', "
            "'{}'::jsonb, now(), now())",
            (jur_id,),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_legislativesession VALUES "
            "(%s, '2025', '2025 Regular', 'primary', '2025-01-01', '2025-06-30', %s, true)",
            (sess_uuid, jur_id),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_organization VALUES "
            "('ocd-organization/zz-house', 'ZZ House', 'lower', %s, '{}'::jsonb, '[]'::jsonb, '[]'::jsonb, '[]'::jsonb)",
            (jur_id,),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_person VALUES "
            "('ocd-person/zz-1', 'Alice State', 'Alice', 'State', 'F', '1980-01-01', '', '', '', 'Democratic', %s, NULL, '', '{}'::jsonb)",
            (jur_id,),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_bill VALUES "
            "('ocd-bill/zz-hb-1', 'HB 1', 'Clean Water Act', ARRAY['bill'], ARRAY['Environment'], "
            "'ocd-organization/zz-house', %s, '2025-01-10', '2025-03-01', 'Signed by Governor', '2025-02-20', '[]'::jsonb, '{}'::jsonb)",
            (sess_uuid,),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_voteevent VALUES "
            "('ocd-vote/zz-v-1', 'roll-1', 'On Passage', ARRAY['passage'], '2025-02-20', 'pass', "
            "'ocd-bill/zz-hb-1', %s, 'ocd-organization/zz-house', 1, 'k1', '{}'::jsonb), "
            "('ocd-vote/zz-v-2', 'roll-1', 'On Amendment 1', ARRAY['amendment'], '2025-02-19', 'pass', "
            "'ocd-bill/zz-hb-1', %s, 'ocd-organization/zz-house', 2, 'k2', '{}'::jsonb)",
            (sess_uuid, sess_uuid),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_personvote VALUES "
            "(%s, 'yes', 'Alice State', '', 'ocd-vote/zz-v-1', 'ocd-person/zz-1'), "
            "(%s, 'no', 'Unlinked Name Only', '', 'ocd-vote/zz-v-1', NULL), "
            "(%s, 'yes', 'Alice State', '', 'ocd-vote/zz-v-2', 'ocd-person/zz-1')",
            (str(uuid4()), str(uuid4()), str(uuid4())),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_billaction VALUES "
            "(%s, 'Introduced in House', '2025-01-10', ARRAY['introduction'], 1, 'ocd-bill/zz-hb-1', 'ocd-organization/zz-house'), "
            "(%s, 'Signed by Governor', '2025-03-01', ARRAY['executive-signature'], 2, 'ocd-bill/zz-hb-1', 'ocd-organization/zz-house')",
            (str(uuid4()), str(uuid4())),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_billsponsorship VALUES "
            "(%s, 'Alice State', 'person', true, 'primary', 'ocd-bill/zz-hb-1', NULL, 'ocd-person/zz-1'), "
            "(%s, 'Unlinked Sponsor', 'person', false, 'cosponsor', 'ocd-bill/zz-hb-1', NULL, NULL), "
            "(%s, 'ZZ House Committee', 'organization', false, 'cosponsor', 'ocd-bill/zz-hb-1', 'ocd-organization/zz-house', NULL)",
            (str(uuid4()), str(uuid4()), str(uuid4())),
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_division VALUES "
            "('ocd-division/country:us/state:zz', 'Test State', 'us', 'state', 'zz', NULL, NULL, NULL), "
            "('ocd-division/country:us/state:zz/sldl:1', 'ZZ District 1', 'us', 'state', 'zz', 'sldl', '1', NULL)"
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_post VALUES "
            "('ocd-post/zz-house-1', '1', 'Representative', 'ocd-division/country:us/state:zz/sldl:1', "
            "'ocd-organization/zz-house', 1, '{}'::jsonb)"
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_billdocument VALUES "
            "(%s, 'ocd-bill/zz-hb-1', 'Fiscal Note', '2025-02-01', 'fiscal-note', '{}'::jsonb)",
            (str(uuid4()),),
        )
        conn.commit()

    first = promote_openstates_jurisdiction(
        jur_id, snapshot_key="data-2026-07", source_schema=schema, check_drift=False
    )
    assert first["sessions"] == 1
    assert first["organizations"] == 1
    assert first["divisions_upserted"] == 2
    assert first["posts_upserted"] == 1
    assert first["people_created"] == 1
    assert first["bills_upserted"] == 1
    assert first["bill_documents_upserted"] == 1
    assert first["bill_actions_upserted"] == 2
    assert first["bill_sponsorships_upserted"] == 3
    assert first["unresolved_person_sponsorships"] == 1
    assert first["organization_sponsorships"] == 1
    assert first["roll_calls_upserted"] == 2  # duplicate short 'roll-1' labels do NOT collapse
    assert first["member_votes_upserted"] == 2
    assert first["unresolved_person_votes"] == 1  # unlinked name-only voter is NOT guessed!

    # Second run is 100% idempotent.
    second = promote_openstates_jurisdiction(
        jur_id, snapshot_key="data-2026-07", source_schema=schema, check_drift=False
    )
    assert second["divisions_upserted"] == 0
    assert second["posts_upserted"] == 0
    assert second["people_created"] == 0
    assert second["bills_upserted"] == 0
    assert second["bill_documents_upserted"] == 0
    assert second["bill_actions_upserted"] == 0
    assert (second["bill_sponsorships_upserted"], second["bill_sponsorships_rekeyed"]) == (0, 0)
    assert second["roll_calls_upserted"] == 0
    assert second["member_votes_upserted"] == 0
    assert second["unresolved_person_votes"] == 1

    # A sponsor stored before the person was known is linked by the next reading of the same file, not stored a second time.
    with connect() as conn:
        conn.execute(
            "UPDATE core.bill_sponsorship s SET person_id = NULL, member_namespace = 'openstates_unlinked', member_external_id = s.metadata->>'openstates_id' "
            "FROM core.bill b WHERE b.bill_id = s.bill_id AND b.jurisdiction = 'zz' AND s.metadata->>'name' = 'Alice State'"
        )
        conn.commit()
    linked = promote_openstates_jurisdiction(
        jur_id, snapshot_key="data-2026-07", source_schema=schema, check_drift=False
    )
    assert (linked["bill_sponsorships_upserted"], linked["bill_sponsorships_rekeyed"]) == (1, 1)
    with connect() as conn:
        rows = conn.execute(
            "SELECT s.metadata->>'name' AS name, s.member_namespace AS ns, s.person_id IS NOT NULL AS linked FROM core.bill_sponsorship s "
            "JOIN core.bill b USING (bill_id) WHERE b.jurisdiction = 'zz' ORDER BY 1"
        ).fetchall()
    assert [(r["name"], r["ns"], r["linked"]) for r in rows] == [
        ("Alice State", "openstates", True), ("Unlinked Sponsor", "openstates_unlinked", False), ("ZZ House Committee", "openstates_org", False),
    ]

    # Batch mode with skip_existing=True skips already-promoted jurisdiction.
    batch = promote_openstates_batch(
        all_states=True,
        snapshot_key="data-2026-07",
        source_schema=schema,
        skip_existing=True,
        check_drift=False,
    )
    assert batch["promoted_count"] == 0
    assert jur_id in batch["skipped_jurisdictions"]

    # The next monthly file repeats the bill under new record numbers, corrects a wording, loses a sponsor and a paper, and lists the bill twice.
    register_artifact(
        "openstates.dump",
        "https://data.openstates.org/postgres/monthly/2026-12-public.pgdump",
        "virtual://openstates/2026-12-public.pgdump",
        "data-2026-12",
        status="downloaded",
        checksum_sha256="b" * 64,
        bytes_downloaded=1024,
    )
    with connect() as conn:
        for table in ("billaction", "billsponsorship", "billdocument"):
            conn.execute(f"UPDATE {schema}.opencivicdata_{table} SET id = gen_random_uuid()")
        conn.execute(f"UPDATE {schema}.opencivicdata_billaction SET description = 'Signed by Governor, page 12' WHERE \"order\" = 2")
        conn.execute(f"DELETE FROM {schema}.opencivicdata_billsponsorship WHERE name = 'Unlinked Sponsor'")
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_bill SELECT 'ocd-bill/zz-hb-1-again', 'H B1', title, classification, subject, from_organization_id, "
            f"legislative_session_id, first_action_date, latest_action_date, latest_action_description, latest_passage_date, citations, extras FROM {schema}.opencivicdata_bill"
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_billaction SELECT gen_random_uuid(), description, date, classification, \"order\", 'ocd-bill/zz-hb-1-again', organization_id FROM {schema}.opencivicdata_billaction"
        )
        conn.execute(
            f"INSERT INTO {schema}.opencivicdata_billsponsorship SELECT gen_random_uuid(), name, entity_type, \"primary\", classification, 'ocd-bill/zz-hb-1-again', organization_id, person_id FROM {schema}.opencivicdata_billsponsorship"
        )
        # A bill that the new file no longer has keeps the rows of the older one.
        conn.execute(
            "WITH gone AS (INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, ocd_id) VALUES ('zz', '2025', 'hb', '99', 'ocd-bill/zz-hb-99') RETURNING bill_id) "
            "INSERT INTO core.bill_action (bill_id, description, source_artifact_id, source_member, source_ordinal) "
            "SELECT bill_id, 'Introduced', (SELECT artifact_id FROM ingest.artifact WHERE artifact_key = 'data-2026-07' AND dataset_id = 'openstates.dump' ORDER BY artifact_version DESC LIMIT 1), 'opencivicdata_billaction', 1 FROM gone"
        )
        conn.commit()

    def held() -> tuple[list[str], list[str], int, int]:
        with connect() as conn:
            actions = conn.execute("SELECT a.description AS v FROM core.bill_action a JOIN core.bill b USING (bill_id) WHERE b.jurisdiction = 'zz' AND b.bill_number = '1' ORDER BY a.source_ordinal").fetchall()
            sponsors = conn.execute("SELECT s.metadata->>'name' AS v FROM core.bill_sponsorship s JOIN core.bill b USING (bill_id) WHERE b.jurisdiction = 'zz' ORDER BY 1").fetchall()
            papers = conn.execute("SELECT count(*) AS n FROM core.bill_document d JOIN core.bill b USING (bill_id) WHERE b.jurisdiction = 'zz'").fetchone()
            gone = conn.execute("SELECT count(*) AS n FROM core.bill_action a JOIN core.bill b USING (bill_id) WHERE b.jurisdiction = 'zz' AND b.bill_number = '99'").fetchone()
        return [row["v"] for row in actions], [row["v"] for row in sponsors], papers["n"], gone["n"]

    expected = (["Introduced in House", "Signed by Governor, page 12"], ["Alice State", "ZZ House Committee"], 1, 1)
    december = promote_openstates_jurisdiction(jur_id, snapshot_key="data-2026-12", source_schema=schema, check_drift=False)
    assert held() == expected
    assert (december["bill_actions_replaced"], december["bill_sponsorships_replaced"], december["bill_documents_replaced"]) == (2, 3, 1)
    assert december["listed_twice_by_publisher"] == 4
    again = promote_openstates_jurisdiction(jur_id, snapshot_key="data-2026-12", source_schema=schema, check_drift=False)
    assert held() == expected
    assert (again["bill_actions_upserted"], again["bill_actions_replaced"]) == (2, 0)  # listed twice: written anew

    # Without loading again: July's copy beside December's goes, and only when the bill holds all of December.
    copy_july = (
        "INSERT INTO core.bill_action (bill_id, description, source_artifact_id, source_member, source_ordinal) SELECT b.bill_id, 'July', a.source_artifact_id, 'x', 7 "
        "FROM core.bill b, core.bill_action a JOIN core.bill g USING (bill_id) WHERE b.jurisdiction = 'zz' AND b.bill_number = '1' AND g.jurisdiction = 'zz' AND g.bill_number = '99'"
    )
    with connect() as conn:
        conn.execute(copy_july)
        conn.commit()
    done = drop_older_openstates_months(snapshot_key="data-2026-12", source_schema=schema, jurisdictions=[jur_id])
    assert done["left_alone"] == {} and done["bill_actions_replaced"] == 1 and done["states"] == [jur_id]
    assert held() == expected
    with connect() as conn:
        conn.execute(copy_july)
        conn.execute("DELETE FROM core.bill_action WHERE description = 'Introduced in House'")
        conn.commit()
    kept = drop_older_openstates_months(snapshot_key="data-2026-12", source_schema=schema, jurisdictions=[jur_id])
    assert "2 of 2 bills" in kept["left_alone"][jur_id] and "July" in held()[0]
    promote_openstates_jurisdiction(jur_id, snapshot_key="data-2026-12", source_schema=schema, check_drift=False)
    assert held() == expected

    # The check agrees, and sees a second copy.
    sql_text = next(c["sql"] for c in yaml.safe_load((ROOT / "inventory/checks.yaml").read_text())["checks"] if c["id"] == "state-bill-actions-and-sponsors-held-once")
    with connect() as conn:
        assert [row for row in conn.execute(sql_text).fetchall() if "zz" in row["item"]] == []
        conn.execute(
            "INSERT INTO core.bill_action (bill_id, description, source_artifact_id, source_member, source_ordinal) SELECT b.bill_id, 'Introduced in House', a.source_artifact_id, 'x', 7 "
            "FROM core.bill b, core.bill_action a JOIN core.bill g USING (bill_id) WHERE b.jurisdiction = 'zz' AND b.bill_number = '1' AND g.jurisdiction = 'zz' AND g.bill_number = '99'"
        )
        assert [row["item"] for row in conn.execute(sql_text).fetchall() if "zz" in row["item"]] == ["core.bill_action, zz"]
        conn.rollback()

    # All states together end the same way.
    with connect() as conn:
        conn.execute(copy_july)
        conn.commit()
    whole = promote_openstates_batch(all_states=True, snapshot_key="data-2026-12", source_schema=schema, check_drift=False)
    assert whole["older_copies"]["bill_actions_replaced"] == 1
    assert held() == expected

    # A paper printed only under the bill's second listing stays, and a state without votes refuses an older file too.
    with connect() as conn:
        conn.execute(f"UPDATE {schema}.opencivicdata_billdocument SET bill_id = 'ocd-bill/zz-hb-1-again'")
        conn.commit()
    promote_openstates_jurisdiction(jur_id, snapshot_key="data-2026-12", source_schema=schema, check_drift=False)
    whole = drop_older_openstates_months(snapshot_key="data-2026-12", source_schema=schema, jurisdictions=[jur_id])
    assert (whole["left_alone"], whole["bill_documents_replaced"]) == ({}, 0)
    assert held() == expected
    with connect() as conn:
        conn.execute("DELETE FROM fact.member_vote WHERE roll_call_id IN (SELECT roll_call_id FROM core.roll_call WHERE jurisdiction = 'zz')")
        conn.execute("DELETE FROM core.roll_call WHERE jurisdiction = 'zz'")
        conn.commit()

    # An older file never takes the place of a newer one.
    with pytest.raises(ValueError, match="already holds the newer file data-2026-12"):
        promote_openstates_jurisdiction(jur_id, snapshot_key="data-2026-07", source_schema=schema, check_drift=False)
    assert held() == expected

    # A month without any sponsor is a real count of nothing, not a reason to look at an older one.
    with connect() as conn:
        conn.execute(f"DELETE FROM {schema}.opencivicdata_billsponsorship")
        conn.commit()
    promote_openstates_jurisdiction(jur_id, snapshot_key="data-2026-12", source_schema=schema, check_drift=False)
    with connect() as conn:
        assert [row for row in conn.execute(sql_text).fetchall() if "zz" in row["item"]] == []
        # A load from before the counts were noted says nothing either way.
        conn.execute("UPDATE ingest.run SET parameters = parameters - 'rows_counted' WHERE parameters->>'jurisdiction_id' = %s", (jur_id,))
        conn.execute("UPDATE ingest.run_target SET rows_parsed = 0, rows_inserted = 0 WHERE coverage_key = %s", (jur_id,))
        assert [row for row in conn.execute(sql_text).fetchall() if "zz" in row["item"]] == []
        conn.rollback()
