"""Unit tests for the versioned roll-call vote-kind classifier (R3)."""

from __future__ import annotations

import pytest

from opendiscourse_research.ingestion.vote_kind import (
    VOTE_KIND_VERSION,
    VOTE_KINDS,
    classify_vote_kind,
)


@pytest.mark.parametrize(
    ("question", "document_type", "expected"),
    [
        # Passage
        ("On Passage", None, "passage"),
        ("On Passage of the Bill", "H.R.", "passage"),
        ("On Agreeing to the Resolution", None, "passage"),
        ("On Agreeing to the Resolution, as Amended", None, "passage"),
        ("On Motion to Suspend the Rules and Pass", None, "passage"),
        ("On Motion to Suspend the Rules and Pass, as Amended", None, "passage"),
        ("On Motion to Suspend the Rules and Agree", None, "passage"),
        ("On Agreeing to the Conference Report", None, "passage"),
        ("On the Conference Report", "H.R.", "passage"),
        ("On the Joint Resolution", "S.J.Res.", "passage"),
        ("On the Resolution", "S.Res.", "passage"),
        ("On the Concurrent Resolution", "S.Con.Res.", "passage"),
        ("On Overriding the Veto", "H.R.", "passage"),
        ("Passage, Objections of the President Not Withstanding", None, "passage"),
        ("On Motion to Concur in the Senate Amendment", None, "passage"),
        # Amendment (must NEVER be classified as passage)
        ("On Agreeing to the Amendment", None, "amendment"),
        ("On the Amendment", "S.Amdt.", "amendment"),
        ("On Motion to Concur in the Senate Amendment with an Amendment", None, "amendment"),
        # Procedural (must NEVER be classified as passage or nomination)
        ("On the Cloture Motion", "PN", "procedural"),
        ("On the Cloture Motion", "H.R.", "procedural"),
        ("On Cloture on the Motion to Proceed", "S.", "procedural"),
        ("On Ordering the Previous Question", None, "procedural"),
        ("On Motion to Recommit with Instructions", None, "procedural"),
        ("On Motion to Recommit Conference Report with Instructions", None, "procedural"),
        ("On Motion to Table", None, "procedural"),
        ("On the Motion to Table", "S.Amdt.", "procedural"),
        ("Table Appeal of the Ruling of the Chair", None, "procedural"),
        ("Table Motion to Reconsider", None, "procedural"),
        ("On the Motion", "H.R.", "procedural"),
        ("On the Motion to Proceed", "PN", "procedural"),
        ("On the Motion to Discharge", "S.J.Res.", "procedural"),
        ("On Approving the Journal", None, "procedural"),
        ("On Motion to Adjourn", None, "procedural"),
        ("On Motion to Instruct Conferees", None, "procedural"),
        ("Call of the House", None, "procedural"),
        ("Call by States", None, "procedural"),
        ("On the Point of Order", None, "procedural"),
        ("On the Decision of the Chair", None, "procedural"),
        ("Will the House Now Consider the Resolution", None, "procedural"),
        # Nomination
        ("On the Nomination", "PN", "nomination"),
        # Treaty
        ("On the Resolution of Ratification", None, "treaty"),
        # Election
        ("Election of the Speaker", None, "election"),
        # Other (impeachment, null, unknown)
        ("Guilty or Not Guilty", None, "other"),
        (None, None, "other"),
        ("", None, "other"),
        ("Some Future Novel Parliamentary Question", None, "other"),
    ],
)
def test_classify_vote_kind(question: str | None, document_type: str | None, expected: str) -> None:
    got = classify_vote_kind(question, document_type=document_type)
    assert got == expected
    assert got in VOTE_KINDS
    assert VOTE_KIND_VERSION == "v1"
