"""Find people of ours that the publisher of the state records (OpenStates) has since joined into one.

Read-only: it writes a list, it never joins anyone. Two records are paired only when one file of
github.com/openstates/people holds both of their numbers (``id`` and ``other_identifiers``), never by name.
Each pair is then tested against our own data:

    confirmed  passes every test, and somebody read a source other than OpenStates that shows one person
    likely     passes every test, but the outside source was only matched by name and state, as the publisher does
    review     fails a test or has no outside source; the reason is given

    uv run python scripts/find_merged_people.py --people <checkout of openstates/people>
    uv run python scripts/find_merged_people.py --people <checkout> --check   # exit 1 if the list would change

``--outside`` names a CSV (``openstates_id,source,how``) of sources other than OpenStates; ``how`` is ``read`` or ``matched``.
Sources already in the list are kept. See docs/adr/0018-corrections-that-travel.md.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import yaml

LIST = Path(__file__).resolve().parents[1] / "inventory" / "corrections" / "openstates_joined_people.csv"
ERRORS = LIST.with_name("known_errors.yaml")
COLUMNS = ("state", "name", "kept_id", "joined_id", "status", "outside_source", "source_was", "reason")
GENERATION = re.compile(r"\b(jr|sr|ii|iii|iv)\b\.?", re.IGNORECASE)
#: Two seats held at once for longer than this cannot be a handover between terms.
OVERLAP_DAYS = 60

OWNERS = """SELECT external_id, person_id FROM core.person_identifier
            WHERE namespace IN ('openstates', 'ocd', 'legacy_openstates')"""
VOTES = "SELECT person_id, roll_call_id FROM fact.member_vote WHERE person_id = ANY(%(people)s)"
BIRTHDAYS = """SELECT a.birthday <> b.birthday AS differs FROM core.person a, core.person b
               WHERE a.person_id = %(a)s AND b.person_id = %(b)s"""
SEATS = """
  SELECT a.post_label AS a_seat, b.post_label AS b_seat, a.organization_type AS a_house, b.organization_type AS b_house,
         greatest(a.start_date, b.start_date) AS since
  FROM core.openstates_membership a JOIN core.openstates_membership b ON b.person_id = %(b)s
  WHERE a.person_id = %(a)s AND a.organization_type IN ('upper', 'lower', 'legislature', 'executive')
    AND b.organization_type IN ('upper', 'lower', 'legislature', 'executive')
    AND a.start_date IS NOT NULL AND b.start_date IS NOT NULL
    AND (a.organization_type, a.post_label) IS DISTINCT FROM (b.organization_type, b.post_label)
    AND least(coalesce(a.end_date, current_date), coalesce(b.end_date, current_date))
        - greatest(a.start_date, b.start_date) > %(days)s
  ORDER BY since"""


def read_person(path: Path) -> dict[str, Any] | None:
    """The numbers one publisher file holds: its own first, then those of records joined into it."""
    document = yaml.load(path.read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    if not isinstance(document, dict) or not str(document.get("id", "")).startswith("ocd-person/"):
        return None
    others = [str(entry["identifier"]) for entry in document.get("other_identifiers") or [] if entry.get("identifier")]
    return {"state": path.parts[-3].upper(), "name": str(document["name"]), "ids": [str(document["id"]), *others]}


def pairs_of(person: dict[str, Any], owners: dict[str, set[Any]]) -> list[tuple[str, Any, str, Any]]:
    """(kept number, its owner, joined number, its owner) for each further record of ours that one file covers.

    Two of our people can hold the same number, one as its own and one as a former number, so a number has a set of owners.
    """
    first: dict[Any, str] = {}
    ranked = sorted(person["ids"], key=lambda n: (n != person["ids"][0], not n.startswith("ocd-person/")))
    for shared in (False, True):  # a number that only one of them holds says best which record is meant
        for number in ranked:
            holders = owners.get(number, set())
            if (len(holders) > 1) == shared:
                for owner in sorted(holders, key=str):
                    first.setdefault(owner, number)
    if len(first) < 2:
        return []
    (kept_by, kept), *joined = sorted(first.items(), key=lambda item: ranked.index(item[1]))
    return [(kept, kept_by, number, owner) for owner, number in joined]


def objections(conn: Any, a: Any, b: Any, votes: dict[Any, set[Any]], explained: list[set[str]]) -> list[str]:
    """Reasons in our own data to doubt that two records are one person.

    ``explained``: pairs of seats that known_errors.yaml names as one wrong office or date of this person.
    """
    params = {"a": a, "b": b, "days": OVERLAP_DAYS}
    found = []
    if same := len(votes.get(a, set()) & votes.get(b, set())):
        found.append(f"both voted in {same} of the same roll calls")
    if conn.execute(BIRTHDAYS, params).fetchone()["differs"]:
        found.append("birthdays differ")
    for row in conn.execute(SEATS, params):
        seats = [f"{row['a_house']} {row['a_seat']}", f"{row['b_house']} {row['b_seat']}"]
        if set(seats) not in explained:
            found.append(f"two seats at once from {row['since']}: {seats[0]} and {seats[1]}")
            break
    return found


def carried_over(old: dict[str, dict[str, str]], seen: set[str], owners: dict[str, set[Any]]) -> list[dict[str, str]]:
    """Rows of the last list that were not found this time. None is dropped: this database may have joined the two
    already, or hold only one of them. If it holds both apart, the publisher no longer joins them, and the row waits."""
    rows = []
    for number, row in old.items():
        if number in seen:
            continue
        ours, theirs = owners.get(row["kept_id"], set()), owners.get(number, set())
        if ours and theirs and not ours & theirs:
            row = {**row, "status": "review", "reason": "the publisher no longer joins these two"}
        rows.append(row)
    return rows


def main() -> int:
    """Write the list, or with --check say whether it is out of date."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--people", type=Path, required=True, help="checkout of github.com/openstates/people")
    parser.add_argument("--outside", type=Path, help="CSV of openstates_id,source,how")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if the list would change")
    args = parser.parse_args()
    from opendiscourse_research.db import connect

    files = [p for p in args.people.glob("data/*/*/*.yml") if p.parent.name != "committees"]
    if not files:
        parser.error(f"no people files under {args.people}/data")
    with ProcessPoolExecutor(6) as pool:
        people = [p for p in pool.map(read_person, files, chunksize=400) if p]
    old = {row["joined_id"]: row for row in csv.DictReader(LIST.open(encoding="utf-8"))} if LIST.exists() else {}
    sources = {number: (row["outside_source"], row["source_was"]) for number, row in old.items() if row["outside_source"]}
    if args.outside:
        sources |= {r["openstates_id"]: (r["source"], r["how"]) for r in csv.DictReader(args.outside.open(encoding="utf-8"))}
    explained: dict[str, list[set[str]]] = defaultdict(list)
    for error in yaml.safe_load(ERRORS.read_text(encoding="utf-8"))["errors"]:
        explained[error["record"]].append(set(error.get("explains_seats") or ()))
    rows = []
    with connect() as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        owners: dict[str, set[Any]] = defaultdict(set)
        for row in conn.execute(OWNERS):
            owners[row["external_id"]].add(row["person_id"])
        found = [(person, *pair) for person in people for pair in pairs_of(person, owners)]
        votes: dict[Any, set[Any]] = defaultdict(set)
        conn.execute("SET LOCAL enable_seqscan = off")  # a few hundred people out of 47 million votes
        for vote in conn.execute(VOTES, {"people": list({p for _, _, a, _, b in found for p in (a, b)})}):
            votes[vote["person_id"]].add(vote["roll_call_id"])
        for person, kept, kept_by, joined, joined_by in found:
            reasons = objections(conn, kept_by, joined_by, votes, explained.get(kept, []))
            if kept == joined:
                reasons.append("both records hold only this number")
            source, how = sources.get(joined) or sources.get(kept) or ("", "")
            if not source:
                reasons.append("no outside source yet")
            if GENERATION.search(person["name"]) and how != "read":
                reasons.append("the name carries Jr., Sr. or a number: rule out a parent or child")
            status = "review" if reasons else "confirmed" if how == "read" else "likely"
            rows.append(
                dict(zip(COLUMNS, (person["state"], person["name"], kept, joined, status, source, how, "; ".join(reasons))))
            )
    rows += carried_over(old, {row["joined_id"] for row in rows}, owners)
    rows.sort(key=lambda r: (r["state"], r["name"], r["joined_id"]))
    text = io.StringIO()
    writer = csv.DictWriter(text, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    people_found = defaultdict(set)
    for row in rows:
        people_found[row["status"]].add(row["kept_id"])
    print({status: len(ids) for status, ids in people_found.items()}, "people;", dict(Counter(r["status"] for r in rows)), "records")
    if args.check:
        return int(not LIST.exists() or LIST.read_text(encoding="utf-8") != text.getvalue())
    LIST.parent.mkdir(exist_ok=True)
    LIST.write_text(text.getvalue(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
