"""Everything the database holds about one public law, on one page: steps, votes, lobbying, Code sections, rules and cost estimates.

A law is found by its number only. Records are shown side by side; the dossier draws no conclusion from them. A section that
cannot be read says so with the reason, and is never shown as empty.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import psycopg
from psycopg import Connection

from .member_report import _table
from .repositories import law_dossier as sql
from .web.queries import congress_gov_bill_url, get_law_effects

BASE_NOTES = (
    "Votes, lobbying and rules are listed side by side. Nothing here shows that one caused another.",
    "Read the title at the time of each vote. A bill can pass a chamber with one text and become law with another, so an early vote may be about something else.",
    "Lobbying reports name bills in free text. A report covers all its issues together, so no amount of money can be given for one bill.",
    "Federal spending under a law is not included. Award records carry codes for emergency funds, but nothing here ties a code to the law that provided it.",
)


def _section(conn: Connection, problems: dict[str, str], name: str, read: Callable[[], Any], empty: Any) -> Any:
    """Read one section in a savepoint; on failure keep the reason, so that the page does not pass a gap off as nothing found."""
    try:
        with conn.transaction():
            return read()
    except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn) as exc:
        problems[name] = f"{exc.diag.message_primary}. Build the report views with `research-db build-marts`, then retry."
    except psycopg.errors.QueryCanceled:
        problems[name] = "The database was too busy to answer in time. Try again later."
    return empty


def _votes(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """One entry for each passage vote with its parties, and how many votes of each other kind there were."""
    passage: dict[Any, dict[str, Any]] = {}
    others: dict[str, int] = {}
    for row in rows:
        if row["vote_kind"] != "passage":
            kind = row["vote_kind"] or "not classified"
            others[kind] = others.get(kind, 0) + 1
            continue
        vote = passage.setdefault(row["roll_call_id"], {k: row[k] for k in ("chamber", "voted_on", "question", "result", "yea_total", "nay_total", "roll_call", "title_then")} | {"parties": []})
        if row["party"] is not None:
            vote["parties"].append({k: row[k] for k in ("party", "yes", "no", "other")})
    for vote in passage.values():
        counted = (sum(p["yes"] for p in vote["parties"]), sum(p["no"] for p in vote["parties"]))
        vote["members_match_total"] = counted == (vote["yea_total"], vote["nay_total"])
    return list(passage.values()), others


def build_law_dossier(conn: Connection, law_number: str, limit: int = 25) -> dict[str, Any]:
    """Collect every section for one public law, for example ``111-148``."""
    law = law_number.strip()
    if not re.fullmatch(r"[1-9]\d{0,2}-[1-9]\d{0,3}", law):
        raise ValueError("give a public law as its Congress and number, for example 111-148")
    bills = conn.execute(sql.BILLS, {"law": law}).fetchall()
    if len(bills) > 1:
        named = ", ".join(f"{b['bill_type']} {b['bill_number']}" for b in bills)
        raise LookupError(f"Public Law {law} is recorded for more than one bill ({named}); this must be corrected in core.bill_law first")
    problems: dict[str, str] = {}
    notes = list(BASE_NOTES)
    dossier: dict[str, Any] = {"law_number": law, "bill": None, "sponsors": [], "steps": [], "passage_votes": [], "other_votes": {}, "lobbying": None, "lobbying_clients": [], "cost_estimates": []}
    if bills:
        bill = dict(bills[0])
        key = {"bill": bill["bill_id"], "limit": limit}
        bill["url"] = congress_gov_bill_url(int(bill["congress"]), bill["bill_type"].lower(), bill["bill_number"])

        def rows(statement: str) -> Callable[[], list[dict[str, Any]]]:
            return lambda: conn.execute(statement, key).fetchall()

        passage, others = _votes(_section(conn, problems, "votes", rows(sql.VOTES), []))
        lobbying = _section(conn, problems, "lobbying", rows(sql.LOBBYING), [])
        dossier |= {
            "bill": bill, "sponsors": _section(conn, problems, "sponsors", rows(sql.SPONSORS), []), "steps": _section(conn, problems, "steps", rows(sql.STEPS), []),
            "passage_votes": passage, "other_votes": others, "lobbying": lobbying[0] if lobbying else None,
            "lobbying_clients": _section(conn, problems, "lobbying", rows(sql.CLIENTS), []),
            "cost_estimates": _section(conn, problems, "cost_estimates", rows(sql.COST_ESTIMATES), []),
        }
        if lobbying and lobbying[0]["reports"] and not lobbying[0]["doubt_checked"]:
            notes.append("The lobbying table was built by older code that does not mark doubtful links: a report can name a bill number of another Congress.")
    else:
        notes.append(f"No bill in the database is recorded as Public Law {law}. Bills are held from the 93rd Congress (1973), so an older law has no votes, lobbying or steps here; for a newer one, check the number.")
    effects = _section(conn, problems, "effects", lambda: get_law_effects(conn, law, limit=limit), None)  # type: ignore[arg-type]
    if not bills and not (effects and (effects["sections"] or effects["regulations"])) and "effects" not in problems:
        raise LookupError(f"nothing in the database names Public Law {law}")
    return dossier | {"effects": effects, "problems": problems, "notes": notes + (list(effects["notes"]) if effects else [])}


def _part(dossier: dict[str, Any], name: str, title: str, lines: Callable[[], list[str]]) -> list[str]:
    problem = dossier["problems"].get(name)
    return [f"## {title}", "", *([f"**Could not be read:** {problem}", ""] if problem else lines())]


def render_markdown(dossier: dict[str, Any]) -> str:
    """The dossier as Markdown."""
    bill, effects = dossier["bill"], dossier["effects"]
    out = [f"# Public Law {dossier['law_number']}", ""]
    if bill:
        sponsors = {s["role"]: s for s in dossier["sponsors"]}
        out += [str(bill["title"]), "", f"- Bill: {bill['bill_type'].upper()} {bill['bill_number']}, {bill['congress']}th Congress, introduced {bill['introduced_date']}. {bill['url']}"]
        if "sponsors" in dossier["problems"]:
            out += [f"- Sponsors could not be read: {dossier['problems']['sponsors']}"]
        else:
            out += [f"- Sponsor: {(sponsors.get('sponsor') or {}).get('name') or 'not recorded'}; cosponsors: {(sponsors.get('cosponsor') or {}).get('members', 0)}"]
        out.append("")
        out += _part(dossier, "steps", "Passage and signature", lambda: _table(dossier["steps"], [("day", "Date", ""), ("description", "Step", "")], "No step with an official code is recorded."))

        def votes() -> list[str]:
            lines = _table([v | {"count": f"{v['yea_total']}-{v['nay_total']}"} for v in dossier["passage_votes"]],
                           [("voted_on", "Date", ""), ("chamber", "Chamber", ""), ("question", "Question", ""), ("title_then", "Title at the time", ""), ("count", "Yes-No", ""), ("result", "Result", ""), ("roll_call", "Roll call", "")],
                           "No recorded vote on passage. A chamber can agree by voice vote, which names nobody: see the steps above.")
            for vote in dossier["passage_votes"]:
                lines += [f"**{vote['voted_on']}, {vote['chamber']}, {vote['question']}**", "", *_table(vote["parties"], [("party", "Party", ""), ("yes", "Yes", ""), ("no", "No", ""), ("other", "Other or not voting", "")], "No member's vote is held.")]
                if not vote["members_match_total"]:
                    lines += ["The members' votes held do not add up to the published total.", ""]
            if dossier["other_votes"]:
                lines += ["Other recorded votes on this bill: " + ", ".join(f"{n} {kind}" for kind, n in sorted(dossier["other_votes"].items())) + ".", ""]
            return lines

        out += _part(dossier, "votes", "Recorded votes on passage, by party", votes)

        def lobbying() -> list[str]:
            total = dossier["lobbying"]
            if not total or not total["reports"]:
                return ["No lobbying report in the database names this bill.", ""]
            doubt = f" {total['doubtful_reports']:,} of them may mean an earlier law with the same bill number." if total["doubtful_reports"] else ""
            return [f"{total['reports']:,} reports name this bill, for {total['clients']:,} clients of {total['firms']:,} firms, {total['first_year']} to {total['last_year']}.{doubt}", "",
                    *_table(dossier["lobbying_clients"], [("name", "Clients with the most reports", ""), ("reports", "Reports", ""), ("first_year", "First year", ""), ("last_year", "Last year", "")])]

        out += _part(dossier, "lobbying", "Lobbying", lobbying)
        out += _part(dossier, "cost_estimates", "Cost estimates of the Congressional Budget Office", lambda: _table(
            dossier["cost_estimates"], [("published_on", "Date", ""), ("description", "About", ""), ("source_url", "Address", "")], "Congress.gov lists none for this bill."))

    def code() -> list[str]:
        named = [s | {"place": f"{s['usc_title']} U.S.C. {s['usc_section']}" if s["usc_title"] else s["usc_identifier"], "how": {"wrote": "named in the credit", "parent_act": "part of an act it belongs to"}.get(s["role"], s["role"])} for s in effects["sections"]]
        return [f"{len(named):,} sections name this law in their source credit.", "", *_table(named, [("place", "Section", ""), ("heading", "Heading", ""), ("how", "Link", ""), ("statute_page", "Statutes at Large", "")])] if named else ["No section of the current Code names this law.", ""]

    def rules() -> list[str]:
        columns = [("cfr_title", "CFR title", ""), ("cfr_part", "Part", ""), ("heading", "Heading", ""), ("first_edition", "First edition", ""), ("last_edition", "Last edition", "")]
        total = effects["rule_totals"]
        return ["### Regulations that name the law as their authority", "", *_table(effects["regulations"], columns, "None."),
                "### Regulations that cite a section the law created", "", *_table(effects["regulations_by_section"], columns, "None."),
                "### Newest rules", "", f"{total['documents']:,} documents since 1994, {total['final_rules']:,} of them final rules.", "",
                *_table(effects["rules"], [("publication_date", "Date", ""), ("document_type", "Kind", ""), ("title", "Title", ""), ("html_url", "Address", "")], "None.")]

    out += _part(dossier, "effects", "Sections of the U.S. Code", code)
    if effects:
        out += _part(dossier, "effects", "Regulations and rules", rules)
    return "\n".join([*out, "## Limits", "", *(f"- {note}" for note in dossier["notes"]), ""])
