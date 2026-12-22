"""Unit tests for deterministic bill clause citation & dollar extractors (Phase 8D)."""

from __future__ import annotations

from decimal import Decimal

from opendiscourse_research.ingestion.bill_clause_citations import (
    extract_clause_citations,
    extract_dollar_amounts,
    extract_public_law_citations,
    extract_usc_citations,
)


def test_extract_usc_citations() -> None:
    text = (
        "Section 501 of title 26 (26 U.S.C. § 501(c)(3)) and 42 U.S.C. 1395x "
        "are amended, repeating 42 U.S.C. 1395x."
    )
    cites = extract_usc_citations(text)
    assert [c.normalized_citation for c in cites] == [
        "26 U.S.C. 501(c)(3)",
        "42 U.S.C. 1395x",
    ]
    assert all(c.citation_type == "usc" for c in cites)


def test_extract_public_law_citations() -> None:
    text = "Pursuant to Public Law 117-58 and Pub. L. No. 118-50 (and Pub. L. 117-58)."
    cites = extract_public_law_citations(text)
    assert [c.normalized_citation for c in cites] == [
        "Pub. L. 117-58",
        "Pub. L. 118-50",
    ]
    assert all(c.citation_type == "public_law" for c in cites)


def test_extract_dollar_amounts() -> None:
    text = (
        "There is appropriated $500,000,000 for rural grants, $2.5 billion for "
        "infrastructure, and $1.25 million for oversight."
    )
    amounts = extract_dollar_amounts(text)
    assert [a.amount_usd for a in amounts] == [
        Decimal("500000000"),
        Decimal("2500000000.0"),
        Decimal("1250000.00"),
    ]
    assert all(a.citation_type == "dollar_amount" for a in amounts)


def test_extract_clause_citations_empty_and_combined() -> None:
    assert extract_clause_citations("") == []
    combined = extract_clause_citations(
        "Under 15 U.S.C. 78j and Public Law 116-136, authorizes $10 million."
    )
    assert [c.citation_type for c in combined] == ["usc", "public_law", "dollar_amount"]
