"""The approved report card measures: who is compared with whom, and what is never compared."""

from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research import member_report
from opendiscourse_research.db import connect
from opendiscourse_research.repositories.member_report import SERVICE

MODEL = Path(__file__).resolve().parents[1] / "dbt" / "models" / "marts" / "mart_member_report_card.sql"
# member, party code, state, votes listed, missed, split votes, with party, position
MEMBERS = [("A", 100, "CA", 1000, 10, 500, 480, -0.4), ("B", 100, "NY", 1000, 30, 500, 490, -0.3), ("C", 100, "OH", 1000, 50, 500, 500, -0.2), ("Late", 100, "TX", 200, 100, 90, 45, -0.1),
           ("Thin", 100, "WA", 900, 0, 20, 0, -0.5), ("Ind", 328, "VT", 1000, 20, 400, 300, -0.5), ("Del", 100, "DC", 600, 300, 300, 290, -0.3), ("R", 200, "UT", 1000, 0, 500, 500, 0.5)]


@pytest.mark.db
def test_each_member_is_compared_only_with_fitting_peers() -> None:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", MODEL.read_text(encoding="utf-8"), flags=re.DOTALL)
    text = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", text)
    text = re.sub(r"\{\{ ref\('(\w+)'\) \}\}", r"pg_temp.\1", text)
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        conn.execute("CREATE TEMP TABLE mart_member_voting_profile (person_id uuid, legislative_session text, chamber text, total_recorded_votes bigint, not_voting_votes bigint, split_party_matches bigint, split_party_denominator bigint)")
        conn.execute("CREATE TEMP TABLE mart_federal_bill_progress (bill_id uuid, congress int, bill_type text, can_become_law boolean, sponsor_person_id uuid, sponsor_party text, other_party_cosponsors bigint, "
                     "reported_on date, discharged_on date, passed_house_on date, passed_senate_on date, became_law_on date)")
        conn.execute("CREATE TEMP TABLE mart_member_campaign_finance (person_id uuid, cycle int, fec_candidate_id text, total_receipts numeric, individual_contributions numeric, pac_contributions numeric, "
                     "party_contributions numeric, candidate_contributions numeric, candidate_loans numeric)")
        who = {}
        for n, (name, party, state, listed, missed, split, matches, position) in enumerate(MEMBERS):
            who[name] = conn.execute("INSERT INTO core.person (full_name) VALUES (%s) RETURNING person_id", (name,)).fetchone()["person_id"]  # type: ignore[index]
            conn.execute("INSERT INTO core.voteview_member (bioname, congress, chamber, icpsr, state_abbrev, party_code, person_id, nominate_dim1, nominate_number_of_votes, record, source_artifact_id, run_id) "
                         "VALUES ('x', 118, 'house', %s, %s, %s, %s, %s, %s, '{}', gen_random_uuid(), gen_random_uuid())", (n + 1, state, party, who[name], position, listed - missed))
            conn.execute("INSERT INTO mart_member_voting_profile VALUES (%s, '118', 'house', %s, %s, %s, %s)", (who[name], listed, missed, matches, split))
            conn.execute("INSERT INTO mart_member_campaign_finance VALUES (%s, 2022, %s, 100, 60, 30, 0, 1, 4), (%s, 2024, %s, 100, 1, 1, 1, 1, 1), (%s, 2022, %s, 100, 9, 9, 9, 9, 9)",
                         (who[name], f"H{n}", who[name], f"H{n}", who[name], f"S{n}"))
        for sponsor, party, kind, law, crossed in [("A", "D", "hr", True, 2)] * 4 + [("A", "D", "hr", False, 0)] * 2 + [("B", "D", "hr", False, 0)] * 2 + [("A", "D", "s", False, 0)] + [("R", "R", "hr", False, 0)] * 25:
            bill = conn.execute("INSERT INTO mart_federal_bill_progress VALUES (gen_random_uuid(), 118, %s, true, %s, %s, %s, NULL, NULL, CASE WHEN %s THEN date '2023-05-01' END, NULL, "
                                "CASE WHEN %s THEN date '2023-06-01' END) RETURNING bill_id", (kind, who[sponsor], party, crossed, law, law)).fetchone()["bill_id"]  # type: ignore[index]
            for helper in ("B", "Ind") if kind == "hr" else ():
                conn.execute("INSERT INTO core.bill_sponsorship (bill_id, person_id, member_namespace, member_external_id, role, source_artifact_id, source_member, metadata) "
                             "VALUES (%s, %s, 'bioguide', %s, 'cosponsor', gen_random_uuid(), 'm', '{}')", (bill, who[helper], helper))
        # two delegates with published terms only: one of a local party for four years, and the one Voteview lists too
        house = conn.execute("SELECT gen_random_uuid() AS id").fetchone()["id"]  # type: ignore[index]
        conn.execute("INSERT INTO core.organization_identifier (organization_id, namespace, external_id) VALUES (%s, 'ocd', 'ocd-organization/24af4233-d9b5-5933-91b2-51d29f721037')", (house,))
        who["PR"] = conn.execute("INSERT INTO core.person (full_name) VALUES ('PR') RETURNING person_id").fetchone()["person_id"]  # type: ignore[index]
        for name, state, term_party, start, end in (("PR", "PR", "New Progressive", "2021-01-03", "2025-01-03"), ("Del", "DC", "Democrat", "2023-01-03", "2025-01-03"),
                                                      ("PR", "PR", "New Progressive", "2019-06-01", "2019-06-06")):  # five days: too short to count
            conn.execute("INSERT INTO core.membership (person_id, organization_id, role, start_date, end_date, source_artifact_id, metadata) "
                         "VALUES (%s, %s, 'representative', %s, %s, gen_random_uuid(), jsonb_build_object('state', %s::text, 'party', %s::text))", (who[name], house, start, end, state, term_party))
        # A changed party: Voteview gives a second number, and the loader leaves that row without a person. A keeps D (more votes), Moved goes from R to D, New has only such rows.
        # The last row prints A's BioGuide ID with a number that belongs to B: the two disagree, so it counts for nobody.
        for name in ("New", "Moved"):
            who[name] = conn.execute("INSERT INTO core.person (full_name) VALUES (%s) RETURNING person_id", (name,)).fetchone()["person_id"]  # type: ignore[index]
        conn.execute("INSERT INTO core.voteview_member (bioname, congress, chamber, icpsr, state_abbrev, party_code, person_id, nominate_number_of_votes, record, source_artifact_id, run_id) "
                     "VALUES ('x', 117, 'house', 50, 'TX', 200, %s, 20, '{}', gen_random_uuid(), gen_random_uuid())", (who["Moved"],))
        for name, bioguide in (("A", "A000001"), ("Moved", "M000001"), ("New", "N000001")):
            conn.execute("INSERT INTO core.person_identifier (person_id, namespace, external_id) VALUES (%s, 'bioguide', %s)", (who[name], bioguide))
        conn.execute("INSERT INTO core.person_identifier (person_id, namespace, external_id) VALUES (%s, 'icpsr', '90009')", (who["B"],))
        for icpsr, party, bioguide, scored, congress in ((90001, 200, "A000001", 40, 118), (90002, 200, "A000001", 30, 118), (90003, 100, "M000001", 600, 117), (90004, 328, "N000001", 10, 117),
                                                         (90005, 200, "N000001", 700, 117), (90009, 328, "A000001", 9000, 118)):
            conn.execute("INSERT INTO core.voteview_member (bioname, congress, chamber, icpsr, state_abbrev, party_code, bioguide, nominate_dim1, nominate_number_of_votes, record, source_artifact_id, run_id) "
                         "VALUES ('x', %s, 'house', %s, 'CA', %s, %s, 0.3, %s, '{}', gen_random_uuid(), gen_random_uuid())", (congress, icpsr, party, bioguide, scored))
        conn.execute(f"CREATE TEMP VIEW stg_voteview_members AS {_model('stg_voteview_members')}")  # type: ignore[arg-type]
        everyone = conn.execute(text).fetchall()  # type: ignore[arg-type]
        conn.execute("CREATE TABLE mart.mart_member_report_card AS " + text)  # type: ignore[arg-type]
        served = [(r["congress"], r["chamber"], r["state"], r["district"], r["party"]) for r in conn.execute(SERVICE, {"person": who["PR"]}).fetchall()]
        changed = {n: [(r["congress"], r["party"]) for r in conn.execute(SERVICE, {"person": who[n]}).fetchall()] for n in ("A", "Moved", "New")}
        listed = [r["congress"] for r in conn.execute(SERVICE, {"person": who["Del"]}).fetchall()]
        conn.rollback()
    assert served == [(118, "house", "PR", 0, "I"), (117, "house", "PR", 0, "I")], "the report opens a card that only the published terms give"
    assert listed == [118], "a delegate in both sources is listed once"
    assert changed == {"A": [(118, "D")], "Moved": [(117, "D")], "New": [(117, "R")]}, "one seat, with the party of most votes"
    assert {(r["full_name"], r["congress"], r["party"], r["also_listed_as"]) for r in everyone if r["also_listed_as"]} == {("A", 118, "D", "R"), ("Moved", 117, "D", "R"), ("New", 117, "R", "I")}
    assert member_report.card_notes("house", 118, "329", "R"), "a party without a letter does not stop the report"
    assert "changed party" in member_report.card_notes("house", 118, "D", "R")[0] and "changed party" not in member_report.card_notes("house", 118, "D")[0]
    termed = [r for r in everyone if r["full_name"] == "PR"]
    rows = [r for r in everyone if r["full_name"] not in ("PR", "New", "Moved")]
    assert {(r["congress"], r["party"], r["state"]) for r in termed} == {(117, "I", "PR"), (118, "I", "PR")}
    assert {r["comparison"] for r in termed} == {"delegate", "no_record", "not_applicable"}, "shown from the published terms, compared with nobody"
    card = {(r["full_name"], r["measure"]): r for r in rows}
    assert len(rows) == len(card) == 8 * 13, "one row per member and measure; the other office's candidate number and the open cycle are left out"
    assert {r["measure"] for r in rows} == set(member_report.CARD_LABELS) and {r["comparison"] for r in rows} <= {"compared", *member_report.NOT_COMPARED}
    missed = card["A", "votes_missed"]
    assert (missed["value"], missed["peer_median"], missed["peer_members"]) == (Decimal("0.0100"), Decimal("0.0200"), 4), "A, B, C and Thin: 1%, 3%, 5%, 0%"
    assert {n: card[n, "votes_missed"]["comparison"] for n in ("Late", "Del", "Ind", "Thin")} == {"Late": "part_term", "Del": "delegate", "Ind": "independent", "Thin": "compared"}
    assert (card["Late", "votes_missed"]["value"], card["Late", "votes_missed"]["peer_median"]) == (Decimal("0.5000"), None), "shown, but beside nothing"
    party = card["A", "voted_with_party"]
    assert (party["value"], party["peer_median"], card["Thin", "voted_with_party"]["comparison"]) == (Decimal("0.9600"), Decimal("0.9800"), "too_few")
    assert (card["Ind", "voted_with_party"]["value"], card["Ind", "voted_with_party"]["comparison"]) == (None, "not_applicable")
    assert [card[n, "bills_introduced"]["value"] for n in ("A", "B", "C")] == [6, 2, 0], "a Senate bill does not count for a House card, and no bills is zero"
    assert card["A", "bills_introduced"]["peer_median"] == 1 and card["A", "bills_became_law"]["value"] == 4
    assert (card["A", "own_bills_with_other_party_cosponsor"]["value"], card["B", "own_bills_with_other_party_cosponsor"]["comparison"]) == (Decimal("0.6667"), "too_few")
    crossed = card["B", "cosponsored_bills_of_other_party"]
    assert (crossed["numerator"], crossed["denominator"]) == (25, 33)
    assert (card["C", "cosponsored_bills_of_other_party"]["comparison"], card["A", "left_right_position"]["reliability_tier"]) == ("no_record", "estimated")
    money = card["A", "money_from_candidate"]
    assert (money["value"], money["election_cycle"], money["peer_members"]) == (Decimal("0.0500"), 2022, 5)


def _model(name: str) -> str:
    path = next((MODEL.parents[1]).glob(f"*/{name}.sql"))
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
    text = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", text)
    return re.sub(r"\{\{ ref\('(\w+)'\) \}\}", lambda m: f"(\n{_model(m[1])}\n)", text)


@pytest.mark.db
def test_profiles_leave_independents_unscored_and_count_laws_by_the_action_codes() -> None:
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        who = {n: conn.execute("INSERT INTO core.person (full_name) VALUES (%s) RETURNING person_id", (n,)).fetchone()["person_id"] for n in ("D1", "D2", "D3", "R1", "R2", "I1", "I2", "Del")}  # type: ignore[index]
        conn.execute("INSERT INTO core.voteview_member (bioname, congress, chamber, icpsr, state_abbrev, party_code, bioguide, record, source_artifact_id, run_id) "
                     "VALUES ('x', 118, 'house', 1, 'GU', 200, 'D000001', '{}', gen_random_uuid(), gen_random_uuid())")
        conn.execute("INSERT INTO core.person_identifier (person_id, namespace, external_id) VALUES (%s, 'bioguide', 'D000001')", (who["Del"],))
        for number, dissent in (("1", False), ("2", True)):
            vote = conn.execute("INSERT INTO core.roll_call (jurisdiction, legislative_session, chamber, external_id, occurred_at, vote_kind) VALUES ('us', '118', 'house', %s, '2023-02-01', 'passage') "
                                "RETURNING roll_call_id", (number,)).fetchone()["roll_call_id"]  # type: ignore[index]
            for name, position in (("D1", "yes"), ("D2", "yes"), ("D3", "no" if dissent else "yes"), ("R1", "no"), ("R2", "no"), ("I1", "yes"), ("I2", "yes"), ("Del", "not voting")):
                conn.execute("INSERT INTO fact.member_vote (roll_call_id, person_id, position, party_at_vote, state_at_vote, source_artifact_id) VALUES (%s, %s, %s, %s, %s, gen_random_uuid())",
                             (vote, who[name], position, "R" if name == "Del" else name[0], "XX" if name == "Del" else "CA"))
        for number, coded, listed in (("766", False, True), ("8481", True, False)):
            bill = conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, title) VALUES ('us', '119', 'hr', %s, 'A bill') RETURNING bill_id", (number,)).fetchone()["bill_id"]  # type: ignore[index]
            conn.execute("INSERT INTO core.bill_sponsorship (bill_id, person_id, member_namespace, member_external_id, role, source_artifact_id, source_member, metadata) "
                         "VALUES (%s, %s, 'bioguide', 'x', 'sponsor', gen_random_uuid(), 'm', '{}')", (bill, who["D1" if coded else "D2"]))
            if coded:
                conn.execute("INSERT INTO core.bill_action (bill_id, action_date, description, source_artifact_id, source_member, source_ordinal, metadata) "
                             "VALUES (%s, '2026-12-28', 'Signed', gen_random_uuid(), 'm', 1, '{\"action_code\": \"36000\"}')", (bill,))
            if listed:
                conn.execute("INSERT INTO core.bill_law (bill_id, source_artifact_id, source_member, source_ordinal, law_type, law_number) VALUES (%s, gen_random_uuid(), 'm', 1, 'Public Law', '119-9')", (bill,))
        votes = {r["full_name"]: r for r in conn.execute(_model("mart_member_voting_profile")).fetchall()}  # type: ignore[arg-type]
        laws = {r["full_name"]: r["sponsored_enacted_laws"] for r in conn.execute(_model("mart_member_legislative_profile")).fetchall()}  # type: ignore[arg-type]
        conn.rollback()
    assert (votes["D3"]["split_party_matches"], votes["D3"]["split_party_denominator"], votes["D3"]["party_agreement_rate"]) == (1, 2, Decimal("0.5000"))
    assert (votes["I1"]["party_agreement_rate"], votes["I1"]["split_party_denominator"], votes["I1"]["total_recorded_votes"]) == (None, 0, 2), "two independents are not a party"
    assert (votes["Del"]["primary_state"], votes["D1"]["primary_state"]) == ("GU", "CA")
    assert laws == {"D1": 1, "D2": 0}, "a signed bill counts; a law listed under the wrong bill does not"
