"""The law dossier finds a law by number, shows every passage vote with its title that day, and never passes a gap off as nothing found."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from db_cluster import cloned_database
from typer.testing import CliRunner

from opendiscourse_research import law_dossier
from opendiscourse_research.db import connect
from opendiscourse_research.law_dossier import build_law_dossier, render_markdown

BILL, FIRST, LAST = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
NOTHING = {"sections": [], "regulations": [], "regulations_by_section": [], "rules": [], "rule_totals": {"documents": 0, "final_rules": 0}, "notes": []}


def _load(conn: Any) -> None:
    """A bill that passed the House as one thing and became law as another; the last House step was a voice vote."""
    conn.execute("SET session_replication_role = replica")  # the rows need no source file here
    bill = "INSERT INTO core.bill (bill_id, jurisdiction, legislative_session, bill_type, bill_number, title) VALUES (%s, 'us', %s, %s, %s, %s)"
    other, private = uuid.uuid4(), uuid.uuid4()
    for row in ((BILL, "116", "hr", "748", "CARES Act"), (other, "115", "hr", "9", "Another Congress"), (private, "116", "s", "1", "For the relief of one person")):
        conn.execute(bill, row)
    law = "INSERT INTO core.bill_law (bill_law_id, bill_id, source_artifact_id, source_member, source_ordinal, law_type, law_number) VALUES (gen_random_uuid(), %s, gen_random_uuid(), 'x', %s, %s, '116-136')"
    for row in ((BILL, 1, "Public Law"), (BILL, 2, "Public Law"), (other, 1, "Public Law"), (private, 1, "Private Law")):
        conn.execute(law, row)
    vote = ("INSERT INTO core.roll_call (roll_call_id, jurisdiction, legislative_session, chamber, external_id, occurred_at, action_date, question, result, metadata, bill_id, yea_total, nay_total, vote_question_text, document_title, vote_kind) "
            "VALUES (%s, 'us', '116', %s, %s, %s, %s, %s, 'pass', '{}', %s, %s, %s, %s, %s, %s)")
    conn.execute(vote, (FIRST, "house", "h1", "2019-07-17T20:00Z", "2019-07-17", "On Passage", BILL, 2, 1, "Middle Class Health Benefits Tax Repeal Act", None, "passage"))
    conn.execute(vote, (LAST, "senate", "s1", "2020-03-26T03:00Z", "2020-03-25", "On Passage of the Bill", BILL, 2, 0, "On Passage of the Bill H.R. 748", "A bill on health taxes", "passage"))
    conn.execute(vote, (uuid.uuid4(), "senate", "s0", "2020-03-23T03:00Z", "2020-03-22", "On Cloture", BILL, 1, 1, None, None, "procedural"))
    for call, position, party in ((FIRST, "yes", "D"), (FIRST, "yes", "R"), (FIRST, "no", "R"), (LAST, "yes", "D"), (LAST, "not voting", None)):
        conn.execute("INSERT INTO fact.member_vote (roll_call_id, person_id, position, party_at_vote, source_artifact_id) VALUES (%s, gen_random_uuid(), %s, %s, gen_random_uuid())", (call, position, party))
    step = "INSERT INTO core.bill_action (bill_action_id, bill_id, source_artifact_id, action_date, description, metadata) VALUES (gen_random_uuid(), %s, gen_random_uuid(), %s, %s, jsonb_build_object('action_code', %s::text))"
    for row in (("2020-03-27", "House agreed by voice vote.", "19500"), ("2020-03-27", "House agreed by voice vote. (long)", "H41610"), ("2020-03-27", "Became Public Law No: 116-136.", "36000")):
        conn.execute(step, (BILL, *row))
    for member, role in (("S1", "sponsor"), ("C1", "cosponsor"), ("C2", "cosponsor")):
        conn.execute("INSERT INTO core.bill_sponsorship (bill_sponsorship_id, bill_id, member_namespace, member_external_id, role, source_artifact_id, source_member, metadata) "
                     "VALUES (gen_random_uuid(), %s, 'bioguide', %s, %s, gen_random_uuid(), 'x', jsonb_build_object('full_name', 'Rep. ' || %s::text))", (BILL, member, role, member))
    for n, url in enumerate(("http://www.cbo.gov/publication/1", "https://www.cbo.gov/publication/1", "https://www.cbo.gov/publication/2")):
        conn.execute("INSERT INTO core.bill_cbo_cost_estimate (bill_cbo_cost_estimate_id, bill_id, source_artifact_id, source_member, source_ordinal, published_at, title, source_url, description) "
                     "VALUES (gen_random_uuid(), %s, gen_random_uuid(), 'x', %s, '2020-04-16', 'T', %s, '<p>As enacted</p>')", (BILL, n, url))


@pytest.mark.db
def test_a_law_shows_each_passage_vote_with_the_title_of_that_day(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(law_dossier, "get_law_effects", lambda *a, **k: NOTHING)
    with cloned_database(), connect() as conn:
        _load(conn)
        dossier = build_law_dossier(conn, "116-136")
        with pytest.raises(LookupError, match="nothing in the database names Public Law 99-1"):
            build_law_dossier(conn, "99-1")
        conn.execute("UPDATE core.bill_law SET law_type = 'Public Law'")
        with pytest.raises(LookupError, match="more than one bill"):
            build_law_dossier(conn, "116-136")
        conn.rollback()
    assert dossier["bill"]["title"] == "CARES Act", "not the private law, nor the bill of another Congress"
    house, senate = dossier["passage_votes"]
    assert (house["title_then"], house["voted_on"]) == ("Middle Class Health Benefits Tax Repeal Act", dt.date(2019, 7, 17))
    assert (senate["title_then"], senate["voted_on"]) == ("A bill on health taxes", dt.date(2020, 3, 25)), "the published day, not the day in UTC"
    assert house["parties"] == [{"party": "D", "yes": 1, "no": 0, "other": 0}, {"party": "R", "yes": 1, "no": 1, "other": 0}] and house["members_match_total"]
    assert senate["parties"][1] == {"party": "not recorded", "yes": 0, "no": 0, "other": 1} and not senate["members_match_total"]
    assert "- Sponsor: Rep. S1; cosponsors: 2" in render_markdown(dossier), "the printed name, when no person is linked"
    assert dossier["other_votes"] == {"procedural": 1}
    assert [s["description"] for s in dossier["steps"]] == ["House agreed by voice vote.", "Became Public Law No: 116-136."]
    assert [(e["source_url"], e["description"]) for e in dossier["cost_estimates"]] == [("https://www.cbo.gov/publication/1", "As enacted"), ("https://www.cbo.gov/publication/2", "As enacted")]
    # the lobbying table is not built here: the page says so, and the other sections stand
    assert "build-marts" in dossier["problems"]["lobbying"]
    page = render_markdown(dossier)
    assert "**Could not be read:** relation" in page and "No lobbying report" not in page
    assert "do not add up to the published total" in page and "House agreed by voice vote." in page


@pytest.mark.db
def test_lobbying_is_counted_by_report_and_an_old_table_is_named() -> None:
    with cloned_database(), connect() as conn:
        _load(conn)
        conn.execute("CREATE SCHEMA IF NOT EXISTS mart")
        conn.execute("CREATE TABLE mart.mart_lobbying_bill_links (filing_uuid text, filing_year int, client_organization_id uuid, registrant_organization_id uuid, bill_id uuid)")
        conn.execute("INSERT INTO mart.mart_lobbying_bill_links SELECT f, 2020, md5(f)::uuid, md5('firm')::uuid, %s FROM unnest(ARRAY['a', 'a', 'b']) f", (BILL,))
        old = build_law_dossier(conn, "116-136")
        conn.execute("ALTER TABLE mart.mart_lobbying_bill_links ADD earlier_law_congress int")
        conn.execute("UPDATE mart.mart_lobbying_bill_links SET earlier_law_congress = 110 WHERE filing_uuid = 'b'")
        new = build_law_dossier(conn, "116-136")
        conn.rollback()
    assert (old["lobbying"]["reports"], old["lobbying"]["clients"], old["lobbying"]["firms"]) == (2, 2, 1)
    assert any("older code" in n for n in old["notes"]) and not any("older code" in n for n in new["notes"])
    assert "1 of them may mean an earlier law" in render_markdown(new) and "effects" in new["problems"]


def test_only_a_law_number_is_accepted_and_a_failure_is_told() -> None:
    from opendiscourse_research.cli import app

    with pytest.raises(ValueError, match="for example 111-148"):
        build_law_dossier(None, "Affordable Care Act")  # type: ignore[arg-type]
    assert "One law's passage" in CliRunner().invoke(app, ["law-dossier", "--help"]).output


@pytest.mark.parametrize("as_json", [False, True])
def test_a_report_with_an_unread_section_is_printed_and_exits_with_2(monkeypatch: pytest.MonkeyPatch, as_json: bool) -> None:
    from contextlib import nullcontext
    from unittest.mock import MagicMock

    from opendiscourse_research import cli

    partial = {"law_number": "116-136", "problems": {"lobbying": "table missing"}}
    monkeypatch.setattr(cli, "connect", lambda: nullcontext(MagicMock()))
    monkeypatch.setattr(law_dossier, "build_law_dossier", lambda *a, **k: partial)
    monkeypatch.setattr(law_dossier, "render_markdown", lambda dossier: "# The page")
    result = CliRunner().invoke(cli.app, ["law-dossier", "116-136", *(["--json"] if as_json else [])])
    assert result.exit_code == 2 and "Not everything could be read: lobbying" in result.output
    assert ('"lobbying": "table missing"' if as_json else "# The page") in result.output
    partial["problems"] = {}
    assert CliRunner().invoke(cli.app, ["law-dossier", "116-136"]).exit_code == 0
