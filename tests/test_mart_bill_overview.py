"""The bill overview shows the newest stored summary of a federal bill, and nothing for a bill without one."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect

MODEL = Path(__file__).resolve().parents[1] / "dbt" / "models" / "marts" / "mart_bill_overview.sql"


@pytest.mark.db
def test_the_newest_summary_is_shown() -> None:
    select = re.sub(r"\{\{ config\(.*?\) \}\}", "", MODEL.read_text(encoding="utf-8"))
    select = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", select)
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")  # the rows need no source file here
        bills = [conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, title) VALUES ('us', '117', 'hr', %s, 'A bill') RETURNING bill_id",
                              (number,)).fetchone()["bill_id"] for number in ("1", "2")]  # type: ignore[index]
        for ordinal, (day, text) in enumerate((("2021-01-05", "as introduced"), ("2022-08-16", "as enacted"), (None, "undated")), start=1):
            conn.execute("INSERT INTO core.bill_summary (bill_id, source_artifact_id, source_member, source_ordinal, action_date, text) VALUES (%s, gen_random_uuid(), 'm', %s, %s, %s)",
                         (bills[0], ordinal, day, text))
        rows = {row["bill_number"]: row["plain_language_summary"] for row in conn.execute(select).fetchall()}  # type: ignore[arg-type]
        conn.rollback()
    assert rows == {"1": "as enacted", "2": None}
