"""A bill's steps in order: each source's own way of writing a day, the publisher's order within it, and repeats marked rather than dropped."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import jinja2
import pytest
import yaml
from db_cluster import cloned_database

from opendiscourse_research.db import connect
from opendiscourse_research.web.queries import get_bill_timeline

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "dbt" / "models" / "marts" / "mart_bill_timeline.sql"


def _select() -> str:
    return jinja2.Template(MODEL.read_text(encoding="utf-8")).render(config=lambda **_: "", source=lambda schema, table: f"{schema}.{table}")


@pytest.mark.db
@pytest.mark.parametrize("zone", ["UTC", "America/New_York"])
def test_steps_of_a_bill_are_dated_ordered_and_marked(zone: str) -> None:
    check = next(c for c in yaml.safe_load((ROOT / "inventory" / "checks.yaml").read_text(encoding="utf-8"))["checks"] if c["id"] == "newest-action-first")
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")  # the rows need no source file here
        conn.execute("SELECT set_config('timezone', %s, false)", (zone,))
        ids = {}
        for jurisdiction, session in (("us", "117"), ("nc", "2021"), ("wa", "2021")):
            ids[jurisdiction] = conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, title) VALUES (%s, %s, 'hr', '1', 'A bill') RETURNING bill_id",
                                             (jurisdiction, session)).fetchone()["bill_id"]  # type: ignore[index]
        # Congress.gov and North Carolina list the newest step first, Washington state the oldest
        for where, day, ordinal, code, text in (("us", "2022-08-16", 1, "E40000", "Became Public Law No: 117-169."), ("us", "2022-08-16", 2, "36000", "Became Public Law No: 117-169."),
                                                ("us", "2022-08-16", 3, "E30000", "Signed by President."), ("us", "2022-08-12", 4, "19500", "Resolving differences -- House actions: Agreed.(text: CR H1)"),
                                                ("us", "2022-08-12", 5, "H41610", "Agreed. (text: CR H1)"), ("us", "2022-08-12", 6, "5000", "Worded in its own way."),
                                                ("nc", "2021-03-02", 1, None, "third"), ("nc", "2021-03-02", 2, None, "second"), ("nc", "2021-03-01", 3, None, "first"),
                                                ("wa", "2021-03-01", 1, None, "first"), ("wa", "2021-03-02", 2, None, "second"), ("wa", "2021-03-02", 3, None, "third")):
            conn.execute("INSERT INTO core.bill_action (bill_id, action_date, description, source_artifact_id, source_member, source_ordinal, metadata) "
                         "VALUES (%s, %s::date::timestamp AT TIME ZONE 'UTC', %s, gen_random_uuid(), 'm', %s, jsonb_build_object('action_code', %s::text))", (ids[where], day, text, ordinal, code))
        for number, version, name, published in (("a", "Public Law", "PLAW-117publ169.xml", "2022-08-17 03:59:59+00"), ("b", "Engrossed in House", "BILLS-117hr1eh.htm", "2021-11-19 05:00:00+00"),
                                                 ("c", "Engrossed in House", "BILLS-117hr1eh.pdf", None), ("d", None, "BILLS-117hr1eh.xml", "2021-11-19 00:00:00+00"),
                                                 ("e", "Enrolled Bill", "BILLS-117hr1enr.xml", None)):
            document = conn.execute("INSERT INTO core.document (document_type, source_key, title, artifact_id, published_at, canonical_url, metadata) VALUES ('bill_text_version', %s, 't', gen_random_uuid(), %s, %s, "
                                    "jsonb_strip_nulls(jsonb_build_object('version_code', %s::text))) RETURNING document_id", (number, published, f"https://x.gov/{name}", version)).fetchone()["document_id"]  # type: ignore[index]
            conn.execute("INSERT INTO core.bill_document (bill_id, document_id, relation) VALUES (%s, %s, 'text_version')", (ids["us"], document))
        for ordinal, number in enumerate(("10", "11")):
            conn.execute("INSERT INTO core.bill_amendment (bill_id, source_artifact_id, source_member, source_ordinal, amendment_congress, amendment_type, amendment_number, chamber, purpose, submitted_at, "
                         "latest_action_date, latest_action_text) VALUES (%s, gen_random_uuid(), 'm', %s, 117, 'SAMDT', %s, 'Senate', 'To improve it', '2022-08-07 04:00:00+00', '2022-08-07', 'Last action')",
                         (ids["us"], ordinal, number))
        conn.execute("INSERT INTO core.amendment_action (amendment_congress, amendment_type, amendment_number, entry, action_date, action_time, text, source_artifact_id) "
                     "VALUES (117, 'SAMDT', '11', 1, '2022-08-07', '21:30:00', 'Its own action', gen_random_uuid())")
        conn.execute("INSERT INTO core.roll_call (jurisdiction, legislative_session, chamber, external_id, occurred_at, action_date, action_time_etz, question, result, roll_number, yea_total, nay_total, bill_id) "
                     "VALUES ('us', '117', 'house', 'x', '2022-08-13 01:38:00+00', '2022-08-12', '21:38', 'On Passage', 'pass', 420, 220, 207, %s)", (ids["us"],))
        conn.execute("INSERT INTO core.roll_call (jurisdiction, legislative_session, chamber, external_id, occurred_at, question, result, bill_id) "
                     "VALUES ('nc', '2021', 'lower', 'y', '2021-03-02 00:00:00+00', 'Third reading', 'pass', %s)", (ids["nc"],))
        conn.execute("INSERT INTO core.bill_summary (bill_id, source_artifact_id, source_member, source_ordinal, version_code, action_date, action_description, text) "
                     "VALUES (%s, gen_random_uuid(), 'm', 1, '49', '2022-08-16', 'Public Law', 'words')", (ids["us"],))
        conn.execute("INSERT INTO core.bill_cbo_cost_estimate (bill_id, source_artifact_id, source_member, source_ordinal, published_at, title, source_url) "
                     "VALUES (%s, gen_random_uuid(), 'm', 1, '2022-08-04 01:00:00+00', 'Estimate', 'https://www.cbo.gov/1')", (ids["us"],))
        rows = conn.execute(f"SELECT * FROM ({_select()}) t ORDER BY occurred_on, kind_order, step_order").fetchall()  # type: ignore[arg-type]
        conn.execute("CREATE SCHEMA IF NOT EXISTS mart")
        conn.execute(f"CREATE VIEW mart.mart_bill_timeline AS {_select()}")  # type: ignore[arg-type]
        page = get_bill_timeline(conn, str(ids["us"]))  # type: ignore[arg-type]
        votes = get_bill_timeline(conn, str(ids["us"]), kinds=["vote"], limit=1)  # type: ignore[arg-type]
        # Newest first, but for the summary line that Congress.gov puts last with the next day's date
        for entry, day, code in ((1, "1982-09-09", "H32111"), (2, "1982-09-08", "H3A100"), (3, "1982-09-10", "71000")):
            conn.execute("INSERT INTO core.amendment_action (amendment_congress, amendment_type, amendment_number, entry, action_date, action_code, text, source_artifact_id) "
                         "VALUES (97, 'HAMDT', '824', %s, %s, %s, 'x', gen_random_uuid())", (entry, day, code))
        in_order = conn.execute(check["sql"]).fetchall()
        conn.execute("UPDATE core.amendment_action SET entry = 10 - entry WHERE amendment_number = '824'")
        conn.execute("UPDATE core.bill_action SET source_ordinal = 100 - source_ordinal WHERE bill_id = %s", (ids["us"],))
        for entry, day in ((1, "2022-08-01"), (2, "2022-08-02")):
            conn.execute("INSERT INTO core.amendment_action (amendment_congress, amendment_type, amendment_number, entry, action_date, text, source_artifact_id) "
                         "VALUES (117, 'HAMDT', '5', %s, %s, 'x', gen_random_uuid())", (entry, day))
        reversed_order = conn.execute(check["sql"]).fetchall()
        conn.rollback()
    assert (in_order, [p["item"] for p in reversed_order]) == ([], ["Amendments of Congress 117", "Amendments of Congress 97", "Bills of Congress 117"]), "a loader that turned the order round is noticed"
    assert [s["description"] for s in page["steps"]] == [r["description"] for r in rows if r["jurisdiction"] == "us" and not r["is_repeat"]], "the page shows the same order, without repeats"
    assert ([s["kind"] for s in votes["steps"]], votes["more"]) == (["vote"], False)
    federal = [r for r in rows if r["jurisdiction"] == "us"]
    actions = [(r["description"], r["is_repeat"]) for r in federal if r["kind"] == "action"]
    assert actions == [("Worded in its own way.", False), ("Agreed. (text: CR H1)", False), ("Resolving differences -- House actions: Agreed.(text: CR H1)", True), ("Signed by President.", False),
                       ("Became Public Law No: 117-169.", True), ("Became Public Law No: 117-169.", False)], "oldest first, and only a line whose words are given elsewhere is a repeat"
    assert [(r["description"], r["occurred_on"]) for r in federal if r["kind"] == "text"] == [("Engrossed in House", date(2021, 11, 19)), ("Public Law", date(2022, 8, 16)), ("Enrolled Bill", None)], \
        "one row per version, its day taken from whichever copy has it"
    assert {(r["amendment_number"], r["description"]) for r in federal if r["kind"] == "amendment_action"} == {("10", "Last action"), ("11", "Its own action")}, "the last action only where none are loaded"
    own = next(r for r in federal if r["description"] == "Its own action")
    assert own["occurred_at"] == datetime(2022, 8, 8, 1, 30, tzinfo=UTC), "the House and Senate print Washington time"
    days = {r["kind"]: r["occurred_on"] for r in federal}
    assert (days["amendment_submitted"], days["vote"], days["cost_estimate"], days["summary"]) == (date(2022, 8, 7), date(2022, 8, 12), date(2022, 8, 3), date(2022, 8, 16))
    assert {r["occurred_at"] is not None for r in federal if r["kind"] in ("vote", "cost_estimate")} == {True}
    for state in ("nc", "wa"):
        assert [r["description"] for r in rows if r["jurisdiction"] == state and r["kind"] == "action"] == ["first", "second", "third"], state
    vote = next(r for r in rows if r["jurisdiction"] == "nc" and r["kind"] == "vote")
    assert (vote["occurred_on"], vote["occurred_at"], vote["yea_total"]) == (date(2021, 3, 2), None, None), "a state vote has a day, no clock time and no totals"
