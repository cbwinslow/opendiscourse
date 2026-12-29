"""How far a federal bill got: from the official action codes, one row per bill, with the older and newer ways a topic is stored."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from db_cluster import cloned_database

from opendiscourse_research.db import connect

ROOT = Path(__file__).resolve().parents[1]
MARTS = ROOT / "dbt" / "models" / "marts"


def _select(name: str) -> str:
    """The model as plain SQL, with the models it is built on written into it."""
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", (MARTS / f"{name}.sql").read_text(encoding="utf-8"))
    text = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", text)
    text = re.sub(r"\{\{ ref\('(\w+)'\) \}\}", lambda m: f"(\n{_select(m[1])}\n)", text)
    assert "{{" not in text
    return text


@pytest.mark.db
def test_progress_topic_and_party_of_each_bill() -> None:
    check = next(c for c in yaml.safe_load((ROOT / "inventory" / "checks.yaml").read_text(encoding="utf-8"))["checks"] if c["id"] == "laws-recorded")
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")  # the rows need no source file here
        ids = {}
        for number, congress, kind, action in (("1", "95", "hr", "Public Law 95-1."), ("2", "95", "hr", "Referred to the Committee."), ("3", "117", "s", "Vetoed by President."),
                                               ("4", "117", "hres", "Agreed to."), ("5", "117", "hr", "Reported."), ("6", "94", "s", "Private Law 94-49."), ("7", "119", "hr", "Signed by President."), ("8", "109", "hr", "Became Public Law No: 109-295.")):
            ids[number] = conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, title, introduced_date, latest_action_date, latest_action) "
                                       "VALUES ('us', %s, %s, %s, 'A bill', '1977-01-04', '1977-02-01', %s) RETURNING bill_id", (congress, kind, number, action)).fetchone()["bill_id"]  # type: ignore[index]
        conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, title) VALUES ('ny', '2021', 'S', '1', 'State bill')")
        actions = (("1", "1977-01-05", "5000"), ("1", "1977-01-06", "8000"), ("1", "1977-01-07", "17000"), ("1", "1977-01-10", "28000"), ("1", "1977-01-14", "36000"),
                   ("2", "1977-01-05", "H11100"), ("3", "2021-01-06", "17000"), ("3", "2021-02-06", "8000"), ("3", "2021-03-06", "28000"), ("3", "2021-03-09", "31000"),
                   ("4", "2021-01-06", "8000"), ("5", "2021-01-06", "5000"), ("5", "2021-01-08", "5000"), ("7", "2026-12-23", "36000"), ("8", "2006-10-04", "36000"))
        for ordinal, (number, day, code) in enumerate(actions):
            conn.execute("INSERT INTO core.bill_action (bill_id, action_date, description, source_artifact_id, source_member, source_ordinal, metadata) "
                         "VALUES (%s, %s, 'x', gen_random_uuid(), 'm', %s, jsonb_build_object('action_code', %s::text))", (ids[number], day, ordinal, code))
        for number, role, member, printed, key in (("1", "sponsor", "A1", "Rep. A, B. [D-NY-17]", "name"), ("1", "cosponsor", "B1", "Rep. B, C. [R-OH-2]", "name"),
                                                   ("1", "cosponsor", "C1", "Rep. C, D. [D-CA-3]", "name"), ("3", "sponsor", "D1", "Sen. D, E. [I-VT]", "full_name"),
                                                   ("3", "cosponsor", "E1", "Sen. E, F. [R-UT]", "full_name")):
            conn.execute("INSERT INTO core.bill_sponsorship (bill_id, member_namespace, member_external_id, role, source_artifact_id, source_member, metadata) "
                         "VALUES (%s, 'bioguide', %s, %s, gen_random_uuid(), 'm', jsonb_build_object(%s::text, %s::text))", (ids[number], member, role, key, printed))
        for number, external, label, kind in (("1", "policy-area:Taxation", "Taxation", None), ("1", "Families", "Families", None),
                                              ("3", "health", "Health", "policy_area"), ("3", "aging", "Aging", "legislative_subject")):
            conn.execute("INSERT INTO core.bill_subject (bill_id, namespace, external_id, label, source_artifact_id, source_member, metadata) "
                         "VALUES (%s, 'congress.gov.subject', %s, %s, gen_random_uuid(), 'm', jsonb_strip_nulls(jsonb_build_object('kind', %s::text)))", (ids[number], external, label, kind))
        for ordinal, (number, law) in enumerate((("8", "107-295"), ("8", "109-295"), ("2", "94-7"))):
            conn.execute("INSERT INTO core.bill_law (bill_id, source_artifact_id, source_member, source_ordinal, law_type, law_number) "
                         "VALUES (%s, gen_random_uuid(), 'm', %s, 'Public Law', %s)", (ids[number], ordinal, law))
        overview = {r["bill_number"]: r for r in conn.execute(_select("mart_bill_overview")).fetchall() if r["jurisdiction"] == "us"}  # type: ignore[arg-type]
        rows = conn.execute(_select("mart_federal_bill_progress")).fetchall()  # type: ignore[arg-type]
        topics = {(r["congress"], r["policy_area"]): r for r in conn.execute(_select("mart_policy_area_progress")).fetchall()}  # type: ignore[arg-type]
        members = {r["bioguide_id"]: r for r in conn.execute(_select("mart_member_bill_progress")).fetchall()}  # type: ignore[arg-type]
        problems = conn.execute(check["sql"]).fetchall()
        conn.rollback()
    bills = {r["bill_number"]: r for r in rows}
    assert len(rows) == len(bills) == 8, "one row per federal bill, none for a state's"
    assert {n: r["furthest_stage"] for n, r in bills.items()} == {"1": "became_law", "2": "introduced", "3": "vetoed", "4": "passed_one_chamber", "5": "left_committee", "6": "became_law", "7": "became_law", "8": "became_law"}, "a law without a code is seen by its last action"
    law, independent = bills["1"], bills["3"]
    assert (law["policy_area"], independent["policy_area"], bills["2"]["policy_area"]) == ("Taxation", "Health", None), "both ways a topic is stored, and never a mere subject"
    assert (law["sponsor_party"], law["sponsor_state"], law["cosponsors"], law["other_party_cosponsors"], law["days_to_law"]) == ("D", "NY", 2, 1, 10)
    assert (independent["sponsor_party"], independent["republican_cosponsors"], independent["other_party_cosponsors"]) == ("I", 1, None), "an independent has no other party here"
    assert law["law_recorded"] is False
    assert {n: r["law_number_status"] for n, r in bills.items() if r["law_number_status"]} == {"1": "number_not_recorded", "6": "number_not_recorded", "7": "signed_number_pending", "8": "numbered"}
    assert (bills["8"]["law_numbers"], bills["2"]["law_numbers"], bills["2"]["law_recorded"]) == ("109-295", None, False), "a law of another Congress is not the bill's"
    assert (overview["8"]["enacted_law_number"], overview["8"]["enacted_law_count"], overview["2"]["is_enacted_law"]) == ("109-295", 1, False)
    assert [(p["item"], p["detail"][:7]) for p in problems] == [("Congress 94", "1 bills"), ("Congress 95", "1 bills")]
    assert topics[95, "Taxation"]["became_law"] == 1 and (117, "(no topic given)") in topics
    assert sum(t["introduced"] for t in topics.values()) == 7, "the resolution cannot become law"
    assert (members["A1"]["introduced"], members["A1"]["became_law"], members["A1"]["with_other_party_cosponsor"]) == (1, 1, 1)
