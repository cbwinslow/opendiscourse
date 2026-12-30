"""Authority lines of the regulations lead rules to the sections and laws they cite, and only to those that exist."""

import datetime
import re
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect

MODELS = ("mart_law_margin_number", "mart_authority_citation", "mart_regulation_authority", "mart_rule_authority_edition", "mart_rule_legal_basis", "mart_code_section_law")
RUN = "00000000-0000-0000-0000-000000000001"


def _build(conn) -> None:
    for name in MODELS:
        sql = re.sub(r"\{\{ config\(.*?\) \}\}", "", (Path("dbt/models/marts") / f"{name}.sql").read_text(encoding="utf-8"), flags=re.DOTALL)
        sql = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", sql)
        sql = re.sub(r"\{\{ ref\('(\w+)'\) \}\}", r"\1", sql)
        conn.execute(f"CREATE TEMP TABLE {name} AS {sql}")


def _code(conn) -> None:
    for edition, kind, day in (("2000", "annual", "2001-01-03"), ("119-10", "release", "2025-05-01")):
        conn.execute("INSERT INTO core.usc_edition (edition, kind, as_of, files_listed, only_pdf) VALUES (%s, %s, %s, 1, '{}')", (edition, kind, day))
        conn.execute("INSERT INTO core.usc_file (edition, file, units, characters, characters_kept, left_out, meta, source_artifact_id) VALUES (%s, 't42', 1, 1, 1, '{}', '{}', %s)", (edition, RUN))
        numbers = ["601", "602", "603", "703a", "703b", "703c", "1395i-3", "7411", *(["9"] if edition == "2000" else [])]
        for entry, number in enumerate(numbers):
            conn.execute("INSERT INTO core.usc_unit (edition, file, entry, title, kind, number, identifier, credit_id) VALUES (%s, 't42', %s, '42', 'section', %s, %s, %s)",
                         (edition, entry, number, f"/us/usc/t42/s{number}", 7 if number == "7411" else None))
        conn.execute("INSERT INTO core.usc_unit (edition, file, entry, title, kind, number) VALUES (%s, 't42', 90, '42', 'chapter', '603')", (edition,))
    conn.execute("INSERT INTO core.usc_text (text_id, sha256, body) OVERRIDING SYSTEM VALUE VALUES (7, 'x', 'Pub. L. 101-549')")
    conn.execute("INSERT INTO core.usc_text_reference (text_id, entry, target) VALUES (7, 1, '/us/pl/101/549/s1'), (7, 2, '/us/pl/101/549/s2'), (7, 3, '/us/stat/104/2399')")


def _law(conn, number: str) -> None:
    conn.execute("INSERT INTO core.law_file (file, documents, characters, characters_kept, left_out, source_artifact_id) VALUES (%s, 1, 1, 1, '{}', %s)", (number, RUN))
    conn.execute("INSERT INTO core.law_document (file, document, kind, meta, law_type, law_number, congress, title) VALUES (%s, 1, 'law', '{}', 'Public Law', %s, 101, 'Clean Air')", (number, number))
    # the second bill is of another Congress: the publisher names the law by mistake
    for bill, congress in ((RUN, "101"), ("00000000-0000-0000-0000-000000000002", "109")):
        conn.execute("INSERT INTO core.bill (bill_id, jurisdiction, legislative_session, bill_type, bill_number, title) VALUES (%s, 'us', %s, 's', '1630', 'Clean Air')", (bill, congress))
        conn.execute("INSERT INTO core.bill_law (bill_id, source_artifact_id, source_member, source_ordinal, law_type, law_number) VALUES (%s, %s, 'x', 1, 'Public Law', %s)", (bill, RUN, number))


def _authority(conn, edition: int, title: int, part: str, entry: int, text: str) -> None:
    conn.execute("INSERT INTO core.cfr_volume (edition, cfr_title, volume, units, characters, characters_kept, left_out, source_artifact_id) VALUES (%s, %s, 1, 1, 1, 1, '{}', %s) ON CONFLICT DO NOTHING", (edition, title, RUN))
    conn.execute("INSERT INTO core.cfr_unit (edition, cfr_title, volume, entry, kind, cfr_part, reserved, authority) VALUES (%s, %s, 1, %s, 'part', %s, false, %s)", (edition, title, entry, part, text))


@pytest.mark.db
def test_citations_are_read_as_printed_and_checked_against_the_code() -> None:
    lines = {
        "a list": ("Authority: 42 U.S.C. 601(b)(2) and (f), 1395i–3; 7 CFR 2.7, 59 FR 603.", {("found", "601"), ("found", "1395i-3")}),
        "a range": ("Authority: 42 U.S.C. 601-603.", {("found", "601"), ("found", "602"), ("found", "603")}),
        "a short range": ("Authority: 42 U.S.C. 703a through c, unless otherwise noted.", {("found", "703a"), ("found", "703b"), ("found", "703c")}),
        "an unknown end": ("Authority: 42 U.S.C. 601-699.", {("range_not_resolved", "601-699")}),
        "a misprint": ("Authority: 42 U.S.C. 7114.", {("not_found", "7114")}),
        "words after": ("Authority: 42 U.S.C. 602 as amended, 603.", {("found", "602")}),
        "a chapter, then a section": ("Authority: 42 U.S.C. chapter 7 and 602(d).", {("not_checked", None), ("found", "602")}),
        "a list of chapters": ("Authority: 42 U.S.C. ch. 7, 603.", {("not_checked", None)}),
        "an appendix": ("Authority: 42 App. U.S.C. 601.", {("not_checked", "601")}),
        "a repealed one": ("Authority: 42 U.S.C. 9.", {("found", "9")}),
        "another act": ("Authority: Sec. 602, 84 Stat. 603.", set()),
    }
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        _code(conn)
        _law(conn, "101-549")
        for entry, (text, _) in enumerate(lines.values()):
            _authority(conn, 2020, 40, str(entry), entry, text)
        _authority(conn, 2020, 40, "90", 90, "Authority: 42 U.S.C. 7411 note, 601 et seq.; Pub. L. 101-549, 104 Stat. 2399; Public Law 101-999; E.O. 12866 and 13563.")
        _build(conn)
        for name, (text, expected) in lines.items():
            rows = conn.execute("SELECT status, usc_section FROM mart_authority_citation JOIN mart_regulation_authority USING (authority_id) WHERE authority = %s", (text,)).fetchall()
            assert {(r["status"], r["usc_section"]) for r in rows} == expected, name
        mixed = conn.execute("SELECT c.citation_type, c.form, c.status, coalesce(usc_identifier, public_law, executive_order) AS cited FROM mart_authority_citation c JOIN mart_regulation_authority a USING (authority_id) "
                             "WHERE a.cfr_part = '90'").fetchall()
        gone = conn.execute("SELECT in_current_code, last_code_year FROM mart_authority_citation WHERE usc_section = '9'").fetchone()
        credits = conn.execute("SELECT usc_identifier, public_law, law_title, bill_id::text FROM mart_code_section_law").fetchall()
        conn.rollback()
    assert {tuple(r.values()) for r in mixed} == {
        ("code_section", "note", "found", "/us/usc/t42/s7411"), ("code_section", "act", "found", "/us/usc/t42/s601"), ("public_law", "single", "found", "101-549"),
        ("public_law", "single", "not_found", "101-999"), ("executive_order", "single", "not_checked", "12866"), ("executive_order", "single", "not_checked", "13563")}
    assert gone == {"in_current_code": False, "last_code_year": 2000}
    assert [tuple(r.values()) for r in credits] == [("/us/usc/t42/s7411", "101-549", "Clean Air", RUN)]


@pytest.mark.db
def test_a_rule_reads_the_first_edition_revised_after_it() -> None:
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        _code(conn)
        _law(conn, "101-549")
        # title 40 is revised on 1 July
        for edition, section in ((2018, "601"), (2019, "602"), (2020, "7411")):
            _authority(conn, edition, 40, "60", 1, f"Authority: 42 U.S.C. {section}; Pub. L. 101-549.")
        _authority(conn, 2020, 40, "61", 2, "Authority: 42 U.S.C. 603.")
        documents = {"on-the-day": ("2018-07-01", "60"), "before": ("2018-06-30", "60"), "newest": ("2021-03-01", "60"), "long-before": ("2010-01-01", "61"), "unknown": ("2018-01-01", "99")}
        for number, (day, part) in documents.items():
            conn.execute("INSERT INTO core.federal_register_document (publication_date, document_number, document_type, docket_ids, regulation_ids, topics, corrections, source_artifact_id) VALUES (%s, %s, 'Rule', '{}', '{}', '{}', '{}', %s)", (day, number, RUN))
            for entry in (1, 2):  # the publisher lists a part twice now and then
                conn.execute("INSERT INTO core.federal_register_document_cfr (publication_date, document_number, entry, cfr_title, cfr_part) VALUES (%s, %s, %s, 40, %s)", (day, number, entry, part))
        _build(conn)
        chosen = conn.execute("SELECT document_number, edition, basis FROM mart_rule_authority_edition").fetchall()
        basis = conn.execute("SELECT publication_date, citation_type, coalesce(usc_identifier, public_law) AS cited, bill_id::text AS bill FROM mart_rule_legal_basis WHERE document_number = 'before'").fetchall()
        conn.rollback()
    assert {tuple(r.values()) for r in chosen} == {
        ("on-the-day", 2019, "next_edition"), ("before", 2018, "next_edition"), ("newest", 2020, "earlier_edition"), ("long-before", 2020, "later_edition"), ("unknown", None, "none")}
    day = datetime.date(2018, 6, 30)
    assert {tuple(r.values()) for r in basis} == {(day, "code_section", "/us/usc/t42/s601", None), (day, "public_law", "101-549", RUN)}


def _old_law(conn, volume: int, document: int, day: str, printed: str, title: str, *, congress: int, number: str | None = None, margin: str = "", body: str = "") -> None:
    conn.execute("INSERT INTO core.law_file (file, volume, documents, characters, characters_kept, left_out, source_artifact_id) VALUES (%s, %s, 1, 1, 1, '{}', %s) ON CONFLICT DO NOTHING", (f"S{volume}", volume, RUN))
    conn.execute("INSERT INTO core.law_document (file, document, kind, meta, law_type, law_number, printed_number, congress, title, document_date) VALUES (%s, %s, 'law', '{}', %s, %s, %s, %s, %s, %s)",
                 (f"S{volume}", document, "Public Law" if number else "Chapter", number, printed, congress, title, day))
    conn.execute("INSERT INTO core.law_piece (file, document, piece, kind, margin_notes, body) VALUES (%s, %s, 1, 'text', %s, %s)", (f"S{volume}", document, margin, body))


@pytest.mark.db
def test_laws_before_1957_are_found_by_date_and_chapter() -> None:
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        _code(conn)
        _law(conn, "101-549")
        for document in (1, 9):
            _old_law(conn, 49, document, "1935-08-14", "531", "Social Security Act", congress=74, margin="[Public, No. 271.]")
        # printed twice, once in an appendix; its own number 736 is the chapter of another act
        for document in (1, 2):
            _old_law(conn, 68, document, "1954-08-16", "591", "Internal revenue", congress=83, number="83-591", body="Public Law 591\nchapter 736\nAN ACT" if document == 1 else "An Act")
        _old_law(conn, 68, 3, "1954-08-16", "736", "Not this one", congress=83, number="83-736", body="Public Law 736\nchapter 999\nAN ACT")
        for document, title in ((1, "One law"), (2, "Another law")):
            _old_law(conn, 19, document, "1876-07-31", "246", title, congress=44)
        targets = ["/us/act/1935-08-14/ch531/tI", "/us/pl/101/549/s1", "/us/pl/101/549/s2", "/us/stat/104/2399", "/us/act/1954-08-16/ch736", "/us/stat/68A/17", "/us/act/1876-07-31/ch246", "/us/stat/19/102"]
        conn.execute("DELETE FROM core.usc_text_reference")
        for entry, target in enumerate(targets):
            conn.execute("INSERT INTO core.usc_text_reference (text_id, entry, target) VALUES (7, %s, %s)", (entry, target))
        _authority(conn, 2020, 40, "1", 1, "Authority: Pub. L. 74-271, 49 Stat. 620.")
        _authority(conn, 2020, 40, "2", 2, "Authority: Pub. L. 74-271, 50 Stat. 525.")
        _authority(conn, 2020, 40, "3", 3, "Authority: Pub. L. 74-271 (50 Stat. 525).")
        _build(conn)
        laws = conn.execute("SELECT act_chapter, public_law, law_title, role, statute_page, file, document FROM mart_code_section_law").fetchall()
        cited = conn.execute("SELECT a.cfr_part, c.status FROM mart_authority_citation c JOIN mart_regulation_authority a USING (authority_id)").fetchall()
        conn.rollback()
    assert {tuple(r.values()) for r in laws} == {
        ("531", "74-271", "Social Security Act", "parent_act", None, "S49", 1),
        (None, "101-549", "Clean Air", "wrote", "104 Stat. 2399", "101-549", 1),
        ("736", "83-591", "Internal revenue", "wrote", "68A Stat. 17", "S68", 1),
        ("246", None, None, "wrote", "19 Stat. 102", None, None)}
    assert sorted(tuple(r.values()) for r in cited) == [("1", "found"), ("2", "not_found"), ("3", "not_found")], "a page of another volume shows a misprinted number"
