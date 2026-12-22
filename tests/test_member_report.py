"""The member report finds people by BioGuide id only, says what it leaves out and draws no conclusions."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from opendiscourse_research.member_report import build_member_report, render_markdown
from opendiscourse_research.repositories import member_report as sql


class _Cursor(list):
    def fetchall(self) -> list[dict[str, Any]]:
        return list(self)

    def fetchone(self) -> dict[str, Any] | None:
        return self[0] if self else None


class _Conn:
    def __init__(self, answers: dict[str, list[dict[str, Any]]]) -> None:
        self.answers = answers
        self.asked: dict[str, Any] = {}

    def execute(self, statement: str, params: Any = ()) -> _Cursor:
        self.asked[statement] = params
        return _Cursor(self.answers.get(statement, []))


def _seat(congress: int, chamber: str = "house", state: str = "CA", district: int = 11) -> dict[str, Any]:
    return {"congress": congress, "chamber": chamber, "state": state, "district": district, "party": "D"}


def _conn(*seats: dict[str, Any], **more: list[dict[str, Any]]) -> _Conn:
    return _Conn({sql.PERSON: [{"person_id": "p1", "full_name": "Ann One", "bioguide_id": "O000001"}], sql.SERVICE: list(seats),
                  **{getattr(sql, name): rows for name, rows in more.items()}})


def test_names_are_refused_and_unknown_members_are_reported() -> None:
    with pytest.raises(ValueError, match="not a name"):
        build_member_report(_conn(), "Ann One")
    with pytest.raises(LookupError, match="no member"):
        build_member_report(_Conn({}), "O000001")
    with pytest.raises(LookupError, match="did not serve in the 110th"):
        build_member_report(_conn(_seat(119)), "O000001", 110)


def test_the_latest_congress_is_used_with_its_own_elections_and_map() -> None:
    conn = _conn(_seat(119), _seat(118))
    report = build_member_report(conn, "O000001")
    assert (report["congress"], report["pac_cycles"]) == (119, [2024, 2026])
    assert (conn.asked[sql.DISTRICT]["geoid"], conn.asked[sql.DISTRICT]["vintage"]) == ("0611", 2024)
    assert conn.asked[sql.AWARDS]["years"] == [2025, 2026]


def test_an_older_congress_leaves_awards_out_and_warns_about_a_borrowed_map() -> None:
    figure = {"metric_id": "median_household_income", "unit": "dollars", "value": Decimal(90000), "margin_of_error": None, "release_year": 2022,
              "period_start": dt.date(2018, 1, 1), "period_end": dt.date(2022, 12, 31), "district_geoid": "0612", "boundary_vintage": 2019}
    conn = _conn(_seat(117, district=12), DISTRICT=[figure])
    report = build_member_report(conn, "O000001")
    assert sql.AWARDS not in conn.asked and conn.asked[sql.DISTRICT]["vintage"] == 2021
    notes = " ".join(report["notes"])
    assert "2019 map" in notes and "today's district map" in notes
    text = render_markdown(report)
    assert "| median household income | $90,000 | 2018-2022 |" in text


def test_a_senator_has_no_district_and_missing_money_is_not_zero() -> None:
    money = {"cycle": 2024, "fec_candidate_id": "S1", "total_receipts": None, "individual_contributions": Decimal(5), "pac_contributions": Decimal(0),
             "candidate_contributions": None, "total_disbursements": Decimal(1), "cash_on_hand_end": None}
    conn = _conn(_seat(119, "senate", "OH", 0), FINANCE=[money])
    text = render_markdown(build_member_report(conn, "O000001"))
    assert sql.DISTRICT not in conn.asked
    assert "# Ann One (D, OH)" in text
    assert "| 2024 | S1 | not reported | $5 | $0 | $1 |" in text
    assert "Nothing here shows that one caused another" in text


def test_every_member_lookup_is_by_id() -> None:
    for name, statement in vars(sql).items():
        if name.isupper() and isinstance(statement, str) and name not in {"LOADED", "PERSON", "DISTRICT", "AWARDS"}:
            assert "person_id = %(person)s" in statement, name
