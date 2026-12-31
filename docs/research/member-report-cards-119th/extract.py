"""Extract the approved member report card for the 119th Congress.

Reads the live database (read-only) and writes two files beside this script:

- data.csv: one row per member card (chamber), one column per approved measure.
- medians.csv: the approved peer medians printed on the cards, by measure, chamber and party.

The measures and their rules are in ../2026-12-29-member-report-card-measures.md. Money measures cover the
2024 election cycle (the closed cycle reported on the card); they are absent when a member had none.

    uv run --extra study python docs/research/member-report-cards-119th/extract.py
"""

from __future__ import annotations

import csv
from pathlib import Path

from opendiscourse_research import studykit as kit

HERE = Path(__file__).parent
MEASURES = (
    "votes_missed",
    "voted_with_party",
    "bills_introduced",
    "bills_left_committee",
    "bills_passed_a_chamber",
    "bills_became_law",
    "own_bills_with_other_party_cosponsor",
    "cosponsored_bills_of_other_party",
    "left_right_position",
    "money_from_people",
    "money_from_pacs",
    "money_from_party",
    "money_from_candidate",
)


def main() -> None:
    with kit.read_only(seconds=90) as db:
        cards = list(
            db.execute(
                """select c.person_id::text, o.bioguide_id, c.full_name, c.chamber, c.party, c.state,
                          c.measure, c.value
                   from mart.mart_member_report_card c
                   left join mart.mart_member_overview o using (person_id)
                   where c.congress = 119
                   order by c.chamber, c.party, c.state, c.full_name"""
            )
        )
        medians = list(
            db.execute(
                """select distinct measure, chamber, party, peer_median, peer_members
                   from mart.mart_member_report_card
                   where congress = 119 and peer_median is not null
                   order by measure, chamber, party"""
            )
        )

    people: dict[tuple[str, str], dict[str, str]] = {}
    for person_id, bioguide, name, chamber, party, state, measure, value in cards:
        if measure not in MEASURES:
            raise SystemExit(f"unexpected measure {measure}")
        key = (person_id, chamber)
        row = people.setdefault(
            key,
            {
                "bioguide_id": bioguide or "",
                "person_id": person_id,
                "full_name": name,
                "chamber": chamber,
                "party": party,
                "state": state,
            },
        )
        row[measure] = "" if value is None else str(value)

    columns = ["bioguide_id", "person_id", "full_name", "chamber", "party", "state", *MEASURES]
    with (HERE / "data.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(people.values(), key=lambda r: (r["chamber"], r["party"], r["state"], r["full_name"])))
    with (HERE / "medians.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["measure", "chamber", "party", "peer_median", "peer_members"])
        for measure, chamber, party, median, members in medians:
            writer.writerow([measure, chamber, party, "" if median is None else str(median), members])
    print(f"{len(people)} cards ({len({k[0] for k in people})} people), {len(cards)} measure rows, {len(medians)} medians")


if __name__ == "__main__":
    main()
