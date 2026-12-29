"""Rules by agency and year: a document counts once for each agency it names, and once in the total."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect

MODEL = Path(__file__).resolve().parents[1] / "dbt" / "models" / "marts" / "mart_agency_rulemaking_year.sql"


@pytest.mark.db
def test_documents_count_once_per_agency_and_once_in_the_total() -> None:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", MODEL.read_text(encoding="utf-8"), flags=re.DOTALL)
    text = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", text)
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        for agency, name, parent in ((1, "Department", None), (2, "Bureau", 1)):
            conn.execute("INSERT INTO core.federal_register_agency (agency_id, name, parent_id, source_artifact_id) VALUES (%s, %s, %s, gen_random_uuid())", (agency, name, parent))
        # date, number, type, significant, pages, agencies as listed (None: a name the publisher does not know; 2 is listed twice)
        for day, number, kind, significant, pages, agencies in (("2024-01-02", "a", "Rule", True, 10, (1, 2, 2)), ("2024-01-02", "b", "Rule", None, 2, (1,)), ("2024-03-01", "c", "Notice", None, 1, (None,)),
                                                                ("1994-05-05", "a", "Uncategorized Document", None, -43002, (1,))):
            conn.execute("INSERT INTO core.federal_register_document (publication_date, document_number, document_type, significant, page_length, docket_ids, regulation_ids, topics, corrections, source_artifact_id) "
                         "VALUES (%s, %s, %s, %s, %s, '{}', '{}', '{}', '{}', gen_random_uuid())", (day, number, kind, significant, pages))
            for entry, agency in enumerate(agencies, 1):
                conn.execute("INSERT INTO core.federal_register_document_agency (publication_date, document_number, entry, agency_id) VALUES (%s, %s, %s, %s)", (day, number, entry, agency))
        rows = {(r["scope"], r["agency"], r["year"]): r for r in conn.execute(text).fetchall()}  # type: ignore[arg-type]
        conn.rollback()
    assert set(rows) == {("all", None, 2024), ("all", None, 1994), ("agency", "Department", 2024), ("agency", "Bureau", 2024), ("agency", "Department", 1994)}
    total, department, bureau = rows["all", None, 2024], rows["agency", "Department", 2024], rows["agency", "Bureau", 2024]
    assert (total["documents"], total["rules"], total["notices"], total["pages"]) == (3, 2, 1, 13)
    assert (department["rules"], department["significant_rules"], department["significance_known"], department["rule_pages"]) == (2, 1, 1, 12)
    assert (bureau["rules"], bureau["parent_agency"]) == (1, "Department"), "an agency listed twice in one document counts once"
    old = rows["all", None, 1994]
    assert (old["type_unknown"], old["pages"], old["is_latest_year"], total["is_latest_year"]) == (1, None, False, True)
