"""One report on one member of Congress: votes, bills, committees, money, lobbying and the district.

The member is found by BioGuide id only. Items are shown side by side; the report draws no conclusion from them.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Any

from psycopg import Connection

from .ingestion.usaspending import STATE_ABBREV_TO_FIPS as STATE_FIPS
from .repositories import member_report as sql

CURRENT_CONGRESS = 119
CURRENT_MAP = 2024


def _map_year(congress: int) -> int:
    """The boundary vintage of a Congress as the warehouse numbers it."""
    return CURRENT_MAP if congress == CURRENT_CONGRESS else 1789 + 2 * (congress - 1)


def build_member_report(conn: Connection, bioguide: str, congress: int | None = None, limit: int = 15) -> dict[str, Any]:
    """Collect every section for one member; ``congress`` defaults to the latest one they served in."""
    if not re.fullmatch(r"[A-Z]\d{6}", bioguide):
        raise ValueError("give a BioGuide id such as P000197 (one letter and six digits), not a name")
    person = conn.execute(sql.PERSON, (bioguide,)).fetchone()
    if person is None:
        raise LookupError(f"no member with BioGuide id {bioguide} is in the database")
    key = {"person": person["person_id"], "limit": limit}
    service = conn.execute(sql.SERVICE, key).fetchall()
    if not service:
        raise LookupError(f"{bioguide} has no recorded House or Senate service in the database")
    served = [row["congress"] for row in service]
    congress = congress or served[0]
    if congress not in served:
        raise LookupError(f"{bioguide} did not serve in the {congress}th Congress; served in {', '.join(map(str, sorted(set(served))))}")
    seat = next(row for row in service if row["congress"] == congress)
    elected = 1786 + 2 * congress
    key |= {"congress": congress, "cycles": [elected, elected + 2]}

    def rows(statement: str, **extra: Any) -> list[dict[str, Any]]:
        return conn.execute(statement, {**key, **extra}).fetchall()

    notes = [
        "Votes, money and lobbying are listed side by side. Nothing here shows that one caused another.",
        "Lobbying filings name bills in free text. A client appears because a filing names a bill this member sponsored, not because it contacted them.",
        "Stock trades come from electronically filed House reports only. Scanned paper forms, Senate reports and reports that could not be tied to exactly one member are missing, so no trades listed does not mean none were made.",
        "Trade amounts are the ranges the House publishes. A trade by a spouse or child is marked as theirs.",
        "Committees are today's assignments only; past assignments are not in the database.",
    ]
    district: list[dict[str, Any]] = []
    awards: list[dict[str, Any]] = []
    if seat["chamber"] == "house" and seat["state"] in STATE_FIPS:
        geoid = f"{STATE_FIPS[seat['state']]}{seat['district'] or 0:02d}"
        wanted = _map_year(congress)
        district = rows(sql.DISTRICT, geoid=geoid, vintage=wanted)
        if not district:
            notes.append(f"No district survey figures exist for the {congress}th Congress's map.")
        elif district[0]["boundary_vintage"] != wanted:
            notes.append(f"District figures use the {district[0]['boundary_vintage']} map; none are published on the {congress}th Congress's own map, so check for redistricting.")
        if congress == CURRENT_CONGRESS:
            awards = rows(sql.AWARDS, geoid=geoid, years=[elected + 1, elected + 2])
        else:
            notes.append("Federal award totals are published on today's district map, so they are shown only for the current Congress.")
    loaded = conn.execute(sql.LOADED).fetchone() or {}
    notes.append(f"Lobbying filings loaded so far: {loaded.get('filings') or 0:,}, for {loaded.get('first_year')} to {loaded.get('last_year')}.")
    return {
        "member": dict(person), "congress": congress, "seat": seat, "service": service,
        "voting": rows(sql.VOTING), "key_votes": rows(sql.KEY_VOTES),
        "bill_counts": rows(sql.BILL_COUNTS), "sponsored_bills": rows(sql.SPONSORED), "committees": rows(sql.COMMITTEES),
        "campaign_finance": rows(sql.FINANCE), "top_pacs": rows(sql.PACS), "pac_cycles": key["cycles"], "outside_spending": rows(sql.OUTSIDE),
        "lobbying_on_sponsored_bills": rows(sql.LOBBYING), "district": district, "district_awards": awards, "notes": notes,
        "trade_years": rows(sql.TRADE_YEARS),
        "trades": rows(sql.TRADES, start=date(elected + 1, 1, 3), end=date(elected + 3, 1, 3)),
    }


def _show(value: Any, kind: str = "") -> str:
    if value is None:
        return "not reported"
    if kind == "$":
        return f"${value:,.0f}"
    if kind == "%":
        return f"{float(value) * 100:.1f}%"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (float, Decimal)):
        return f"{float(value):,.1f}"
    return " ".join(str(value).split()).replace("|", "/")


def _table(rows: list[dict[str, Any]], columns: list[tuple[str, str, str]], empty: str = "Nothing in the database.") -> list[str]:
    if not rows:
        return [empty, ""]
    out = ["| " + " | ".join(label for _, label, _ in columns) + " |", "|" + "---|" * len(columns)]
    out += ["| " + " | ".join(_show(row[name], kind) for name, _, kind in columns) + " |" for row in rows]
    return [*out, ""]


def _bill(row: dict[str, Any]) -> str:
    return f"{row['bill_type'] or ''} {row['bill_number'] or ''}".strip().upper() or "no bill"


def render_markdown(report: dict[str, Any]) -> str:
    """The report as Markdown."""
    member, seat, congress = report["member"], report["seat"], report["congress"]
    place = seat["state"] + (f"-{seat['district']}" if seat["chamber"] == "house" else "")
    votes = [{**row, "bill": _bill(row), "about": row["bill_title"] or row["question"]} for row in report["key_votes"]]
    bills = [{**row, "bill": _bill(row)} for row in report["sponsored_bills"]]
    district = [{**row, "metric": row["metric_id"].replace("_", " "), "shown": _show(row["value"], {"dollars": "$", "percent": "%"}.get(row["unit"], ""))
                 if row["unit"] != "count" else f"{row['value']:,.0f}", "years": f"{row['period_start']:%Y}-{row['period_end']:%Y}"} for row in report["district"]]
    first, last = report["pac_cycles"]
    out = [
        f"# {member['full_name']} ({seat['party']}, {place})", "",
        f"BioGuide {member['bioguide_id']}. Details below are for Congress {congress} ({1787 + 2 * congress}-{1788 + 2 * congress}).", "",
        "## Voting record", "",
        *_table(report["voting"], [("congress", "Congress", ""), ("chamber", "Chamber", ""), ("total_recorded_votes", "Votes", ""), ("attendance_rate", "Voted", "%"),
                                   ("yea_votes", "Yes", ""), ("nay_votes", "No", ""), ("party_agreement_rate", "With own party", "%")]),
        f"## Latest votes on passing bills, Congress {congress}", "",
        *_table(votes, [("voted_on", "Date", ""), ("bill", "Bill", ""), ("about", "About", ""), ("position", "Voted", ""), ("result", "Result", "")]),
        "## Bills", "",
        *_table(report["bill_counts"], [("congress", "Congress", ""), ("bills_sponsored", "Sponsored", ""), ("bills_cosponsored", "Cosponsored", ""), ("sponsored_enacted_laws", "Sponsored, became law", "")]),
        f"### Sponsored in Congress {congress}", "",
        *_table(bills, [("bill", "Bill", ""), ("title", "Title", ""), ("introduced_date", "Introduced", ""), ("cosponsor_count", "Cosponsors", ""), ("is_enacted_law", "Law", "")]),
        "## Committees today", "",
        *_table(report["committees"], [("committee_name", "Committee", ""), ("committee_kind", "Kind", ""), ("committee_title", "Role", "")]),
        "## Campaign money", "",
        *_table(report["campaign_finance"], [("cycle", "Election", ""), ("fec_candidate_id", "FEC id", ""), ("total_receipts", "Raised", "$"), ("individual_contributions", "From people", "$"),
                                             ("pac_contributions", "From PACs", "$"), ("total_disbursements", "Spent", "$")]),
        f"### Largest PAC givers, {first} and {last} elections", "",
        *_table(report["top_pacs"], [("committee_name", "PAC", ""), ("connected_org_name", "Connected organization", ""), ("contributed", "Gave", "$")]),
        "### Spending by outside groups", "",
        *_table(report["outside_spending"], [("cycle", "Election", ""), ("spent_supporting", "For the member", "$"), ("spent_opposing", "Against the member", "$")]),
        "## Stock trades reported to the House", "",
        *_table(report["trade_years"], [("filing_year", "Year filed", ""), ("trades", "Trades", ""), ("purchases", "Bought", ""), ("sales", "Sold", ""), ("reported_after_45_days", "Filed over 45 days after the trade", "")], "None in the database; see the notes."),
        f"### Latest trades, Congress {congress}", "",
        *_table(report["trades"], [("traded_on", "Traded", ""), ("filed_on", "Filed", ""), ("owner", "Owner", ""), ("transaction_type", "Kind", ""), ("asset", "Asset", ""), ("amount_text", "Amount range", "")]),
        f"## Who lobbied on bills this member sponsored, Congress {congress}", "",
        *_table(report["lobbying_on_sponsored_bills"], [("client_name", "Client", ""), ("filings", "Filings", ""), ("bills_named", "Bills named", ""), ("first_year", "From", ""), ("last_year", "To", "")]),
        "## The district", "",
        *_table(district, [("metric", "Measure", ""), ("shown", "Value", ""), ("years", "Survey years", "")], "Not a House seat, or no figures for this map."),
        "### Federal awards spent in the district", "",
        *_table(report["district_awards"], [("fiscal_year", "Fiscal year", ""), ("award_group", "Kind", ""), ("obligated_amount", "Amount", "$")], "Not shown; see the notes."),
        "## Read this before using the report", "", *[f"- {note}" for note in report["notes"]], "",
        "Sources: House Clerk, Senate.gov, Voteview (House votes 1990-2002, seats and parties), Congress.gov, GovInfo, FEC, Senate LDA, Census ACS, USAspending.", "",
    ]
    return "\n".join(out)
