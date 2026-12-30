"""Numbers that the Statutes at Large of 1901-1950 print only in the margin are read, and doubtful ones are marked."""

import re
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect

RUN = "00000000-0000-0000-0000-000000000001"


def _build(conn) -> None:
    sql = Path("dbt/models/marts/mart_law_margin_number.sql").read_text(encoding="utf-8")
    sql = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", re.sub(r"\{\{ config\(.*?\) \}\}", "", sql, flags=re.DOTALL))
    conn.execute(f"CREATE TEMP TABLE numbers AS {sql}")


def _volume(conn, volume: int, congress: int, laws: list[tuple[str, str]]) -> None:
    """One volume with a law for each (session, margin notes)."""
    file = f"STATUTE-{volume}"
    conn.execute("INSERT INTO core.law_file (file, volume, documents, characters, characters_kept, left_out, source_artifact_id) VALUES (%s, %s, 1, 1, 1, '{}', %s)", (file, volume, RUN))
    for document, (session, margin) in enumerate(laws, 1):
        conn.execute("INSERT INTO core.law_document (file, document, kind, meta, congress, session, printed_number, title) VALUES (%s, %s, 'law', '{}', %s, %s, %s, 'An act')",
                     (file, document, congress, session, str(document)))
        conn.execute("INSERT INTO core.law_piece (file, document, piece, kind, margin_notes) VALUES (%s, %s, 1, 'section', %s)", (file, document, margin))


@pytest.mark.db
def test_margin_numbers_are_read_and_doubtful_ones_marked() -> None:
    printed = ["[Public, No. 1.]", "[Public Law 2]", "[Pubic, No. 3.]", "[Public, No. 804]", "[Public, No. 5.]", "[Public, No. 6.]", "[Public, No. 6.]", "[Public, No. 8.]"]
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")  # the files behind the rows are not needed here
        _volume(conn, 49, 74, [("1", f"August 14, 1935\n{line}\nPublic land.") for line in printed]
                + [("1", "[Private, No. 1.]"), ("1", "[Pub. Res., No. 1.]"), ("1", "Public buildings, 1935.")])
        _volume(conn, 34, 59, [("1", "[Private, No. 1.]"), ("1", "[Private, No. 2.]"), ("2", "[Private, No. 1.]"), ("2", "[Private, No. 2.]")])
        _build(conn)
        rows = conn.execute("SELECT * FROM numbers WHERE congress = 74 ORDER BY document").fetchall()
        assert [(r["series"], r["number"]) for r in rows] == [("Public Law", n) for n in (1, 2, 3, 804, 5, 6, 6, 8)] + [("Private Law", 1), ("Public Resolution", 1)]
        # the misread 804 is marked; the good numbers beside it are not
        assert [r["reading"] for r in rows] == ["fits"] * 3 + ["out_of_order", "fits", "used_twice", "used_twice", "fits", "fits", "fits"]
        assert (rows[0]["law_number"], rows[0]["printed_line"]) == ("74-1", "[Public, No. 1.]")
        # until 1907 each session began again at 1: no doubt, but no number that would stand for two laws either
        old = conn.execute("SELECT session, number, law_number, reading FROM numbers WHERE congress = 59 ORDER BY document").fetchall()
        assert [tuple(r.values()) for r in old] == [("1", 1, None, "fits"), ("1", 2, None, "fits"), ("2", 1, None, "fits"), ("2", 2, None, "fits")]
        conn.rollback()
