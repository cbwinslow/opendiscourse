"""Unit tests for the shared legal citation tokenizer (Phase 3 foundation)."""

from __future__ import annotations

from opendiscourse_research.web.reader import extract_citations, tokenize_legal_text


def test_extract_citations_recognizes_core_federal_references() -> None:
    sample = (
        "Amends 42 U.S.C. § 1395x(a) and 21 CFR 1308.11 pursuant to Pub. L. 117-169 "
        "and companion bill H.R. 1 or S. 240."
    )
    found = extract_citations(sample, congress=119)
    assert [(c.kind, c.canonical_key) for c in found] == [
        ("usc", "usc:42:1395x(a)"),
        ("cfr", "cfr:21:1308.11"),
        ("public_law", "pl:117-169"),
        ("bill", "bill:119:hr:1"),
        ("bill", "bill:119:s:240"),
    ]
    assert found[2].href == "/law/117-169"
    assert found[3].href == "/bill/119/hr/1"


def test_tokenize_legal_text_preserves_full_text_roundtrip() -> None:
    sample = "See Pub. L. 118-50 and H.R. 815 for details."
    tokens = tokenize_legal_text(sample, congress=118)
    assert "".join(tok["text"] for tok in tokens) == sample
    assert [tok["kind"] for tok in tokens] == ["text", "public_law", "text", "bill", "text"]


def test_extract_citations_handles_empty_and_plain_text() -> None:
    assert extract_citations("") == []
    assert tokenize_legal_text("Just ordinary prose.") == [{"kind": "text", "text": "Just ordinary prose."}]
