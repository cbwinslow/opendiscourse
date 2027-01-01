"""The study tables for district income and federal elections: one row per key, and a missing figure never looks like zero."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect

MARTS = Path(__file__).resolve().parents[1] / "dbt" / "models" / "marts"


def select_of(name: str) -> str:
    text = (MARTS / f"{name}.sql").read_text(encoding="utf-8")
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", text)
    select = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", text)
    assert "{{" not in select
    return select


@pytest.mark.db
def test_district_income_keeps_unpublished_figures_empty_and_names_the_right_map() -> None:
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")  # the rows need no source file here
        rows = [(2018, 115, "11", "00", "N1", 10), (2018, 115, "11", "00", "A02650", 200), (2018, 115, "11", "00", "A06500", 50),
                (2022, 117, "01", "01", "N1", 0), (2022, 117, "01", "01", "A00400", 7)]
        for ordinal, row in enumerate(rows):
            for stub, factor in ((0, 1), (1, 9)):  # the income classes must not be added to the total
                conn.execute("INSERT INTO fact.irs_soi_district_value (tax_year, congress, state_fips, district_code, row_kind, agi_stub, variable, value, source_artifact_id, "
                             "source_ordinal) VALUES (%s, %s, %s, %s, 'district', %s, %s, %s, gen_random_uuid(), %s)", (*row[:4], stub, row[4], row[5] * factor, ordinal))
        found = {row["tax_year"]: row for row in conn.execute(select_of("mart_congressional_district_income")).fetchall()}  # type: ignore[arg-type]
        conn.rollback()
    capital, other = found[2018], found[2022]
    assert (capital["district_geoid"], capital["district_boundary_vintage"]) == ("1198", 2017)
    assert (capital["returns"], float(capital["total_income_per_return_dollars"]), float(capital["effective_income_tax_rate"])) == (10, 20000.0, 0.25)
    assert capital["tax_exempt_interest_thousands"] is None and capital["taxable_pensions_and_annuities_thousands"] is None
    assert (other["district_geoid"], other["district_boundary_vintage"], other["tax_exempt_interest_thousands"]) == ("0101", 2021, 7)
    assert other["total_income_per_return_dollars"] is None, "no returns is no average"


@pytest.mark.db
def test_election_results_keep_lines_without_votes_and_use_one_party_name() -> None:
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")
        for entry, year, kind, state, district, party in ((1, 2022, "candidate", "AL", "01", "D"), (2, 2022, "total", "AL", "01", None), (3, 2024, "candidate", "GU", "00", "D")):
            conn.execute("INSERT INTO fact.election_line (file_no, source_line, year, sheet, entry, contest, kind, state, office, district, party) "
                         "VALUES (1, %s, %s, 'House', %s, %s, %s, %s, 'H', %s, %s)", (entry, year, entry, "ballot" if year == 2024 else "congress", kind, state, district, party))
        for line, stage in enumerate(("primary", "general")):
            conn.execute("INSERT INTO fact.election_vote (file_no, source_line, year, sheet, entry, stage, votes) VALUES (1, %s, 2022, 'House', 1, %s, 5)", (line, stage))
        conn.execute("INSERT INTO fact.election_party (file_no, source_line, year, state, code, party_name) VALUES (1, 1, 2022, '', 'D', 'Democratic'), (1, 2, 2024, 'GU', 'D', 'Democratic of Guam')")
        rows = conn.execute(select_of("mart_federal_election_results")).fetchall()  # type: ignore[arg-type]
        conn.rollback()
    found = {(row["election_year"], row["stage"]): row for row in rows}
    assert len(rows) == len({row["election_result_key"] for row in rows}) == 3 and set(found) == {(2022, "primary"), (2022, "general"), (2024, "not_reported")}
    voted, ballot = found[2022, "general"], found[2024, "not_reported"]
    assert (voted["district_geoid"], voted["elected_congress"], voted["district_boundary_vintage"], voted["party_name"]) == ("0101", 118, 2023, "Democratic")
    assert (ballot["district_geoid"], ballot["elected_congress"], ballot["district_boundary_vintage"], ballot["party_name"]) == ("6698", 119, 2024, "Democratic of Guam")
    assert ballot["votes"] is None and ballot["has_vote_row"] is False
