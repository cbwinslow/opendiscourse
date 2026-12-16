"""Versioned roll-call vote-kind classifier (R3).

Classifies an official House or Senate roll-call question into one of seven
canonical categories so politician profiles and bill analyses never confuse a
procedural motion or amendment vote with a vote for or against final passage:

- ``passage``: final passage, veto override, conference report adoption,
  suspension-of-the-rules passage/agreement, concurring in the other chamber's
  amendment without further amendment, or adopting a resolution.
- ``amendment``: agreeing to an amendment or concurring with an amendment.
- ``procedural``: cloture, previous question, recommit/commit/refer, tabling,
  motion to proceed, adjourn, discharge, reconsider, instruct conferees,
  approving the Journal, quorum/call of the House, rulings of the Chair,
  points of order, and generic procedural motions.
- ``nomination``: confirming a presidential nomination.
- ``treaty``: resolution of ratification on a treaty.
- ``election``: Election of the Speaker or other chamber officer elections.
- ``other``: impeachment trials (Guilty/Not Guilty), blank questions, or any
  unmatched question text. Unmatched text is always reported so new phrasings
  are audited rather than silently guessed.
"""

from __future__ import annotations

VOTE_KIND_VERSION = "v1"
VOTE_KINDS = (
    "passage",
    "amendment",
    "procedural",
    "nomination",
    "treaty",
    "election",
    "other",
)

_PROCEDURAL_SUBSTRINGS = (
    "cloture",
    "previous question",
    "recommit",
    "motion to commit",
    "motion to refer",
    "motion to table",
    "motion to proceed",
    "motion to adjourn",
    "motion to discharge",
    "motion to reconsider",
    "motion to postpone",
    "motion to recess",
    "motion to dispense",
    "motion to instruct conferees",
    "motion that the committee rise",
    "motion to rise",
    "motion for attendance",
    "motion to close",
    "closing portions of the conference",
    "approving the journal",
    "call of the house",
    "call in committee",
    "call by states",
    "quorum",
    "decision of the chair",
    "ruling of the chair",
    "point of order",
    "question of consideration",
    "on consideration of",
    "will the house now consider",
    "motion to go into",
    "motion to suspend the rules and table",
    "motion to lay on the table",
)

_PROCEDURAL_EXACT = frozenset({"on the motion", "on motion"})

_AMENDMENT_SUBSTRINGS = (
    "agreeing to the amendment",
    "on the amendment",
    "with an amendment",
    "committee amendment",
    "substitute amendment",
)

_PASSAGE_EXACT = frozenset(
    {
        "on the joint resolution",
        "on the resolution",
        "on the concurrent resolution",
        "on the bill",
    }
)

_PASSAGE_SUBSTRINGS = (
    "overriding the veto",
    "objections of the president",
    "conference report",
    "suspend the rules and pass",
    "suspend the rules and agree",
    "suspend the rules and concur",
    "on agreeing to the resolution",
    "on agreeing to the joint resolution",
    "on agreeing to the concurrent resolution",
    "concur in the senate amendment",
    "concur in senate amendment",
    "concur in the house amendment",
    "concur in house amendment",
)


def classify_vote_kind(
    question: str | None,
    *,
    document_type: str | None = None,
) -> str:
    """Return the canonical ``vote_kind`` for an official roll-call question."""
    q = " ".join((question or "").lower().split())
    if not q:
        return "other"

    if q.startswith("election of "):
        return "election"

    # Procedural checks run BEFORE nomination/treaty/passage so cloture or
    # motion-to-proceed votes on a bill or nomination stay procedural.
    if q in _PROCEDURAL_EXACT or q.startswith("table ") or any(
        token in q for token in _PROCEDURAL_SUBSTRINGS
    ):
        return "procedural"

    # Amendment checks run BEFORE passage so "concur ... with an amendment"
    # and "on the amendment" are never labelled final passage.
    if any(token in q for token in _AMENDMENT_SUBSTRINGS):
        return "amendment"

    if q.startswith("on the nomination") or (
        (document_type or "").upper() == "PN" and "nomination" in q
    ):
        return "nomination"

    if "resolution of ratification" in q or "on the treaty" in q:
        return "treaty"

    if (
        q in _PASSAGE_EXACT
        or q.startswith(("on passage", "passage,"))
        or any(token in q for token in _PASSAGE_SUBSTRINGS)
    ):
        return "passage"

    return "other"
