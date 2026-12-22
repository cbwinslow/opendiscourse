"""House member votes of 1990-2002, joined by Voteview's member numbers and checked against the Clerk's totals."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import early_house_votes as early
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers import voteview_votes as provider
from opendiscourse_research.repositories.legislation import register_artifact

HEAD = "congress,chamber,rollnumber,icpsr,cast_code,prob\n"


def _file(*votes: tuple[int, int, int]) -> bytes:
    return (HEAD + "".join(f"106,House,{roll},{member},{code},99.0\n" for roll, member, code in votes)).encode()


def test_codes_become_positions_and_non_members_are_left_out() -> None:
    rows = early.parse(_file((1, 10, 1), (1, 11, 6), (1, 12, 3), (1, 13, 9), (1, 14, 7), (1, 15, 0)), 106)
    assert [(r[1], r[2], r[3]) for r in rows] == [
        ("10", "yes", "Yea"), ("11", "no", "Nay"), ("12", "not voting", "Announced Yea"), ("13", "not voting", "Not Voting"), ("14", "other", "Present"),
    ]
    with pytest.raises(ValueError, match="expected the 105th House"):
        early.parse(_file((1, 10, 1)), 105)
    with pytest.raises(ValueError, match="unknown cast_code 12"):
        early.parse(_file((1, 10, 12)), 106)


def test_later_congresses_are_refused() -> None:
    with pytest.raises(ValueError, match="the Clerk covers later ones"):
        provider.votes_url(108)


@pytest.fixture(scope="module")
def rolls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Two people Voteview links, one it does not, and two roll calls with the Clerk's totals."""
    with cloned_database():
        sync_inventory()
        checksum = hashlib.sha256(b"m").hexdigest()
        path = tmp_path_factory.mktemp("kept") / f"members.{checksum}.csv"
        path.write_bytes(b"m")
        reg = register_artifact("congress.voteview", "https://example.test/m", str(path), "members", checksum_sha256=checksum)
        artifact = reg["artifact_id"] if isinstance(reg, dict) else reg
        with connect() as conn:
            run = conn.execute("INSERT INTO ingest.run (dataset_id, mode, status) VALUES ('congress.voteview', 'backfill', 'succeeded') RETURNING run_id").fetchone()["run_id"]
            for icpsr, name in (("10", "ONE, Ann"), ("11", "TWO, Bea"), ("12", None)):
                person = conn.execute("INSERT INTO core.person (full_name) VALUES (%s) RETURNING person_id", (name,)).fetchone()["person_id"] if name else None
                conn.execute(
                    "INSERT INTO core.voteview_member (congress, chamber, icpsr, bioname, state_abbrev, party_code, person_id, record, source_artifact_id, run_id) "
                    "VALUES (106, 'house', %s, %s, 'OH', 100, %s, '{}', %s, %s)", (icpsr, name or "UNKNOWN", person, artifact, run))
            conn.execute(
                "INSERT INTO core.voteview_member (congress, chamber, icpsr, bioname, party_code, record, source_artifact_id, run_id) "
                "VALUES (106, 'president', '99', 'PRESIDENT', 100, '{}', %s, %s)", (artifact, run))
            conn.execute(
                "INSERT INTO core.voteview_member (congress, chamber, icpsr, bioname, bioguide, state_abbrev, party_code, record, source_artifact_id, run_id) "
                "VALUES (106, 'house', '9011', 'SWITCH, Cy', 'S998001', 'LA', 200, '{}', %s, %s)", (artifact, run))
            switched = conn.execute("INSERT INTO core.person (full_name) VALUES ('Cy') RETURNING person_id").fetchone()["person_id"]
            conn.execute("INSERT INTO core.person_identifier (person_id, namespace, external_id) VALUES (%s, 'bioguide', 'S998001')", (switched,))
            for number, yes, no in ((1, 1, 1), (2, 2, 0)):
                roll = conn.execute(
                    "INSERT INTO core.roll_call (jurisdiction, legislative_session, chamber, external_id, roll_number, roll_year, yea_total, nay_total) "
                    "VALUES ('us', '106', 'house', %s, %s, 2000, %s, %s) RETURNING roll_call_id", (f"early-{number}", number, yes, no)).fetchone()["roll_call_id"]
                conn.execute(
                    "INSERT INTO core.voteview_roll_call (congress, chamber, rollnumber, roll_call_id, record, source_artifact_id, run_id) "
                    "VALUES (106, 'house', %s, %s, '{}', %s, %s)", (number, roll, artifact, run))
            conn.commit()
        yield


@pytest.mark.db
@pytest.mark.usefixtures("rolls")
def test_votes_join_by_number_match_the_totals_and_reload_safely(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def load(content: bytes) -> dict[str, object]:
        monkeypatch.setattr(provider, "fetch", lambda congress: (content, "Tue, 22 Dec 2026 07:49:59 GMT"))
        connector = early.EarlyHouseVotesConnector(congress=106, retain_dir=tmp_path)
        run_connector(connector)
        return connector.result

    good = _file((1, 10, 1), (1, 11, 6), (2, 10, 1), (2, 11, 1), (2, 12, 9), (1, 99, 1), (1, 9011, 9))
    for _ in range(2):
        result = load(good)
        assert (result["member_votes"], result["roll_calls"], result["different_totals"]) == (5, 2, 0)
        assert result["votes_without_a_known_member"] == 1
    with connect() as conn:
        rows = conn.execute("SELECT position, position_raw, name_at_vote, party_at_vote FROM fact.member_vote ORDER BY position, name_at_vote").fetchall()
    assert len(rows) == 5 and rows[0] == {"position": "no", "position_raw": "Voteview: Nay", "name_at_vote": "TWO, Bea", "party_at_vote": "D"}
    with pytest.raises(RuntimeError, match="nothing was saved"):
        load(_file((1, 10, 6), (1, 11, 6), (2, 10, 1), (2, 11, 1)))
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.member_vote WHERE position = 'yes'").fetchone()["n"] == 3


@pytest.mark.db
@pytest.mark.usefixtures("rolls")
def test_a_member_missing_at_the_source_excuses_only_one_short_votes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def load(content: bytes) -> dict[str, object]:
        monkeypatch.setattr(provider, "fetch", lambda congress: (content, ""))
        connector = early.EarlyHouseVotesConnector(congress=106, retain_dir=tmp_path)
        run_connector(connector)
        return connector.result

    one_short = _file((1, 10, 1), (2, 10, 1), (2, 11, 1))
    with pytest.raises(RuntimeError, match="nothing was saved"):
        load(one_short)
    monkeypatch.setattr(early, "MISSING_MEMBERS", {106: "X000001"})
    result = load(one_short)
    assert (result["different_totals"], result["one_vote_short"], result["member_missing_at_source"]) == (1, 1, "X000001")
    with pytest.raises(RuntimeError, match="nothing was saved"):
        load(_file((1, 10, 6), (1, 11, 6), (2, 10, 1), (2, 11, 1)))
