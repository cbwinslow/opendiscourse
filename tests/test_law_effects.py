"""What a law did, read with the real query: sections in the order of the Code, each regulation once, and totals that count a rule once."""

from __future__ import annotations

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect
from opendiscourse_research.web import queries
from opendiscourse_research.web.queries import get_bill_dossier, get_law_effects


@pytest.mark.db
def test_a_law_leads_to_its_sections_regulations_and_rules() -> None:
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")  # the rows need no source file here
        conn.execute("CREATE SCHEMA IF NOT EXISTS mart")
        conn.execute("CREATE TABLE mart.mart_code_section_law (usc_identifier text, edition text, public_law text, role text, statute_page text, law_date date, act_date date)")
        conn.execute("CREATE TABLE mart.mart_authority_citation (authority_id int, public_law text, usc_identifier text, usc_title text, usc_section text, form text)")
        conn.execute("CREATE TABLE mart.mart_regulation_authority (edition int, cfr_title int, cfr_part text, unit text, heading text, authority_id int, revised_on date)")
        conn.execute("CREATE TABLE mart.mart_rule_authority_edition (publication_date date, document_number text, document_type text, cfr_title int, cfr_part text, edition int)")
        conn.execute("INSERT INTO mart.mart_code_section_law (usc_identifier, edition, public_law, role, statute_page) VALUES ('/us/usc/t42/s18001', 'x', '111-148', 'wrote', '124 Stat. 1'), ('/us/usc/t5/s8', 'x', '111-149', 'wrote', NULL)")
        conn.execute("INSERT INTO mart.mart_authority_citation (authority_id, public_law) VALUES (1, '111-148'), (1, '111-148'), (2, '111-148'), (3, '111-149')")
        # the same part in two editions, under two headings; the later one is shown
        conn.execute("INSERT INTO mart.mart_regulation_authority (edition, cfr_title, cfr_part, unit, heading, authority_id) VALUES (2014, 45, '160', 'part', 'OLD', 1), (2015, 45, '160', 'part', 'NEW', 2), (2015, 45, '147', 'part', 'OTHER', 1), (2015, 7, '1', 'part', 'NOT IT', 3)")
        # one rule changes two parts; one is proposed; one rests on another law; the last has no row in the Federal Register table
        conn.execute("INSERT INTO mart.mart_rule_authority_edition VALUES ('2015-01-02', 'a', 'Rule', 45, '160', 2015), ('2015-01-02', 'a', 'Rule', 45, '147', 2015), ('2014-05-01', 'b', 'Proposed Rule', 45, '160', 2014), "
                     "('2016-01-01', 'c', 'Rule', 7, '1', 2015), ('2013-01-01', 'd', 'Rule', 45, '160', 2014)")
        conn.execute("INSERT INTO core.federal_register_document (publication_date, document_number, document_type, title, docket_ids, regulation_ids, topics, corrections, source_artifact_id) "
                     "VALUES ('2015-01-02', 'a', 'Rule', 'Two parts', '{}', '{}', '{}', '{}', gen_random_uuid())")
        full = get_law_effects(conn, "111-148")  # type: ignore[arg-type]
        short = get_law_effects(conn, "111-148", limit=1)  # type: ignore[arg-type]
        none = get_law_effects(conn, "99-1")  # type: ignore[arg-type]
        conn.rollback()
    assert [s["usc_identifier"] for s in full["sections"]] == ["/us/usc/t42/s18001"], "a section missing from the Code table still shows"
    assert [(r["cfr_part"], r["heading"], r["first_edition"], r["last_edition"]) for r in full["regulations"]] == [("147", "OTHER", 2015, 2015), ("160", "NEW", 2014, 2015)]
    assert [(r["document_number"], r["title"], r["parts"]) for r in full["rules"]] == [("a", "Two parts", ["45 CFR 147", "45 CFR 160"]), ("b", None, ["45 CFR 160"]), ("d", None, ["45 CFR 160"])]
    assert full["rule_totals"] == short["rule_totals"] == {"documents": 3, "final_rules": 2} and len(short["rules"]) == 1
    assert none["rule_totals"] == {"documents": 0, "final_rules": 0} and none["sections"] == []


@pytest.mark.db
def test_regulations_that_cite_a_section_the_law_created() -> None:
    with cloned_database(), connect() as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS mart")
        conn.execute("CREATE TABLE mart.mart_code_section_law (usc_identifier text, edition text, public_law text, role text, statute_page text, law_date date, act_date date)")
        conn.execute("CREATE TABLE mart.mart_authority_citation (authority_id int, public_law text, usc_identifier text, usc_title text, usc_section text, form text)")
        conn.execute("CREATE TABLE mart.mart_regulation_authority (edition int, cfr_title int, cfr_part text, unit text, heading text, authority_id int, revised_on date)")
        conn.execute("CREATE TABLE mart.mart_rule_authority_edition (publication_date date, document_number text, document_type text, cfr_title int, cfr_part text, edition int)")
        # the law created s1 and s2, amended s3 (older, credited by date), and s4 was added to it by a later law
        conn.execute("INSERT INTO mart.mart_code_section_law VALUES ('s1', 'x', '111-148', 'wrote', NULL, '2010-03-23', NULL), ('s1', 'x', '115-97', 'wrote', NULL, '2017-12-22', NULL), "
                     "('s2', 'x', '111-148', 'wrote', NULL, '2010-03-23', NULL), ('s3', 'x', '111-148', 'wrote', NULL, '2010-03-23', NULL), ('s3', 'x', NULL, 'wrote', NULL, NULL, '1954-08-16'), "
                     "('s4', 'x', '111-148', 'parent_act', NULL, '2010-03-23', NULL)")
        conn.execute("INSERT INTO mart.mart_authority_citation VALUES (1, NULL, 's1', '26', '36B', 'single'), (1, NULL, 's2', '26', '5000A', 'act'), (2, NULL, 's1', '26', '36B', 'range'), "
                     "(3, NULL, 's3', '26', '61', 'single'), (4, NULL, 's2', '26', '5000A', 'single'), (5, NULL, 's4', '42', '1', 'single'), (6, NULL, 's1', '26', '36B', 'note')")
        # part 1 cites both; 2 only by a range; 3 an amended section; 4 cited the number before the law too; 5 a section of a later law; 6 only a note under the section
        conn.execute("INSERT INTO mart.mart_regulation_authority VALUES (2013, 26, '1', 'part', 'TAX', 1, '2013-04-01'), (2014, 26, '1', 'part', 'INCOME TAX', 1, '2014-04-01'), (2013, 26, '2', 'part', 'B', 2, '2013-04-01'), "
                     "(2013, 26, '3', 'part', 'C', 3, '2013-04-01'), (2009, 26, '4', 'part', 'D', 4, '2009-04-01'), (2013, 26, '4', 'part', 'D', 4, '2013-04-01'), (2013, 42, '5', 'part', 'E', 5, '2013-10-01'), (2013, 42, '6', 'part', 'F', 6, '2013-10-01')")
        law, later = get_law_effects(conn, "111-148"), get_law_effects(conn, "115-97")  # type: ignore[arg-type]
        conn.rollback()
    assert law["regulations_by_section"] == [{"cfr_title": 26, "cfr_part": "1", "first_edition": 2013, "last_edition": 2014, "sections": ["26 U.S.C. 36B", "26 U.S.C. 5000A"], "heading": "INCOME TAX"}]
    assert law["regulations"] == [] and law["rule_totals"]["documents"] == 0, "a citation of a section is not a citation of the law"
    assert later["regulations_by_section"] == [], "a law that only amended the section did not create it"


@pytest.mark.db
def test_a_private_law_is_not_taken_for_the_public_law_of_that_number(monkeypatch: pytest.MonkeyPatch) -> None:
    read = queries._safe_fetchall
    monkeypatch.setattr(queries, "_safe_fetchall", lambda conn, sql, params=(): [] if "FROM mart." in sql else read(conn, sql, params))  # no report tables here
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        for bill_type, kind in (("hr", "Public Law"), ("s", "Private Law")):
            bill = conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, title) VALUES ('us', '108', %s, '7', 'A bill') RETURNING bill_id", (bill_type,)).fetchone()["bill_id"]  # type: ignore[index]
            conn.execute("INSERT INTO core.bill_law (bill_id, source_artifact_id, source_member, source_ordinal, law_type, law_number) VALUES (%s, gen_random_uuid(), 'm', 1, %s, '108-5')", (bill, kind))
        found = {t: get_bill_dossier(conn, 108, t, "7")["bill"] for t in ("hr", "s")}  # type: ignore[arg-type]
        conn.rollback()
    assert [(t, b["enacted_law_number"], b["public_law_numbers"]) for t, b in found.items()] == [("hr", "108-5", ["108-5"]), ("s", "108-5", [])]
