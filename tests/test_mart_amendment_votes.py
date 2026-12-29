"""A vote on an amendment is found by the roll call its record names, in a field or in the action's text."""

import re
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect

MODEL = Path("dbt/models/marts/mart_amendment_votes.sql")


@pytest.mark.db
def test_a_roll_call_named_only_in_the_text_is_used_when_the_tally_agrees() -> None:
    text = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", MODEL.read_text())
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        for chamber, roll, yeas, nays in (("house", 498, 226, 191), ("house", 499, 200, 210), ("house", 500, 300, 100), ("senate", 13, 57, 41)):
            conn.execute("INSERT INTO core.roll_call (jurisdiction, legislative_session, chamber, external_id, congress_session, roll_year, roll_number, yea_total, nay_total) "
                         "VALUES ('us', '115', %s, %s, '1st', 2017, %s, %s, %s)", (chamber, f"{chamber}-{roll}", roll, yeas, nays))
        for number, kind, action, roll in (
            ("1", "HAMDT", "Agreed to by recorded vote: 226 - 191 (Roll no. 498).", None),
            ("2", "HAMDT", "Failed by recorded vote: 999 - 1 (Roll No. 499).", None),  # another tally: not trusted
            ("3", "HAMDT", "Agreed to by recorded vote: 300 - 100 (Roll no. 500).", 500),
            ("4", "SAMDT", "Not agreed to in Senate by Yea-Nay Vote. 57 - 41. Record Vote Number: 13.", None),
            ("5", "SAMDT", "Motion to reconsider the vote by which cloture was not invoked (Record Vote Number 13) entered in Senate.", None),
        ):
            conn.execute("INSERT INTO core.bill_amendment (amendment_congress, amendment_type, amendment_number, source_artifact_id, source_member, source_ordinal, bill_id) VALUES (115, %s, %s, gen_random_uuid(), 'x', 1, gen_random_uuid())", (kind, number))
            conn.execute("INSERT INTO core.amendment_action (amendment_congress, amendment_type, amendment_number, entry, action_date, text, vote_chamber, vote_congress, vote_session, vote_roll, source_artifact_id) "
                         "VALUES (115, %s, %s, 1, '2017-09-13', %s, %s, %s, %s, %s, gen_random_uuid())",
                         (kind, number, action, *(("house", 115, 1) if roll else (None, None, None)), roll))
        rows = conn.execute(text).fetchall()  # type: ignore[arg-type]
        conn.rollback()
    assert {(r["amendment_number"], r["chamber"], r["roll_number"]) for r in rows} == {("1", "house", 498), ("3", "house", 500), ("4", "senate", 13)}
