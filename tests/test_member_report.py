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


def test_the_card_shows_counts_beside_the_middle_member_and_says_why_not() -> None:
    def row(measure: str, unit: str, value: Any, **more: Any) -> dict[str, Any]:
        return {"measure": measure, "unit": unit, "value": value, "numerator": None, "denominator": None, "peer_median": None, "peer_members": None, "comparison": "compared",
                "fec_candidate_id": None, "election_cycle": None, "reliability_tier": "established", "metric_version": "v1", **more}

    conn = _conn(_seat(118), CARD=[
        row("votes_missed", "share", Decimal("0.05"), numerator=Decimal(60), denominator=Decimal(1200), peer_median=Decimal("0.026"), peer_members=219),
        row("bills_became_law", "count", Decimal(0), numerator=Decimal(0), peer_median=Decimal(0), peer_members=219),
        row("voted_with_party", "share", None, comparison="not_applicable"),
        row("own_bills_with_other_party_cosponsor", "share", Decimal("0.5"), numerator=Decimal(1), denominator=Decimal(2), comparison="too_few"),
        row("money_from_pacs", "share", Decimal("0.4"), numerator=Decimal(400000), denominator=Decimal(1000000), peer_median=Decimal("0.35"), peer_members=200, fec_candidate_id="H1", election_cycle=2022)])
    report = build_member_report(conn, "O000001")
    assert (conn.asked[sql.CARD]["congress"], conn.asked[sql.CARD]["chamber"]) == (118, "house")
    text = render_markdown(report)
    assert "| Votes missed | 5.0% (60 of 1,200) | 2.6% (219 members) | established |" in text
    assert "| Own bills that became law | 0 | 0 (219 members) | established |" in text
    assert "does not apply: neither Democrat nor Republican" in text and "| 50.0% (1 of 2) | too few to compare |" in text
    assert "Campaign money from PACs, 2022 election, H1 | 40.0% ($400,000 of $1,000,000) | 35.0% (200 members)" in text
    assert "build-marts --select mart_member_report_card" in render_markdown(build_member_report(_conn(_seat(118)), "O000001"))


def test_the_proxy_note_is_printed_only_where_it_applied() -> None:
    row = {"measure": "bills_introduced", "unit": "count", "value": Decimal(3), "numerator": Decimal(3), "denominator": None, "peer_median": None, "peer_members": None,
           "comparison": "part_term", "fec_candidate_id": None, "election_cycle": None, "reliability_tier": "established", "metric_version": "v1"}
    shown = {(c, h): "by proxy" in render_markdown(build_member_report(_conn(_seat(c, h), CARD=[row]), "O000001")) for c in (115, 116, 117, 118) for h in ("house", "senate")}
    assert {seat for seat, printed in shown.items() if printed} == {(116, "house"), (117, "house")}


def test_reports_that_may_mean_an_earlier_law_are_counted_beside_the_client() -> None:
    row = {"client_name": "Acme", "filings": 9, "bills_named": 2, "may_mean_an_earlier_law": 7, "first_year": 2023, "last_year": 2024}
    page = render_markdown(build_member_report(_conn(_seat(118), LOBBYING=[row]), "O000001"))
    assert "| Acme | 9 | 2 | 7 | 2023 | 2024 |" in page and "May mean an earlier law" in page and "do not say which Congress" in page


@pytest.mark.parametrize("error", ["UndefinedTable", "UndefinedColumn"])  # never built, or built before a column was added
def test_a_view_that_is_not_built_is_named_with_the_command_that_builds_it(monkeypatch: pytest.MonkeyPatch, error: str) -> None:
    import contextlib

    import psycopg
    from typer.testing import CliRunner

    from opendiscourse_research import cli

    def missing(*_: Any) -> None:
        raise getattr(psycopg.errors, error)('relation "mart.mart_member_report_card" does not exist')

    monkeypatch.setattr(cli, "connect", lambda: contextlib.nullcontext())
    monkeypatch.setattr("opendiscourse_research.member_report.build_member_report", missing)
    result = CliRunner().invoke(cli.app, ["member-report", "O000001"])
    assert result.exit_code == 1 and "build-marts" in result.output
