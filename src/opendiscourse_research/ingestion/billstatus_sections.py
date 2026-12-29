"""Typed rows for the BILLSTATUS sections promoted out of the full record (Story 9.5b).

Each function reads one section of a ``<bill>`` element and returns dictionaries ready for the
matching ``core.bill_*`` table. The full record (``billstatus_record``) keeps everything; these
are the parts modelled so far: CRS summaries, enacted laws, related bills and amendments.
Dates and timestamps stay as the source's ISO text; the upsert SQL casts them.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import yaml

LAW_ERRORS_PATH = Path(__file__).resolve().parents[3] / "inventory" / "bill_law_errors.yaml"


@cache
def _law_errors() -> frozenset[tuple[str, str]]:
    listed = yaml.safe_load(LAW_ERRORS_PATH.read_text(encoding="utf-8"))["errors"]
    return frozenset((one["bill"], one["law"]) for one in listed)


def law_named_in_error(congress: Any, bill_type: str, bill_number: Any, law_number: str | None) -> bool:
    """Whether the publisher's file of this bill names this law by mistake (reviewed list, ``inventory/bill_law_errors.yaml``)."""
    return (f"{congress}/{bill_type.lower()}/{bill_number}", law_number) in _law_errors()


def _clean(value: str | None) -> str | None:
    """Stripped text, or None when blank."""
    return value.strip() if value and value.strip() else None


def _first(element: ElementTree.Element, *paths: str) -> str | None:
    """The first non-blank text among ``paths`` (an XML element repeats scalars in a few files)."""
    for path in paths:
        if text := _clean(element.findtext(path)):
            return text
    return None


def summaries(bill: ElementTree.Element, member: str | None) -> list[dict[str, Any]]:
    """CRS summaries: ``summaries/summary``, or ``summaries/billSummaries/item`` in 13 old-style files."""
    items = bill.findall("./summaries/summary") or bill.findall("./summaries/billSummaries/item")
    return [
        {
            "version_code": _first(item, "versionCode"),
            "action_date": _first(item, "actionDate"),
            "action_description": _first(item, "actionDesc", "name"),
            "update_date": _first(item, "updateDate"),
            "text": _first(item, "text", "cdata/text"),
            "source_ordinal": ordinal,
            "source_member": member,
        }
        for ordinal, item in enumerate(items, start=1)
    ]


def laws(bill: ElementTree.Element, member: str | None) -> list[dict[str, Any]]:
    """Public and private laws the bill became (``laws/item``: type and number)."""
    return [
        {
            "law_type": _first(item, "type"),
            "law_number": _first(item, "number"),
            "source_ordinal": ordinal,
            "source_member": member,
        }
        for ordinal, item in enumerate(bill.findall("./laws/item"), start=1)
        if _first(item, "number")
    ]


def related_bills(bill: ElementTree.Element, member: str | None) -> list[dict[str, Any]]:
    """Bills CRS relates to this one, with each relationship (identical, related, procedural...)."""
    rows = []
    for ordinal, item in enumerate(bill.findall("./relatedBills/item"), start=1):
        number = _first(item, "number")
        congress = _first(item, "congress")
        bill_type = _first(item, "type")
        if not (number and congress and bill_type):
            continue
        rows.append(
            {
                "related_congress": int(congress),
                # lower case, like core.bill.bill_type, so the two join
                "related_bill_type": bill_type.lower(),
                "related_bill_number": number,
                "title": _first(item, "title", "latestTitle"),
                "latest_action_date": _first(item, "latestAction/actionDate"),
                "latest_action_text": _first(item, "latestAction/text"),
                "relationships": [
                    {"type": _first(rel, "type"), "identified_by": _first(rel, "identifiedBy")}
                    for rel in item.findall("./relationshipDetails/item")
                ],
                "source_ordinal": ordinal,
                "source_member": member,
            }
        )
    return rows


def amendments(bill: ElementTree.Element, member: str | None) -> list[dict[str, Any]]:
    """Amendments to the bill, keyed by their own congress, type (HAMDT/SAMDT) and number.

    The sponsor is kept by BioGuide id only (people join on BioGuide, never on the name).
    ``actions`` and ``cosponsors`` are the lines under the amendment. The file only counts its text versions.
    """
    rows = []
    for ordinal, item in enumerate(bill.findall("./amendments/amendment"), start=1):
        number = _first(item, "number")
        congress = _first(item, "congress")
        amendment_type = _first(item, "type")
        if not (number and congress and amendment_type):
            continue
        amended = item.find("./amendedAmendment")
        rows.append(
            {
                "amendment_congress": int(congress),
                "amendment_type": amendment_type,
                "amendment_number": number,
                "chamber": _first(item, "chamber"),
                "purpose": _first(item, "purpose"),
                "description": _first(item, "description"),
                "submitted_at": _first(item, "submittedDate"),
                "proposed_at": _first(item, "proposedDate"),
                "update_date": _first(item, "updateDate"),
                "latest_action_date": _first(item, "latestAction/actionDate"),
                "latest_action_text": _first(item, "latestAction/text"),
                "sponsor_bioguide_id": _first(
                    item, "./sponsors/item/bioguideId", "./sponsors/item/identifiers/bioguideId"
                ),
                "metadata": (
                    {
                        "amended_amendment": {
                            "congress": _first(amended, "congress"),
                            "type": _first(amended, "type"),
                            "number": _first(amended, "number"),
                        }
                    }
                    if amended is not None and _first(amended, "number")
                    else {}
                ),
                "actions": _amendment_actions(item),
                "cosponsors": _amendment_cosponsors(item),
                "source_ordinal": ordinal,
                "source_member": member,
            }
        )
    return rows


def _amendment_actions(amendment: ElementTree.Element) -> list[dict[str, Any]]:
    """One row for each roll call of an action, or one for an action without any, as for older amendments."""
    rows = []
    for item in amendment.findall("./actions/actions/item"):
        committees = [*item.findall("./committee"), *item.findall("./committees/item")]
        codes = [code for committee in committees if (code := _first(committee, "systemCode", "name"))]
        action = {
            "action_date": _first(item, "actionDate"),
            "action_time": _first(item, "actionTime"),
            "action_code": _first(item, "actionCode"),
            "action_type": _first(item, "type"),
            "text": _first(item, "text"),
            "committee_codes": codes or None,
        }
        votes = item.findall("./recordedVotes/recordedVote")
        for vote in votes or [ElementTree.Element("recordedVote")]:
            chamber = _first(vote, "chamber")
            rows.append(
                {
                    **action,
                    "vote_chamber": chamber.lower() if chamber else None,
                    "vote_congress": _first(vote, "congress"),
                    "vote_session": _first(vote, "sessionNumber"),
                    "vote_roll": _first(vote, "rollNumber"),
                    "vote_at": _first(vote, "date"),
                }
            )
    return rows


def _amendment_cosponsors(amendment: ElementTree.Element) -> list[dict[str, Any]]:
    """Cosponsors by BioGuide id, with the name and party as printed."""
    return [
        {
            "bioguide_id": _first(item, "bioguideId", "identifiers/bioguideId"),
            "name": _first(item, "fullName"),
            "party": _first(item, "party"),
            "state": _first(item, "state"),
            "district": _first(item, "district"),
            "sponsored_on": _first(item, "sponsorshipDate"),
            "is_original": _first(item, "isOriginalCosponsor"),
            "withdrawn_on": _first(item, "sponsorshipWithdrawnDate"),
        }
        for item in amendment.findall("./cosponsors/item")
    ]


def cbo_cost_estimates(bill: ElementTree.Element, member: str | None) -> list[dict[str, Any]]:
    """CBO estimates published with a bill (``cboCostEstimates/item``)."""
    return [
        {
            "published_at": _first(item, "pubDate"),
            "title": _first(item, "title"),
            "source_url": _first(item, "url"),
            "description": _first(item, "description"),
            "source_ordinal": ordinal,
            "source_member": member,
        }
        for ordinal, item in enumerate(bill.findall("./cboCostEstimates/item"), start=1)
    ]
